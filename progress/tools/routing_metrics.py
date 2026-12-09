"""Compare native KiCad trace geometry in its integer-nanometre coordinate system."""
from collections import Counter, defaultdict
from math import dist, gcd, hypot

PROTECTED = ("USB_DP", "USB_DN", "PORT_DP", "PORT_DN", "HSE_IN", "HSE_OUT")
BASELINE_68 = "db3d475ba1a6c4247a344df052199be85ceeace5e05a33f0ee5b155c781680da"
BASELINE_70_STRADDLE = "8c86e39031f0bbd0286a7836b7fc3ad1cb41686d4b2aea820516bb86e1db0a3a"


def line_interval(a, b):
    """Canonical integer line and projected endpoints for two native nm coordinates."""
    a, b = sorted((a, b))
    dx, dy = b[0] - a[0], b[1] - a[1]
    steps = gcd(dx, dy)
    if not steps:
        return None
    ux, uy = dx // steps, dy // steps
    return (ux, uy, ux * a[1] - uy * a[0]), (ux * a[0] + uy * a[1], ux * b[0] + uy * b[1])


def coincident_lengths(tracks):
    """Measure centerline counted more than once on the same net and copper layer."""
    intervals = defaultdict(list)
    for t in tracks:
        if t["layer"] < 0:
            continue
        points = [tuple(round(v * 1_000_000) for v in t[k]) for k in ("a", "b")]
        interval = line_interval(*points)
        if interval:
            line, bounds = interval
            intervals[(t["net"], t["layer"], *line)].append(bounds)

    overlaps = Counter()
    for (net, _, ux, uy, _), runs in intervals.items():
        frontier = None
        for start, end in sorted(runs):
            if frontier is not None and start < frontier:
                overlaps[net] += (min(end, frontier) - start) / hypot(ux, uy) / 1_000_000
            frontier = end if frontier is None else max(frontier, end)
    return overlaps


def conductors(tracks):
    return Counter((tuple(t["layers"]), *sorted((tuple(t["a"]), tuple(t["b"]))),
                    t["w"], t["drill"], t["via_type"]) for t in tracks)


def length(tracks):
    return sum(dist(t["a"], t["b"]) for t in tracks if t["layer"] >= 0)


def summarize(tracks, overlap=0):
    segments = [t for t in tracks if t["layer"] >= 0]
    total = length(segments)
    vias = [t for t in tracks if t["layer"] < 0]
    types = Counter(t["via_type"] for t in vias)
    return {"planar_centerline_mm": round(total, 5), "native_segments": len(segments),
            "through_vias": types["through"], "microvias": types["micro"],
            "blind_or_buried_vias": types["blind_or_buried"],
            "coincident_centerline_mm": round(overlap, 5),
            "unique_centerline_mm": round(total - overlap, 5)}


def pins(board):
    return {(r, p["uuid"], p["num"], p["net"]) for r, f in board["parts"].items() for p in f["pads"]}


def isolated_nc_pins(board):
    """KiCad gives an explicit no-connect a pad-specific name instead of a blank net."""
    counts = Counter(p["net"] for f in board["parts"].values() for p in f["pads"])
    copper = {t["net"] for t in board["tracks"]} | {z["net"] for z in board["zones"] if not z["rule"]}
    return {(ref, p["uuid"], p["num"], p["net"])
            for ref, f in board["parts"].items() for p in f["pads"]
            if p["num"] and p["net"].startswith(f"unconnected-({ref}-")
            and p["net"].endswith(f"-Pad{p['num']})") and counts[p["net"]] == 1 and p["net"] not in copper}


def expansion_68_to_70(before, after):
    """Compare the two new key channels with an explicit netlist change to the released 68-key board."""
    old, new = before["parts"], after["parts"]
    changed_balls = {"D8": ("unconnected-(U1-PG10-PadD8)", "KEY_69"),
                     "K9": ("unconnected-(U1-PD9-PadK9)", "KEY_70")}
    new_parts = {}
    for key in (69, 70):
        new_parts[f"SW{key}"] = ("SW68", {"": "", "1": f"KEY_{key}", "2": "GND"})
        new_parts[f"LED{100 + key}"] = ("LED168", {"1": "GND", "2": f"KEY_LED_A_{key}"})
        new_parts[f"R{100 + key}"] = ("R168", {"1": f"KEY_LED_A_{key}", "2": "LED_5V_SW"})
    errors = []
    if before["hash"] != BASELINE_68:
        errors.append("Reference is not the released 68-key PCB")
    expected_refs = (set(old) - {"R169"}) | {"R10"} | set(new_parts)
    if set(new) != expected_refs:
        errors.append(f"Unexpected footprint reference difference: {sorted(set(new) ^ expected_refs)}")
    for ref, previous in old.items():
        dest = "R10" if ref == "R169" else ref
        current = new.get(dest)
        if current is None:
            continue
        if any(previous[k] != current[k] for k in ("uuid", "fpid", "value")):
            errors.append(f"{ref} to {dest}: changed physical footprint identity, library footprint or value")
        if ref == "R169" and any(previous[k] != current[k] for k in ("at", "angle", "side")):
            errors.append("Renumbered BL_EN resistor moved")
        expected = Counter()
        for pad in previous["pads"]:
            net = pad["net"]
            if ref == "U1" and pad["num"] in changed_balls:
                original, net = changed_balls[pad["num"]]
                if pad["net"] != original:
                    errors.append(f"Unexpected former U1.{pad['num']} no-connect")
            expected[pad["uuid"], pad["num"], net] += 1
        actual = Counter((p["uuid"], p["num"], p["net"]) for p in current["pads"])
        if expected != actual:
            errors.append(f"{dest}: expected {list((expected - actual).elements())}, found {list((actual - expected).elements())}")
    for ref, (prototype, pins) in new_parts.items():
        if ref not in new:
            continue
        part = new[ref]
        actual = Counter((p["num"], p["net"]) for p in part["pads"])
        if actual != Counter(pins.items()) or any(part[k] != old[prototype][k] for k in ("fpid", "value")):
            errors.append(f"{ref}: new footprint, value or pin assignment differs")
    ids = [v for f in new.values() for v in (f["uuid"], *(p["uuid"] for p in f["pads"]))]
    if len(ids) != len(set(ids)):
        errors.append("Duplicate footprint or pad UUID")
    return {"matches_expected_change": not errors, "errors": errors,
            "renumbered_footprint": {"from": "R169", "to": "R10", "physical_uuid": old["R169"]["uuid"]},
            "reassigned_controller_balls": {pad: list(nets) for pad, nets in changed_balls.items()},
            "added_footprints": {ref: {"prototype": proto, "pads": pads} for ref, (proto, pads) in new_parts.items()}}


def compare_receptacle(before, after):
    """Identify the replaced J1 and verify the rest of the populated assembly against its predecessor."""
    old, new = (board['parts'] for board in (before, after))
    a, b = old['J1'], new['J1']
    others = (set(old) | set(new)) - {'J1'}
    changed = []
    for ref in sorted(others):
        if ref not in old or ref not in new:
            changed.append(ref)
            continue
        left, right = old[ref], new[ref]
        pinouts = [sorted((p["uuid"], p["num"], p["net"]) for p in part["pads"]) for part in (left, right)]
        if any(left[k] != right[k] for k in ("uuid", "fpid", "value", "at", "angle", "side")) or pinouts[0] != pinouts[1]:
            changed.append(ref)
    if (before["hash"] != BASELINE_70_STRADDLE or a["uuid"] != b["uuid"]
            or a["value"] == b["value"] or a["fpid"] == b["fpid"] or changed):
        raise ValueError(f"Unexpected component or placement change during J1 replacement: {changed}")
    return {"previous_mpn": a["value"], "current_mpn": b["value"], "unchanged_other_references": len(others),
            "pin_nets": {p["num"]: p["net"] for p in b["pads"] if p["num"]}}



def compare_placements(before, after):
    parts = (before["parts"], after["parts"])
    # Earlier exported geometry lacks footprint UUIDs. Only those snapshots
    # must fall back to the reference as the identity of a placed component.
    by_uuid = all(f.get("uuid") for board in parts for f in board.values())
    first, last = ({(f["uuid"] if by_uuid else ref): (ref, f) for ref, f in board.items()}
                   for board in parts)
    if len(first) != len(parts[0]) or len(last) != len(parts[1]):
        raise ValueError("Duplicate physical footprint UUID")
    changed, renamed = {}, []
    for identity in sorted(first.keys() & last.keys()):
        old_ref, old = first[identity]
        new_ref, new = last[identity]
        if old_ref != new_ref:
            renamed.append({"from": old_ref, "to": new_ref, "physical_uuid": identity})
        if any(old[k] != new[k] for k in ("at", "angle", "side")):
            changed[new_ref] = {k: [old[k], new[k]] for k in ("at", "angle", "side")}
    return {"changed": changed, "renumbered": renamed,
            "added": sorted(last[i][0] for i in last.keys() - first.keys()),
            "removed": sorted(first[i][0] for i in first.keys() - last.keys())}


def compare(before, after):
    boards = (before, after)
    groups = [defaultdict(list), defaultdict(list)]
    overlaps = [coincident_lengths(b["tracks"]) for b in boards]
    for nets, board in zip(groups, boards):
        for t in board["tracks"]:
            nets[t["net"]].append(t)
    totals = [summarize(b["tracks"], sum(o.values())) for b, o in zip(boards, overlaps)]
    geometry = [{n: conductors(ts) for n, ts in nets.items()} for nets in groups]
    changed = {}
    for n in sorted(set(groups[0]) | set(groups[1])):
        if geometry[0].get(n) == geometry[1].get(n):
            continue
        a, b = [summarize(nets.get(n, []), o[n]) for nets, o in zip(groups, overlaps)]
        changed[n] = {"before_mm": a["planar_centerline_mm"], "after_mm": b["planar_centerline_mm"],
                      "length_change_mm": round(length(groups[1][n]) - length(groups[0][n]), 5),
                      "segments": [a["native_segments"], b["native_segments"]],
                      "through_vias": [a["through_vias"], b["through_vias"]]}
    # Report deltas from unrounded sums. Published before/after scalars are rounded independently.
    change = length(after["tracks"]) - length(before["tracks"])
    pins_before, pins_after = (pins(b) for b in boards)
    legacy_nc = set()
    for source, target in ((before, pins_after), (after, pins_before)):
        for pad in isolated_nc_pins(source):
            blank = (*pad[:3], "")
            if blank in target:
                legacy_nc.update((pad, blank))
    same_topology = not ((pins_before ^ pins_after) - legacy_nc)
    protection = {n: bool(geometry[0].get(n)) and geometry[0].get(n) == geometry[1].get(n) for n in PROTECTED}
    return {"baseline_pcb_sha256": before["hash"], "pcb_sha256": after["hash"],
            "final_board_sha256": after["hash"], "board": {"before": totals[0], "after": totals[1],
                "planar_centerline_change_mm": round(change, 5),
                "unique_centerline_change_mm": round(change + sum(overlaps[0].values()) - sum(overlaps[1].values()), 5)},
            "by_changed_net": changed, "coincident_centerline_by_net_mm":
                {n: [round(o[n], 5) for o in overlaps] for n in sorted(set(overlaps[0]) | set(overlaps[1]))},
            "protected_conductors_equal": protection,
            "placements": compare_placements(before, after),
            "pad_netlist": {"before": len(pins_before), "after": len(pins_after),
                            "same_pad_uuid_number_and_net": pins_before == pins_after,
                            "same_pad_uuid_number_and_connectivity": same_topology,
                            "isolated_pads_with_native_nc_name_change": len(legacy_nc) // 2},
            "measurement": "Planar centerline summed over four copper layers. Unique centerline counts collinear copper once per layer and net, independent of track width; via barrels contribute zero planar length."}
