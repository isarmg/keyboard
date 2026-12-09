"""Rebuild the USB13 assembly from released shapes and its native KiCad PCB."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

import cadquery as cq
import pcbnew

from export_assembly import bounds, export_assembly
from export_flat import export_flat
from case_parts import SEATS, SWITCH_SEAT_Z, screw_model

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import hardware_design as design
from MECHANICAL.model import assembly as main, components
from MECHANICAL.model.step import load_shape

PREFIX = "Atelier65-USB13-"
UPPER, BASE = "Upper", "Base"


def nearby(a, b, margin=1e-5):
    return all(min(a[i + 3], b[i + 3]) - max(a[i], b[i]) > margin
               for i in range(3))


def check_housing(parts, upper, base):
    """Find actual positive-volume overlaps with the manufactured housing."""
    findings = {}
    usable_housings = [(k, s, bounds(s)) for k, s in (("upper", upper), ("base", base))]
    for name, shape, *_ in parts:
        volume = {}
        for label, housing, extents in usable_housings:
            overlap = sum(s.intersect(housing).Volume() for s in shape.Solids()
                          if nearby(bounds(s), extents))
            if overlap > 1e-5:
                volume[label] = overlap
        if volume:
            findings[name] = volume
    return findings


def build(board_file, pin_map, mechanical, output):
    output.mkdir(parents=True, exist_ok=True)
    board = pcbnew.LoadBoard(str(board_file))
    footprints = {fp.GetReference(): fp for fp in board.GetFootprints()}
    rows = list(csv.DictReader(pin_map.read_text(encoding="utf-8-sig").splitlines()))
    switches = {row["switch"]: row for row in rows}
    if len(rows) != len(switches) or len(switches) != 12:
        raise ValueError("Expected exactly 12 distinct physical switches")
    if {row["width_u"] for row in rows} != {"1"} or "SW33" not in switches:
        raise ValueError("Expected 12 one-unit keycaps")

    def model(part):
        return load_shape(mechanical / f"{PREFIX}{part}.stp")

    bare = main.board_solid(board_file, "kicad-cli").translate(
        (0, design.CASE_Y_DATUM, design.PCB_SEAT_Z))
    cq.exporters.export(bare, str(output / f"{PREFIX}Bare-PCB.stp"), exportType="STEP")
    pcb_parts = [("PCB", bare, main.PCB_GREEN)]
    for ref, fp in sorted(footprints.items()):
        footprint = str(fp.GetFPID().GetLibItemName())
        if fp.IsDNP() or ref in switches or footprint.startswith(("MountingHole_", "TestPoint_")):
            continue
        if ref == "J1":
            if footprint != "USB_C_YWF_PTCFW_H22A_132":
                raise ValueError("Expected the new J1 YWF USB-C footprint")
            pcb_parts.extend((name, shape, main.SHIELD) for name, shape in
                             main.located_usb_parts(fp, board_file))
            continue
        reference = "R4" if ref == "R7" and fp.GetValue() == "10k" else ref
        part = components.surface_mount(reference, footprint)
        front = fp.GetLayer() == pcbnew.F_Cu
        if not front:
            part = part.rotate(main.ORIGIN, (1, 0, 0), 180)
        x, y = main.case_position(fp)
        z = design.BOARD_TOP_Z if front else design.PCB_SEAT_Z
        part = part.rotate(main.ORIGIN, main.Z_AXIS, fp.GetOrientationDegrees()).translate((x, y, z))
        pcb_parts.append((ref, part, (.86, .86, .74) if ref.startswith("LED") else main.PLASTIC))

    keys = []
    for ref, row in switches.items():
        fp = footprints[ref]
        x, y = main.case_position(fp)
        legs = [(pad.GetNumber(), px - x, py - y) for pad in fp.Pads()
                if pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH
                for px, py in (main.case_position(pad),)]
        switch = components.switch(fp.GetOrientationDegrees(), legs).translate((x, y, SWITCH_SEAT_Z))
        keys.append((ref, switch, (.30, .34, .38)))
        cap = components.keycap(1).translate((x, y, SWITCH_SEAT_Z))
        keys.append((f"Keycap {ref}", cap, (.82, .83, .81)))

    upper, shell_base = model(UPPER), model(BASE)
    screws = []
    for ref, fp in sorted(footprints.items()):
        if ref.startswith("H") and ref[1:].isdigit():
            x, y = main.case_position(fp)
            screws.append((f"Case screw {ref}", screw_model().translate((x, y, 0)), main.SHIELD))
    if len(screws) != len(SEATS):
        raise ValueError("Expected four USB13 case fasteners")
    housing = [("Upper", upper, (.56, .58, .60)), ("Base", shell_base, (.41, .43, .45))]
    interference = check_housing(pcb_parts + keys, upper, shell_base)
    # Upper pilots are modelled before tapping; ignore the intentional thread overlap.
    for name,screw,_ in screws:
        collides=sum(screw.intersect(part).Volume() for _,part,*_ in pcb_parts + keys
                     if nearby(bounds(screw),bounds(part)))
        collides+=screw.intersect(shell_base).Volume()
        if collides > 1e-6:
            interference[name] = {"pcb_parts_or_base_mm3":collides}
    mated = shell_base.intersect(upper).Volume()
    if mated > 1e-5:
        interference["Base"] = {"upper": mated}
    report = {"board_sha256": sha256(board_file.read_bytes()).hexdigest(),
              "positive_volume_interference_mm3": interference,
              "physical_checks_pending": ["assembly and USB insertion", "1U key travel", "live USB tests"]}
    (output / "candidate-interference.json").write_text(json.dumps(report, indent=2) + "\n")
    if interference:
        raise ValueError("Candidate interferes with the housing: see candidate-interference.json")
    report["pcba"] = export_assembly(pcb_parts, output / f"{PREFIX}PCBA.stp", name=f"{PREFIX}PCBA")
    all_parts = housing + pcb_parts + keys + screws
    report["assembly"] = export_assembly(all_parts, output / f"{PREFIX}Assembly.stp")
    report["flat"] = export_flat(all_parts, output / f"{PREFIX}Assembly-flat.stp")
    (output / "candidate-interference.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", type=Path)
    parser.add_argument("pin_map", type=Path)
    parser.add_argument("mechanical", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.board.resolve(), args.pin_map, args.mechanical, args.output)
