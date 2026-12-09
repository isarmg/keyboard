"""Build the fabrication and assembly orders from the KiCad board and purchasing data."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import pcbnew as pcb

from design_population import NC_FILE, schematic_nc, switch_population


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SOURCES = HERE / "sources"
LAYERS = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask,F.Silkscreen,B.Silkscreen,Edge.Cuts"
BOM_FIELDS = ("Designators", "Quantity", "Process", "Manufacturer", "MPN", "Purchasing specification", "Datasheet")
FILL_FIELDS = ("Component", "Pad", "Net", "DrillX_mm", "DrillY_mm", "DrillDiam_mm", "Top", "Bottom", "Reason")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(rows)


def write_bom(board, pos_path, dest, purchasing):
    fitted = {fp.GetReference(): fp for fp in board.GetFootprints()
              if not fp.IsDNP() and not fp.IsExcludedFromBOM()}
    with pos_path.open(newline="", encoding="utf-8-sig") as stream:
        placed = Counter(row["Ref"] for row in csv.DictReader(stream))
    smt = Counter()
    covered = set()
    rows = []
    with purchasing.open(newline="", encoding="utf-8") as stream:
        for item in csv.DictReader(stream):
            if None in item or None in item.values():
                raise ValueError(f"Malformed purchasing CSV columns at {item.get('Designators')}")
            references = [ref.strip() for ref in item["Designators"].split(",") if ref.strip() in fitted]
            if not references:
                continue
            for ref in references:
                fp = fitted[ref]
                if ref in covered:
                    raise ValueError(f"Duplicate purchasing record for {ref}")
                if (fp.GetValue() != item["Board value"]
                        or fp.GetFPIDAsString() not in item["Footprints"].split("|")):
                    raise ValueError(f"Update purchasing data for {ref}: {fp.GetValue()}, {fp.GetFPIDAsString()}")
                if not item["Manufacturer"] or not item["MPN"]:
                    raise ValueError(f"Missing orderable manufacturer or MPN for {ref}")
                board_mpn = fp.GetFieldText("MPN") if fp.HasField("MPN") else ""
                # A value-only resistor or capacitor gets its order code from
                # the purchasing row matched to its exact value and footprint.
                if not board_mpn and not re.fullmatch(r"[RC]\d+", ref):
                    board_mpn = fp.GetValue()
                if board_mpn and board_mpn != item["MPN"]:
                    raise ValueError(f"Purchasing MPN for {ref} differs from the board: {board_mpn}")
                covered.add(ref)
            if item["Process"] == "SMT":
                smt.update(references)
            rows.append((", ".join(references), len(references), *(item[k] for k in BOM_FIELDS[2:])))
    if fitted.keys() - covered:
        raise ValueError(f"Missing purchasing records for {sorted(fitted.keys() - covered)}")
    if placed != smt:
        raise ValueError(f"Placement/BOM difference: placement only {placed - smt}, BOM only {smt - placed}")
    write_csv(dest, BOM_FIELDS, rows)
    return sum(placed.values()), sum(bool(re.fullmatch(r"SW\d+", ref)) for ref in fitted)


def set_receptacle_pickup(board, pos_path):
    """Use the controlled short-shell pickup point for placement."""
    socket = board.FindFootprintByReference("J1")
    if socket.GetFPIDAsString() != "Atelier:USB_C_YWF_PTCFW_H22A_132":
        raise ValueError("No pickup definition for the selected USB receptacle")
    with pos_path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        fields = reader.fieldnames
        rows = list(reader)
    [row] = [r for r in rows if r["Ref"] == "J1"]
    # Vision-teach a clear part of the short steel roof, offset from its laser welds.
    angle = socket.GetOrientation()
    row["PosX"] = f"{float(row['PosX']) + 1.20 * angle.Cos() + 7.00 * angle.Sin():.6f}"
    row["PosY"] = f"{float(row['PosY']) + 1.20 * angle.Sin() - 7.00 * angle.Cos():.6f}"
    write_csv(pos_path, fields, ([r[field] for field in fields] for r in rows))


def exposed_pads(board):
    """Index solder-mask openings by copper net and external layer."""
    pads = defaultdict(list)
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            for layer, mask in ((pcb.F_Cu, pcb.F_Mask), (pcb.B_Cu, pcb.B_Mask)):
                if not pad.IsOnLayer(layer) or not pad.IsOnLayer(mask):
                    continue
                outline = pcb.SHAPE_POLY_SET()
                pad.TransformShapeToPolygon(outline, layer, pad.GetSolderMaskExpansion(mask), 1000, pcb.ERROR_OUTSIDE)
                pads[(pad.GetNetCode(), layer)].append((fp.GetReference(), pad.GetNumber(), outline))
    return pads


def hole(ref, pad, net, position, diameter, top, bottom, reason):
    return (ref, pad, net, f"{pcb.ToMM(position.x):.6f}", f"{-pcb.ToMM(position.y):.6f}",
            f"{pcb.ToMM(diameter):.3f}", top, bottom, reason)


def write_fill_list(board, dest):
    pads = exposed_pads(board)
    rows = []
    spans = Counter()
    for via in board.GetTracks():
        if not isinstance(via, pcb.PCB_VIA):
            continue
        top = board.GetLayerName(via.TopLayer())
        bottom = board.GetLayerName(via.BottomLayer())
        spans[f"{top}-{bottom}"] += 1
        filled = via.GetFillingMode() == pcb.FILLING_MODE_FILLED
        capped = via.GetCappingMode() == pcb.CAPPING_MODE_CAPPED
        if filled != capped:
            raise ValueError(f"Separate filling and capping instructions required at {via.GetPosition()}")
        if not filled:
            continue
        point = via.GetPosition()
        diameter = via.GetDrillValue()
        owners = set()
        for layer in (pcb.F_Cu, pcb.B_Cu):
            if via.IsOnLayer(layer):
                for ref, number, outline in pads[(via.GetNetCode(), layer)]:
                    if outline.Collide(point, diameter // 2):
                        owners.add((ref, number))
        # The fill instruction belongs to the via even if it is moved clear of every pad.
        ref = ", ".join(r for r, _ in sorted(owners))
        number = ", ".join(n for _, n in sorted(owners))
        reason = "Solder-mask opening intersects drill" if owners else "Board-specified filled and copper-capped via"
        rows.append(hole(ref, number, via.GetNetname(), point, diameter, top, bottom, reason))
    rows.sort()
    # Through-hole component terminals and shell anchors stay open for insertion.
    write_csv(dest, FILL_FIELDS, rows)
    return spans, {"routing_vias": len(rows), "port_lands": 0, "total": len(rows)}


def group_archive(folder, destination):
    with ZipFile(destination, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(folder).as_posix())


def export_orders(args, work):
    board = pcb.LoadBoard(str(args.board))
    key_map = args.pin_map or args.board.with_name("key-pin-map.csv")
    switch_refs = switch_population(board, key_map)
    no_connects = schematic_nc(args.kicad_cli, args.schematic or args.board.with_suffix(".kicad_sch"))
    for (ref, pin), name in no_connects.items():
        footprint = board.FindFootprintByReference(ref)
        pad = footprint.FindPadByNumber(pin) if footprint else None
        if not pad or pad.GetNetname() != name:
            raise ValueError(f"Schematic NC {ref}.{pin} is absent or has the wrong net on the source board")
    fab = work / "fabrication"
    gerber = fab / "Gerber"
    drill = fab / "Drill"
    assembly = work / "assembly"
    for directory in (gerber, drill, assembly):
        directory.mkdir(parents=True)

    def export(product, *options):
        subprocess.run([args.kicad_cli, "pcb", "export", product, *options, args.board], check=True)

    export("gerbers", "--check-zones", "--layers", LAYERS, "-o", str(gerber) + "/")
    export("drill", "--format", "excellon", "--drill-origin", "absolute", "--excellon-units", "mm",
           "--excellon-separate-th", "--excellon-oval-format", "route", "--generate-report",
           "--report-path", drill / "Drill-report.txt", "-o", str(drill) + "/")
    export("ipcd356", "-o", fab / "Atelier65-IPC-D-356.d356")
    write_csv(fab / NC_FILE, ("Reference", "Pin", "Native net"),
              ((ref, pin, name) for (ref, pin), name in sorted(no_connects.items())))
    spans, fill = write_fill_list(board, fab / "Atelier65-filled-vias.csv")
    fab_notes = (args.sources / "Fabrication-notes.txt").read_text(encoding="utf-8")
    (fab / "Fabrication-notes.txt").write_text(fab_notes.format(fill_count=fill["total"]), encoding="utf-8")

    export("gerbers", "--layers", "F.Paste", "-o", str(assembly) + "/")
    # The stencil is ordered separately. Only the fabrication package needs its Gerber job file.
    for job in assembly.glob("*.gbrjob"):
        job.unlink()
    pos = assembly / "Atelier65-front-pos.csv"
    export("pos", "--side", "front", "--format", "csv", "--units", "mm", "--smd-only", "--exclude-dnp", "-o", pos)
    set_receptacle_pickup(board, pos)
    front_count, switch_count = write_bom(board, pos, assembly / "Atelier65-BOM.csv", args.sources / "purchasing.csv")
    notes = (args.sources / "Assembly-notes.txt").read_text(encoding="utf-8")
    (assembly / "Assembly-notes.txt").write_text(notes.format(front_count=front_count, switch_count=switch_count),
                                                 encoding="utf-8")
    films = {}
    for side in ("front", "back"):
        name = f"Atelier65-insulation-{side}.dxf"
        pattern = args.insulation_dir / name
        shutil.copyfile(pattern, assembly / name)
        films[name] = digest(pattern)
    shutil.copyfile(args.firmware, assembly / args.firmware.name)
    shutil.copyfile(args.usb_pinout, assembly / "Atelier65-USB-pinout.pdf")
    shutil.copyfile(args.usb_soldering, assembly / "Atelier65-USB-soldering.pdf")

    layers = []
    for plot in sorted(gerber.iterdir()):
        if plot.suffix != ".gbrjob":
            file_function = re.search(r"%TF\.FileFunction,([^*]+)\*%", plot.read_text(encoding="utf-8"))
            if not file_function:
                raise ValueError(f"Missing X2 layer function in {plot.name}")
            layers.append(file_function[1])
    socket = board.FindFootprintByReference("J1")
    usb_lands = sum(p.GetAttribute() == pcb.PAD_ATTRIB_SMD and p.IsOnLayer(pcb.F_Cu) and not p.GetNumber().startswith("SH")
                    for p in socket.Pads())
    holes = [p for p in socket.Pads() if p.GetAttribute() == pcb.PAD_ATTRIB_PTH]
    anchors = {p.GetNumber() for p in holes if p.GetDrillSize().x != p.GetDrillSize().y and p.GetNetname() == "GND"}
    guides = [p for p in holes if p.GetDrillSize().x == p.GetDrillSize().y and not p.GetNetname()]
    if (socket.GetFPIDAsString() != "Atelier:USB_C_YWF_PTCFW_H22A_132" or usb_lands != 12 or len(holes) != 6
            or anchors != {"SH1", "SH2", "SH3", "SH4"} or len(guides) != 2):
        raise ValueError("Expected YWF 12 top lands, four grounded anchor slots and two isolated plated guides")
    manifest = {"pcb_sha256": digest(args.board), "layers": layers, "plated_vias_by_layer": dict(spans),
                "selective_filled_and_capped_vias": fill["total"], "leaded_switches": switch_count,
                "switch_references": switch_refs, "key_pin_map_sha256": digest(key_map), "declared_no_connects": len(no_connects),
                "front_placements": front_count, "insulation_patterns_sha256": films, "surface_mount_receptacle": socket.GetValue(),
                "soldered_contact_tails": 16, "electrical_padstacks": usb_lands, "grounded_shell_anchors": len(anchors),
                "electrically_unassigned_plated_guides": len(guides), "usb_pinout_sha256": digest(args.usb_pinout),
                "front_oblong_plated_slots": 2, "rear_oblong_plated_slots": 2,
                "fill_breakdown": fill, "firmware_sha256": digest(args.firmware), "archives": {}}
    for folder in (fab, assembly):
        archive = work / f"Atelier65-PCB-{folder.name}.zip"
        group_archive(folder, archive)
        manifest["archives"][archive.name] = digest(archive)

    index = work / "verification.json"
    index.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    for name in (*manifest["archives"], index.name):
        (work / name).replace(args.output / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", type=Path, default=ROOT / "PCB/Atelier65-F446-1k.kicad_pcb")
    parser.add_argument("--pin-map", type=Path, help="Declared key assignments (default: key-pin-map.csv beside the board)")
    parser.add_argument("--schematic", type=Path, help="Native schematic (default: beside the board)")
    parser.add_argument("--sources", type=Path, default=SOURCES, help="Production notes and purchasing.csv")
    parser.add_argument("--firmware", type=Path, default=ROOT / "FIRMWARE/Atelier65-F446-1k-Backlight.bin")
    parser.add_argument("--insulation-dir", type=Path, default=ROOT / "MECHANICAL/review",
                        help="Released front and back insulation patterns and their independent geometry report")
    parser.add_argument("--usb-pinout", type=Path, default=ROOT / "MECHANICAL/review/Atelier65-USB-pinout.pdf")
    parser.add_argument("--usb-soldering", type=Path, default=ROOT / "MECHANICAL/review/Atelier65-USB-soldering.pdf",
                        help="Controlled soldering and inspection drawing for J1")
    parser.add_argument("--kicad-cli", default="kicad-cli")
    parser.add_argument("--output", type=Path, default=ROOT / "build/fab")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output) as temp:
        export_orders(args, Path(temp))


if __name__ == "__main__":
    main()
