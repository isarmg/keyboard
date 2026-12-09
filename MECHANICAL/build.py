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
from .model.base import build_base
from .model.upper import build_upper


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_record(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def nominal_dimensions():
    pocket = design.CONTROLLER
    return {
        "units": "mm",
        "record_type": "Design dimensions. STEP metrology and physical first-article inspection are separate records.",
        "drawing_datums": {"case_bottom_z": 0, "pcb_bottom_z": design.PCB_SEAT_Z,
                           "board_room_ceiling_z": design.PCB_POCKET_Z, "clip_bearing_z": design.CLIP_SEAT_Z,
                           "plate_top_z": design.STOCK_TOP},
        "switch_count": sum(1 for _ in design.key_sites()), "switch": asdict(design.SWITCH),
        "controller_pocket": {**asdict(pocket), "bounds_xmin_xmax_ymin_ymax": pocket.bounds(),
                              "start_z": design.PCB_POCKET_Z},
        "stabilizer": asdict(design.STABILIZER), "indicator": asdict(design.INDICATOR),
        "usb": asdict(design.USB), "screw_centres_xy": design.screw_sites(),
    }


def export_manifest(board, upper, base, products, section=None):
    record = {"units": "mm", "pcb_sha256": sha(board), "upper_sha256": sha(upper),
              "base_sha256": sha(base), "purchasing_sha256": sha(design.ROOT / "FAB/sources/purchasing.csv"),
              "layout_svg_sha256": sha(design.FRONT_LAYOUT),
              "package_geometry": "Supplier maximum bodies for selected passives; nominal mechanisms and remaining package envelopes.",
              "published_files_sha256": {p.name: sha(p) for p in products}}
    if section is not None:
        record["side_cutaway"] = section
    return record


def build(args, stage):
    stp = stage / "STP"
    review = stage / "review"
    stp.mkdir()
    review.mkdir()
    upper = stp / "ATELIER65_UPPER.stp"
    base = stp / "ATELIER65_BASE.stp"
    for method, path in ((build_upper, upper), (build_base, base)):
        cq.exporters.export(method(), str(path), exportType="STEP")

    dimensions = nominal_dimensions()
    dimensions["source_sha256"] = {path.name: sha(path) for path in (upper, base)}
    write_record(review / "housing-machining.json", dimensions)
    if args.housing_only:
        return

    from .model.assembly import build_assembly
    from .keycaps import export_keycaps
    bare, populated, assembly = build_assembly(args.board, upper, base, review, args.kicad_cli)
    products = [bare, populated, assembly, *export_keycaps(review)]
    if args.drawings:
        old = set(review.iterdir())
        font_options = ["--font", str(args.font)] if args.font else []
        subprocess.run([sys.executable, str(Path(__file__).with_name("drawing.py")),
                        "--upper", str(upper), "--base", str(base), "--board", str(args.board),
                        "--bare-board", str(bare), "--keycap-dir", str(review), "--output", str(review), *font_options], check=True)
        products.extend(sorted(set(review.iterdir()) - old))

    section = None
    if args.section:
        from .model.section import render_section
        image = review / "Atelier65-side-cutaway.png"
        section = render_section(assembly, image, blender=args.blender,
                                 inkscape=args.inkscape, threads=args.threads)
        products.append(image)
    record = export_manifest(args.board, upper, base, products, section)
    write_record(review / "assembly-export.json", record)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=design.ROOT / "build/mechanical")
    parser.add_argument("--board", type=Path, default=design.ROOT / "PCB/Atelier65-F446-1k.kicad_pcb")
    parser.add_argument("--housing-only", action="store_true", help="Generate just the housing and its dimension record.")
    parser.add_argument("--drawings", action="store_true", help="Include machining drawing and detail images.")
    parser.add_argument("--font", type=Path, help="Chinese font for machining drawings.")
    parser.add_argument("--section", action="store_true", help="Include the rendered full assembly section.")
    parser.add_argument("--kicad-cli", default="kicad-cli")
    parser.add_argument("--blender", default="blender")
    parser.add_argument("--inkscape", default="inkscape")
    parser.add_argument("--threads", type=int, default=4, help="Threads for rendering the full section.")
    args = parser.parse_args()
    if args.housing_only and (args.drawings or args.section):
        parser.error("--drawings and --section require the assembly")
    args.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output) as scratch:
        stage = Path(scratch)
        build(args, stage)
        for folder in sorted(stage.iterdir()):
            dest = args.output / folder.name
            dest.mkdir(exist_ok=True)
            for path in sorted(folder.iterdir()):
                path.replace(dest / path.name)


if __name__ == "__main__":
    main()
