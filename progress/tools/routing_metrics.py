"""Compare native KiCad trace geometry in its integer-nanometre coordinate system."""
from collections import Counter, defaultdict
from math import dist, gcd, hypot

PROTECTED = ("USB_DP", "USB_DN", "PORT_DP", "PORT_DN", "HSE_IN", "HSE_OUT")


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
    refs = [set(b["parts"]) for b in boards]
    placements = {}
    for ref in sorted(refs[0] & refs[1]):
        first, last = (b["parts"][ref] for b in boards)
        if (first["at"], first["angle"], first["side"]) != (last["at"], last["angle"], last["side"]):
            placements[ref] = {key: [first[key], last[key]] for key in ("at", "angle", "side")}
    return {"baseline_pcb_sha256": before["hash"], "pcb_sha256": after["hash"],
            "final_board_sha256": after["hash"], "board": {"before": totals[0], "after": totals[1],
                "planar_centerline_change_mm": round(change, 5),
                "unique_centerline_change_mm": round(change + sum(overlaps[0].values()) - sum(overlaps[1].values()), 5)},
            "by_changed_net": changed, "coincident_centerline_by_net_mm":
                {n: [round(o[n], 5) for o in overlaps] for n in sorted(set(overlaps[0]) | set(overlaps[1]))},
            "protected_conductors_equal": protection,
            "placements": {"changed": placements, "added": sorted(refs[1] - refs[0]),
                           "removed": sorted(refs[0] - refs[1])},
            "pad_netlist": {"before": len(pins_before), "after": len(pins_after),
                            "same_pad_uuid_number_and_net": pins_before == pins_after,
                            "same_pad_uuid_number_and_connectivity": same_topology,
                            "isolated_pads_with_native_nc_name_change": len(legacy_nc) // 2},
            "measurement": "Planar centerline summed over four copper layers. Unique centerline counts collinear copper once per layer and net, independent of track width; via barrels contribute zero planar length."}
