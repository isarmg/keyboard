"""Rebuild the Atelier65 machining STEP files and assembly from their native sources."""
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import cadquery as cq

import hardware_design as design
from .model.base import BORE_DIAMETER, COUNTERSINK_DIAMETER
from .model import case7
from .model.upper import PILOT_DEPTH, PILOT_DIAMETER, PILOT_FLOOR_Z


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_record(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def nominal_dimensions():
    pocket = design.CONTROLLER
    return {
        "units": "mm",
        "record_type": "Design dimensions. STEP metrology and physical first-article inspection are separate records.",
        "drawing_datums": {"case_bottom_z": 0, "base_floor_z": design.BASE_TOP,
                           "base_pcb_support_boss_count": 0,
                           "pcb_bottom_z": design.PCB_SEAT_Z, "pcb_top_z": design.BOARD_TOP_Z,
                           "base_recess_z": design.BASE_RECESS_Z, "base_rim_top_z": design.BASE_RIM_TOP,
                           "pcb_back_to_floor_mm": round(design.PCB_SEAT_Z - design.BASE_TOP, 4),
                           "board_room_ceiling_z": design.PCB_POCKET_Z, "clip_bearing_z": design.CLIP_SEAT_Z,
                           "plate_top_z": design.STOCK_TOP},
        "switch_count": sum(1 for _ in design.key_sites()), "switch": asdict(design.SWITCH),
        "bottom_row_switch_centres_xy": {ref: [x,y] for ref,x,y,_ in design.key_sites()
                                        if ref in {"SW69","SW61","SW70"}},
        "controller_pocket": {**asdict(pocket), "bounds_xmin_xmax_ymin_ymax": pocket.bounds(),
                              "start_z": design.PCB_POCKET_Z},
        "indicator": asdict(design.INDICATOR),
        "base_clearance_pockets": {**asdict(design.BASE_RELIEFS),
                                   "floor_z_mm": design.BASE_RELIEFS.floor_z,
                                   "center_post_pockets": design.KEY_COUNT,
                                   "solder_joint_pockets": design.KEY_COUNT * 2},
        "usb": {**asdict(design.USB), "tongue_tip_y": design.USB.tongue_y,
                "shroud_front_y": design.USB.shroud_y, "mating_stop_y": design.USB.stop_y,
                "guide_end_y": design.USB.guide_end_y,
                "entry_to_hard_stop_mm": round(design.USB.outer_y-design.USB.stop_y, 4)},
        "screw_centres_xy": design.screw_sites(),
        "screw_holes": {"nominal_pilot_geometry_only": True,
                        "base_through_diameter_mm": BORE_DIAMETER,
                        "base_countersink_diameter_mm": COUNTERSINK_DIAMETER,
                        "thread_entry_z_mm": design.PCB_POCKET_Z,
                        "pilot_diameter_mm": PILOT_DIAMETER, "pilot_depth_mm": PILOT_DEPTH,
                        "pilot_floor_z_mm": PILOT_FLOOR_Z,
                        "remaining_roof_mm": round(design.STOCK_TOP - PILOT_FLOOR_Z, 4)},
    }


def export_manifest(board, upper, base, products, section=None):
    connector_models = Path(board).resolve().parent / "3D"
    model = design.USB.step_filename
    connector_sources = {model: sha(connector_models / model)}
    record = {"units": "mm", "pcb_sha256": sha(board), "upper_sha256": sha(upper),
              "base_sha256": sha(base), "purchasing_sha256": sha(design.ROOT / "FAB/sources/purchasing.csv"),
              "layout_svg_sha256": sha(design.FRONT_LAYOUT), "pin_map_sha256": sha(design.PIN_MAP),
              "connector_source_sha256": connector_sources,
              "connector_pinout_sha256": sha(design.ROOT / "PCB/YWF-PTCFW-H22A-132-pinout.csv"),
              "firmware_layout_sha256": sha(design.ROOT / "FIRMWARE/layout-reference.json"),
              "package_geometry": "Published supplier envelopes for all populated SMT placements, plus assembly allowance; nominal switch, connector and moving mechanisms.",
              "published_files_sha256": {p.name: sha(p) for p in products}}
    if section is not None:
        record["side_cutaway"] = section
    return record


def generate_housing(stage):
    stp = stage / "STP"
    review = stage / "review"
    stp.mkdir()
    review.mkdir()
    upper = stp / "ATELIER65_UPPER.stp"
    base = stp / "ATELIER65_BASE.stp"
    dimensions = nominal_dimensions()
    upper_shape, base_shape = case7.build_review_upper(), case7.build_review_base()
    dimensions["drawing_datums"].update(
        case_bottom_z=case7.BOTTOM_Z, base_floor_z=case7.MATING_Z,
        base_recess_z=case7.MATING_Z, base_rim_top_z=case7.MATING_Z,
        pcb_back_to_floor_mm=round(design.PCB_SEAT_Z - case7.MATING_Z, 4),
    )
    dimensions["base_clearance_pockets"] = {
        "shape": "rounded_square", "count": design.KEY_COUNT,
        "side_mm": case7.BASE_POCKET_SIDE, "radius_mm": case7.BASE_POCKET_RADIUS,
        "depth_mm": case7.BASE_POCKET_DEPTH,
        "floor_z_mm": round(case7.MATING_Z - case7.BASE_POCKET_DEPTH, 4),
    }
    dimensions["usb"]["review_inner_wall_mm"] = case7.USB_WALL
    dimensions["usb"]["review_relief_radius_mm"] = case7.USB_RELIEF_RADIUS
    cq.exporters.export(upper_shape, str(upper), exportType="STEP")
    cq.exporters.export(base_shape, str(base), exportType="STEP")

    dimensions["source_sha256"] = {path.name: sha(path) for path in (upper, base)}
    write_record(review / "housing-machining.json", dimensions)
    return upper, base


def generate_assembly(args, stage, upper, base):
    review = stage / "review"

    from .model.assembly import build_assembly
    from .keycaps import export_keycaps
    purchasing = design.ROOT / "FAB/sources/purchasing.csv"
    models = args.board.resolve().parent / "3D"
    native_inputs = (args.board, upper, base, purchasing, design.FRONT_LAYOUT, design.PIN_MAP,
                     design.ROOT / "FIRMWARE/layout-reference.json",
                     models / design.USB.step_filename, design.ROOT / "PCB/YWF-PTCFW-H22A-132-pinout.csv")
    inputs = {path: sha(path) for path in native_inputs}
    bare, populated, assembly = build_assembly(args.board, upper, base, review, args.kicad_cli)
    products = [bare, populated, assembly, *export_keycaps(review)]
    if args.drawings:
        font_options = ["--font", str(args.font)] if args.font else []
        with TemporaryDirectory(dir=stage) as scratch:
            drawings = Path(scratch)
            subprocess.run([sys.executable, str(Path(__file__).with_name("drawing.py")),
                            "--upper", upper, "--base", base, "--board", args.board, "--bare-board", bare,
                            "--keycap-dir", review, "--output", drawings, *font_options], check=True)
            for item in sorted(drawings.iterdir()):
                products.append(item.replace(review / item.name))

    section = None
    if args.section:
        from .model.section import render_section
        image = review / "Atelier65-side-cutaway.png"
        section = render_section(assembly, image, blender=args.blender,
                                 inkscape=args.inkscape, threads=args.threads)
        products.append(image)
    record = export_manifest(args.board, upper, base, products, section)
    if any(sha(path) != expected for path, expected in inputs.items()):
        raise ValueError("Native board, housing, artwork or purchasing changed during the assembly build")
    write_record(review / "assembly-export.json", record)


def inspect_build(stage, board):
    """Reopen every manufactured STEP from this build before publishing its results."""
    review = stage / "review"
    jobs = (
        ("MECHANICAL.verify_case", "--stp", stage / "STP", "--bare-board", review / "Atelier65-Bare-PCB.step",
         "--output", review / "housing-inspection.json"),
        ("MECHANICAL.keycaps", "--measure-only", "--output", review),
        ("MECHANICAL.verify_assembly", "--mechanical", stage, "--board", board),
        ("MECHANICAL.verify_usb", "--mechanical", stage, "--board", board),
        ("MECHANICAL.inspection.usb_solder", "--board", board, "--output", review / "usb-solder-check.json"),
        ("MECHANICAL.inspection.board_deflection", "--board", board, "--upper", stage / "STP/ATELIER65_UPPER.stp",
         "--output", review / "board-deflection.json"),
    )
    for module, *options in jobs:
        subprocess.run([sys.executable, "-m", module, *map(str, options)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=design.ROOT / "build/mechanical")
    parser.add_argument("--board", type=Path, default=design.ROOT / "PCB/Atelier65-F446-1k.kicad_pcb")
    parser.add_argument("--housing-only", action="store_true", help="Generate just the housing and its dimension record.")
    parser.add_argument("--drawings", action="store_true", help="Include machining drawing and detail images.")
    parser.add_argument("--font", type=Path, help="Chinese font for machining drawings.")
    parser.add_argument("--section", action="store_true", help="Include the rendered full assembly section.")
    parser.add_argument("--inspect", action="store_true", help="Reopen the generated solids and check fit, travel, board registration and installation.")
    parser.add_argument("--kicad-cli", default="kicad-cli")
    parser.add_argument("--blender", default="blender")
    parser.add_argument("--inkscape", default="inkscape")
    parser.add_argument("--threads", type=int, default=4, help="Threads for rendering the full section.")
    args = parser.parse_args()
    if args.housing_only and (args.drawings or args.section or args.inspect):
        parser.error("--drawings, --section and --inspect require the assembly")
    args.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output) as scratch:
        stage = Path(scratch)
        upper, base = generate_housing(stage)
        if not args.housing_only:
            generate_assembly(args, stage, upper, base)
        if args.inspect:
            inspect_build(stage, args.board.resolve())
        for folder in sorted(stage.iterdir()):
            dest = args.output / folder.name
            dest.mkdir(exist_ok=True)
            for path in sorted(folder.iterdir()):
                path.replace(dest / path.name)


if __name__ == "__main__":
    main()
