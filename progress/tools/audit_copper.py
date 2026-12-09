"""Measure PCB clearances and project the four USB data nets onto adjacent filled ground."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from shapely import make_valid, union_all
from guard import check
from measure import axis, poly
from routing_metrics import compare, compare_receptacle, conductors, expansion_68_to_70

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parents[1]
LAYERS = ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu")
USB_NETS = ("USB_DP", "USB_DN", "PORT_DP", "PORT_DN")


def geometry(board, output):
    subprocess.run([sys.executable, str(TOOLS / "read_geometry.py"), str(board), str(output)], check=True)
    return json.loads(output.read_text(encoding="utf-8"))


def data_copper(board):
    # UUIDs and point order may change without changing the actual conductor.
    return {n: conductors(t for t in board["tracks"] if t["net"] == n) for n in USB_NETS}


def ground_projection(board, nets):
    planes = {}
    for layer in (1, 2):
        filled_ground = [make_valid(poly(zone["fill"][str(layer)])) for zone in board["zones"]
                         if not zone["rule"] and zone["net"] == "GND" and zone["fill"].get(str(layer))]
        planes[layer] = union_all(filled_ground)
    rows = {}
    for net in nets:
        tracks = [t for t in board["tracks"] if t["net"] == net and t["layer"] >= 0]
        if not tracks:
            raise ValueError(f"No routed tracks for {net}")
        rows[net] = []
        for layer in sorted({t["layer"] for t in tracks}):
            reference = {0: 1, 1: 2, 2: 1, 3: 2}[layer]
            paths = [axis(t["a"], t["b"]) for t in tracks if t["layer"] == layer]
            length = sum(line.length for line in paths)
            outside = sum(line.difference(planes[reference]).length for line in paths)
            rows[net].append({
                "trace_layer": LAYERS[layer],
                "adjacent_reference_layer": LAYERS[reference],
                "length_mm": round(length, 6),
                "length_outside_adjacent_ground_mm": round(outside, 6),
                "length_over_adjacent_ground_mm": round(length - outside, 6),
            })
    return rows


def usb_reference(board, baseline=None):
    return {
        "pcb_sha256": board["hash"],
        "baseline_sha256": baseline["hash"] if baseline else None,
        "protected_pair_geometry_unchanged": data_copper(board) == data_copper(baseline) if baseline else None,
        "measurements": ground_projection(board, USB_NETS),
        "meaning": ("Planar centerline overlap with actual poured adjacent inner-layer GND, including voids and "
                    "all connector branches. Via barrels have no projected trace length. Copper comparison includes "
                    "data traces and via spans, drills and diameters."),
    }



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", type=Path, default=ROOT / "PCB/Atelier65-F446-1k.kicad_pcb")
    parser.add_argument("--reference-board", type=Path, help="Optional historical PCB for the USB conductor comparison")
    parser.add_argument("--output", type=Path, default=ROOT / "progress")
    parser.add_argument("--routing-report", action="store_true",
                        help="Also compare native centerlines, vias, placements, pad nets and protected conductors")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--allow-68-to-70", action="store_true",
                        help="Require exactly the two documented added key channels against the final 68-key PCB")
    scope.add_argument("--replace-receptacle", action="store_true",
                       help="Compare a new J1 with the released 70-key straddle-mount PCB")
    args = parser.parse_args()
    if args.routing_report and not args.reference_board:
        parser.error("--routing-report requires --reference-board")
    if (args.allow_68_to_70 or args.replace_receptacle) and not args.routing_report:
        parser.error("Design-change comparisons require --routing-report and --reference-board")
    purchasing = ROOT / "FAB/sources/purchasing.csv"
    purchasing_hash = hashlib.sha256(purchasing.read_bytes()).hexdigest()
    args.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output) as temp:
        scratch = Path(temp)
        board = geometry(args.board, scratch / "board.geometry.json")
        baseline = geometry(args.reference_board, scratch / "reference.geometry.json") if args.reference_board else None
        clearance = check(board)
        clearance["purchasing_sha256"] = purchasing_hash
        reports = {"current-clearance.json": clearance, "current-usb-reference.json": usb_reference(board, baseline)}
        if args.routing_report:
            routing = compare(baseline, board)
            if args.allow_68_to_70:
                routing["expected_68_to_70_change"] = expansion_68_to_70(baseline, board)
            if args.replace_receptacle:
                routing["receptacle_change"] = compare_receptacle(baseline, board)
            clocks = ("HSE_IN", "HSE_OUT")
            routing["oscillator_adjacent_ground_projection"] = {
                "before": ground_projection(baseline, clocks), "after": ground_projection(board, clocks)}
            # The engineering author may attach notes to one precise pair of revisions.
            # All quantitative route-comparison fields are regenerated from the two boards.
            published = args.output / "production-routing.json"
            if published.is_file():
                previous = json.loads(published.read_text(encoding="utf-8"))
                if (previous.get("baseline_pcb_sha256") == baseline["hash"]
                        and previous.get("pcb_sha256") == board["hash"] and "design_notes" in previous):
                    routing["design_notes"] = previous["design_notes"]
            reports[published.name] = routing
        for name, data in reports.items():
            (scratch / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        if hashlib.sha256(args.board.read_bytes()).hexdigest() != board["hash"]:
            raise RuntimeError("PCB changed during the measurements")
        if hashlib.sha256(purchasing.read_bytes()).hexdigest() != purchasing_hash:
            raise RuntimeError("Procurement dimensions changed during the measurements")
        if baseline and hashlib.sha256(args.reference_board.read_bytes()).hexdigest() != baseline["hash"]:
            raise RuntimeError("Reference PCB changed during the measurements")
        for name in reports:
            (scratch / name).replace(args.output / name)
    print("PCB", board["hash"], "clearance findings", len(clearance["failures"]))
    if args.routing_report:
        print("Unique centerline change (mm)", routing["board"]["unique_centerline_change_mm"])
    if clearance["failures"] or not args.routing_report:
        return int(bool(clearance["failures"]))
    protected = routing["protected_conductors_equal"]
    if args.replace_receptacle:
        # compare_receptacle has already checked every other component and pin.
        # Only the connector-to-ESD pair may change its protected conductor geometry.
        return int(any(protected[net] for net in ("PORT_DP", "PORT_DN"))
                   or not all(protected[net] for net in ("USB_DP", "USB_DN", "HSE_IN", "HSE_OUT")))
    netlist_ok = (routing["expected_68_to_70_change"]["matches_expected_change"] if args.allow_68_to_70
                  else routing["pad_netlist"]["same_pad_uuid_number_and_connectivity"])
    return int(not all(protected.values()) or not netlist_ok)



if __name__ == "__main__":
    raise SystemExit(main())
