"""Measure PCB clearances and project the four USB data nets onto adjacent filled ground."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from shapely import make_valid, union_all
from guard import check
from measure import axis, poly

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parents[1]
LAYERS = ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu")
USB_NETS = ("USB_DP", "USB_DN", "PORT_DP", "PORT_DN")


def geometry(board, output):
    subprocess.run([sys.executable, str(TOOLS / "read_geometry.py"), str(board), str(output)], check=True)
    return json.loads(output.read_text(encoding="utf-8"))


def data_copper(board):
    # UUIDs and point order may change without changing the actual conductor.
    return Counter(
        (track["net"], tuple(track["layers"]), *sorted((tuple(track["a"]), tuple(track["b"]))),
         track["w"], track["drill"])
        for track in board["tracks"] if track["net"] in USB_NETS
    )


def usb_reference(board, baseline=None):
    planes = {}
    for layer in (1, 2):
        filled_ground = [make_valid(poly(zone["fill"][str(layer)])) for zone in board["zones"]
                         if not zone["rule"] and zone["net"] == "GND" and zone["fill"].get(str(layer))]
        planes[layer] = union_all(filled_ground)
    rows = {}
    for net in USB_NETS:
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
    return {
        "pcb_sha256": board["hash"],
        "baseline_sha256": baseline["hash"] if baseline else None,
        "protected_pair_geometry_unchanged": data_copper(board) == data_copper(baseline) if baseline else None,
        "measurements": rows,
        "meaning": ("Planar centerline overlap with actual poured adjacent inner-layer GND, including voids and "
                    "all connector branches. Via barrels have no projected trace length. Copper comparison includes "
                    "data traces and via spans, drills and diameters."),
    }



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", type=Path, default=ROOT / "PCB/Atelier65-F446-1k.kicad_pcb")
    parser.add_argument("--reference-board", type=Path, help="Optional historical PCB for the USB conductor comparison")
    parser.add_argument("--output", type=Path, default=ROOT / "progress")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output) as temp:
        scratch = Path(temp)
        board = geometry(args.board, scratch / "board.geometry.json")
        baseline = geometry(args.reference_board, scratch / "reference.geometry.json") if args.reference_board else None
        clearance = check(board)
        reports = {"current-clearance.json": clearance, "current-usb-reference.json": usb_reference(board, baseline)}
        for name, data in reports.items():
            (scratch / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        if hashlib.sha256(args.board.read_bytes()).hexdigest() != board["hash"]:
            raise RuntimeError("PCB changed during the measurements")
        for name in reports:
            (scratch / name).replace(args.output / name)
    print("PCB", board["hash"], "clearance findings", len(clearance["failures"]))
    return int(bool(clearance["failures"]))


if __name__ == "__main__":
    raise SystemExit(main())
