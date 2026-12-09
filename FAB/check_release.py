"""Compare the released CAM and assembly orders with the native PCB and purchasing source."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import pcbnew as pcb

from cam_connectivity import connectivity
from inspect_cam import drills, equal_rows, ipc, need, outline, xy

ROOT = Path(__file__).resolve().parents[1]
PLOTS = {"Copper,L1,Top", "Copper,L2,Inr", "Copper,L3,Inr", "Copper,L4,Bot", "Legend,Top", "Legend,Bot",
         "Soldermask,Top", "Soldermask,Bot", "Profile,NP", "Paste,Top"}
LAYERS = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask,F.Silkscreen,B.Silkscreen,Edge.Cuts,F.Paste"


def member(archive, suffix):
    name, = [n for n in archive.namelist() if n.endswith(suffix)]
    return archive.read(name)


def csv_rows(blob):
    return list(csv.DictReader(io.StringIO(blob.decode("utf-8-sig"))))


def gerber_function(data):
    return re.search(rb"%TF\.FileFunction,([^*]+)\*%", data)[1].decode()


def artwork_commands(data):
    # Keep all geometry, apertures, net attributes and modal state, only discard the two clocks.
    return [s for s in data.splitlines() if not s.startswith((b"%TF.CreationDate,", b"G04 Created by KiCad "))]


def plots(args, source, fabrication, assembly):
    job = json.loads(member(fabrication, ".gbrjob"))
    archived = {}
    for layer in job["FilesAttributes"]:
        blob = fabrication.read("Gerber/" + layer["Path"])
        function = gerber_function(blob)
        # The job schema uses Profile and SolderMask; the Gerber X2 header adds
        # the non-plated outline subtype and spells mask with a lower-case m.
        job_function = "Profile,NP" if layer["FileFunction"] == "Profile" else layer["FileFunction"]
        need(function.casefold() == job_function.casefold() and function not in archived,
             f"Gerber job layer mismatch or duplication: {layer['Path']}")
        archived[function] = blob
    gerbers = {"Gerber/" + layer["Path"] for layer in job["FilesAttributes"]}
    need(gerbers == {n for n in fabrication.namelist() if n.startswith("Gerber/") and not n.endswith(".gbrjob")},
         "Fabrication archive contains a Gerber absent from the job")
    stencil = member(assembly, ".gtp")
    archived[gerber_function(stencil)] = stencil
    need(set(archived) == PLOTS, "Unexpected archived Gerber layers")
    with TemporaryDirectory() as work:
        subprocess.run([args.kicad_cli, "pcb", "export", "gerbers", "--check-zones", "--layers", LAYERS,
                        "-o", work + "/", str(args.board)], check=True, stdout=subprocess.DEVNULL)
        fresh_files = [p for p in Path(work).iterdir() if p.suffix != ".gbrjob"]
        compared = {}
        for path in fresh_files:
            data = path.read_bytes()
            function = gerber_function(data)
            need(function in archived and function not in compared, f"Unexpected freshly plotted layer {function}")
            commands = artwork_commands(archived[function])
            need(commands == artwork_commands(data), f"{function} Gerber command stream differs from native board plot")
            compared[function] = len(commands)
        need(set(compared) == PLOTS, "Missing source plot")
        fresh_job = json.loads(next(Path(work).glob("*.gbrjob")).read_bytes())
        for key in ("GeneralSpecs", "DesignRules", "MaterialStackup"):
            need(job[key] == fresh_job[key], f"Gerber job {key} differs from the board")
    return {"compared_gerber_lines": dict(sorted(compared.items())), "edge_cuts": outline(source, archived["Profile,NP"].decode()),
            "finished_thickness_mm": job["GeneralSpecs"]["BoardThickness"], "finish": job["GeneralSpecs"]["Finish"],
            "copper_um_top_to_bottom": [round(1000 * l["Thickness"]) for l in job["MaterialStackup"] if l["Type"] == "Copper"]}


def paste(board, assembly):
    data = member(assembly, ".gtp").decode()
    need("%FSLAX46Y46*%" in data and "%MOMM*%" in data, "Unsupported paste file format")
    expected = Counter()
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.IsOnLayer(pcb.F_Paste):
                expected[fp.GetReference(), *xy(pad.GetPosition())] += 1
            need(not pad.IsOnLayer(pcb.B_Paste), "Board also requires a bottom stencil")
    actual = Counter()
    ref = None
    for line in data.splitlines():
        if line.startswith("%TO.C,"):
            ref = line[6:-2]
        elif line == "%TD*%":
            ref = None
        elif line.startswith("X"):
            m = re.fullmatch(r"X(-?\d+)Y(-?\d+)D03\*", line)
            need(ref and m, f"Unsupported stencil operation {line}, ref={ref}")
            actual[ref, int(m[1]), int(m[2])] += 1
        elif line.startswith(("G36", "G37")):
            raise ValueError("Stencil contains regions, requires polygon comparison")
    equal_rows(actual, expected, "Stencil aperture position or reference")
    return {"front_apertures": actual.total(), "front_components": len({k[0] for k in actual}), "bottom_apertures": 0}


def assembly_data(board, package, purchasing):
    fitted = {f.GetReference(): f for f in board.GetFootprints() if not f.IsExcludedFromBOM() and not f.IsDNP()}
    excluded = sorted(f.GetReference() for f in board.GetFootprints() if f.IsExcludedFromBOM() or f.IsDNP())
    parts = {}
    with purchasing.open(encoding="utf-8-sig", newline="") as stream:
        for group in csv.DictReader(stream):
            for ref in group["Designators"].split(","):
                ref = ref.strip()
                need(ref not in parts, f"Duplicate purchasing reference {ref}")
                parts[ref] = group

    seen, smt, generic, process = set(), set(), [], Counter()
    for group in csv_rows(member(package, "-BOM.csv")):
        refs = [r.strip() for r in group["Designators"].split(",")]
        need(len(refs) == int(group["Quantity"]), f"Invalid BOM order quantity, {refs}")
        for ref in refs:
            need(ref not in seen and ref in fitted and ref in parts, f"Unexpected or duplicate BOM designator {ref}")
            seen.add(ref)
            fp, part = fitted[ref], parts[ref]
            need(fp.GetValue() == part["Board value"] and fp.GetFPIDAsString() in part["Footprints"].split("|"),
                 f"Board value/footprint differs from purchasing specification, {ref}")
            for field in ("MPN", "Manufacturer", "Purchasing specification", "Process"):
                need(group[field] == part[field], f"Delivered BOM differs from purchasing source for {ref} / {field}")
            if "Datasheet" in part:
                need(group.get("Datasheet") == part["Datasheet"], f"Source/order datasheet differs for {ref}")
                if part["Datasheet"]:
                    need(part["Datasheet"].startswith(("https://", "http://")), f"Unexpected datasheet link for {ref}")
            if fp.HasField("MPN") and fp.GetFieldText("MPN"):
                need(fp.GetFieldText("MPN") == group["MPN"], f"Board-pinned MPN and order differ, {ref}")
            if group["Process"] == "SMT":
                smt.add(ref)
        process[group["Process"]] += len(refs)
        if not group["MPN"] or not group["Manufacturer"]:
            generic.append({"designators": refs, "specification": group["Purchasing specification"]})
    need(seen == set(fitted), f"Incomplete BOM coverage: {set(fitted) - seen}")

    placed = set()
    for row in csv_rows(member(package, "-pos.csv")):
        ref = row["Ref"]
        need(ref not in placed and ref in smt, f"Unexpected or duplicate placement {ref}")
        placed.add(ref)
        fp = fitted[ref]
        need(fp.GetLayer() == pcb.F_Cu and row["Side"] == "top", f"Placement side {ref}")
        need(row["Val"] == fp.GetValue() and row["Package"] == fp.GetFPIDAsString().split(":", 1)[1],
             f"Placement value or package {ref}")
        angle_error = (float(row["Rot"]) - fp.GetOrientationDegrees() + 180) % 360 - 180
        a, b = xy(fp.GetPosition())
        need(abs(angle_error) < 1e-6 and abs(float(row["PosX"]) * 1e6 - a) < 0.51
             and abs(float(row["PosY"]) * 1e6 - b) < 0.51, f"Position or angle of {ref}")
    need(placed == smt, f"SMT placements omitted {smt - placed}")
    linked = {r for r in seen if parts[r].get("Datasheet")}
    tp = {fp.GetReference(): {"label": fp.GetValue(), "net": next(iter(fp.Pads())).GetNetname()}
          for fp in board.GetFootprints() if re.fullmatch(r"TP\d+", fp.GetReference())}
    return {"fitted_designators": len(fitted), "process_counts": dict(process), "front_placements": len(placed),
            "excluded_from_population": excluded, "designators_with_purchasing_datasheet_link": len(linked),
            "purchasing_groups_without_fixed_mpn_or_manufacturer": generic,
            "designators_without_fixed_mpn_or_manufacturer": sum(len(g["designators"]) for g in generic),
            "probe_points": dict(sorted(tp.items())), "probe_label_net_mismatches": [k for k in sorted(tp) if tp[k]["label"] != tp[k]["net"]]}


def fill(board, fabrication):
    expected, actual = Counter(), Counter()
    exposed = {pcb.F_Cu: [], pcb.B_Cu: []}
    socket = board.FindFootprintByReference("J1")
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            for layer, mask in ((pcb.F_Cu, pcb.F_Mask), (pcb.B_Cu, pcb.B_Mask)):
                if pad.IsOnLayer(layer) and pad.IsOnLayer(mask):
                    poly = pcb.SHAPE_POLY_SET()
                    pad.TransformShapeToPolygon(poly, layer, pad.GetSolderMaskExpansion(mask), 1000, pcb.ERROR_OUTSIDE)
                    exposed[layer].append((poly.BBox(), poly, fp.GetReference(), pad.GetNumber()))
    for pad in socket.Pads():
        drill = pad.GetDrillSize().x
        if drill:
            expected["J1", pad.GetNumber(), pad.GetNetname(), *xy(pad.GetPosition()), drill, "F.Cu", "B.Cu"] += 1

    unfilled_openings = []
    for via in board.GetTracks():
        if not isinstance(via, pcb.PCB_VIA):
            continue
        pos, dia = via.GetPosition(), via.GetDrillValue()
        drilled = pcb.BOX2I(pcb.VECTOR2I(pos.x - dia // 2, pos.y - dia // 2), pcb.VECTOR2I(dia, dia))
        owners = set()
        for layer, polygons in exposed.items():
            if via.IsOnLayer(layer):
                for box, poly, ref, number in polygons:
                    if box.Intersects(drilled) and poly.Collide(pos, dia // 2):
                        owners.add((ref, number))
        filled = via.GetFillingMode() == pcb.FILLING_MODE_FILLED
        capped = via.GetCappingMode() == pcb.CAPPING_MODE_CAPPED
        need(filled == capped, "Via has mismatched fill and cap specification")
        if owners and not filled:
            unfilled_openings.append({"pad_ids": sorted(owners), "drill_xy_nm": xy(pos), "net": via.GetNetname()})
        if filled:
            ref = ", ".join(r for r, _ in sorted(owners))
            pad = ", ".join(n for _, n in sorted(owners))
            expected[ref, pad, via.GetNetname(), *xy(pos), dia, board.GetLayerName(via.TopLayer()),
                     board.GetLayerName(via.BottomLayer())] += 1
    for row in csv_rows(member(fabrication, "-filled-vias.csv")):
        actual[row["Component"], row["Pad"], row["Net"], *(round(float(row[k]) * 1e6) for k in
               ("DrillX_mm", "DrillY_mm", "DrillDiam_mm")), row["Top"], row["Bottom"]] += 1
    equal_rows(actual, expected, "Selective fill list (owner, net, bore, coordinates, span)")
    return {"listed_sites": actual.total(), "drilled_J1_solder_lands": sum(v for k, v in actual.items() if k[0] == "J1"),
            "unlisted_via_drills_intersecting_external_pad_openings": unfilled_openings}


def package_notes(board, fabrication, assembly, source_dir):
    filled = csv_rows(member(fabrication, "-filled-vias.csv"))
    pos = csv_rows(member(assembly, "-pos.csv"))
    switches = [fp for fp in board.GetFootprints() if re.fullmatch(r"SW\d+", fp.GetReference()) and not fp.IsDNP()]
    values = {"fill_count": len(filled), "front_count": len(pos), "switch_count": len(switches)}
    for package, name in ((fabrication, "Fabrication-notes.txt"), (assembly, "Assembly-notes.txt")):
        text = (source_dir / name).read_text(encoding="utf-8").format(**values)
        need(package.read(name).decode() == text, f"The ordered {name} differs from the source or population counts")

    socket = board.FindFootprintByReference("J1")
    expected_nets = {"A1_B12": "GND", "A4_B9": "VBUS", "A5": "CC1", "A6_B6": "PORT_DP", "A7": "PORT_DN",
                     "A9_B4": "VBUS", "A12_B1": "GND", "B5": "CC2", "B7": "PORT_DN", "SH1": "GND", "SH2": "GND"}
    lands = {p.GetNumber(): p.GetNetname() for p in socket.Pads()}
    need(lands == expected_nets, "Edge connector lands or nets differ from the assembly drawing")
    contacts = [p for p in socket.Pads() if p.GetNumber() not in {"SH1", "SH2"}]
    side_counts = [sum(p.IsOnLayer(layer) for p in contacts) for layer in (pcb.F_Cu, pcb.B_Cu)]
    need(side_counts == [7, 7], "Edge connector does not have seven tail lands on each face")
    for ref, cc in (("R1", "CC1"), ("R2", "CC2")):
        resistor = board.FindFootprintByReference(ref)
        need({p.GetNetname() for p in resistor.Pads()} == {cc, "GND"} and resistor.GetValue() == "5.1 kΩ",
             f"USB sink termination at {ref}")
    return {"text_templates_match": True, "receptacle": socket.GetValue(), "contact_lands_top_bottom": side_counts,
            "grounded_shell_anchors": sorted(p for p in lands if p.startswith("SH")), "independent_cc_pulldowns_ohm": 5100}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", type=Path, default=ROOT / "PCB/Atelier65-F446-1k.kicad_pcb")
    parser.add_argument("--fab", type=Path, default=ROOT / "FAB")
    parser.add_argument("--firmware", type=Path, default=ROOT / "FIRMWARE/Atelier65-F446-1k-Backlight.bin")
    parser.add_argument("--kicad-cli", default="kicad-cli")
    parser.add_argument("--output", type=Path, default=ROOT / "FAB/release-check.json")
    args = parser.parse_args()
    board = pcb.LoadBoard(str(args.board))
    fab_path = args.fab / "Atelier65-PCB-fabrication.zip"
    asm_path = args.fab / "Atelier65-PCB-assembly.zip"
    source = args.fab / "sources/purchasing.csv"
    manifest = json.loads((args.fab / "verification.json").read_bytes())
    digests = {p.name: sha256(p.read_bytes()).hexdigest() for p in (args.board, fab_path, asm_path, args.firmware, source)}
    report = {"inputs_sha256": digests, "kicad": pcb.Version(), "checks": {}, "errors": {}, "open_items": []}

    def check(name, func, *params):
        try:
            report["checks"][name] = func(*params)
        except (ValueError, KeyError, IndexError, TypeError, subprocess.CalledProcessError) as exc:
            report["errors"][name] = str(exc)

    def check_manifest(package):
        for path in (fab_path, asm_path):
            need(digests[path.name] == manifest["archives"][path.name], f"{path.name} differs from manifest")
        need(manifest["pcb_sha256"] == digests[args.board.name], "Board differs from package manifest")
        need(manifest["firmware_sha256"] == digests[args.firmware.name] == sha256(member(package, ".bin")).hexdigest(),
             "Flash image differs from repository or order manifest")
        return {"source_board_and_archives_match": True, "packaged_flash_image_matches": True}

    with ZipFile(fab_path) as fab, ZipFile(asm_path) as asm:
        check("manifest", check_manifest, asm)
        check("gerber_and_outline", plots, args, board, fab, asm)
        check("excellon", drills, board, fab)
        ipc_data = member(fab, ".d356").decode()
        check("ipc_d356", ipc, board, ipc_data)
        check("cam_connectivity", connectivity, fab, ipc_data)
        check("selective_fill", fill, board, fab)
        check("stencil", paste, board, asm)
        check("assembly", assembly_data, board, asm, source)
        check("order_instructions", package_notes, board, fab, asm, source.parent)
    assembly = report["checks"].get("assembly", {})
    if assembly.get("designators_without_fixed_mpn_or_manufacturer"):
        report["open_items"].append("PCB BOM contains parts specified by value and package without a named manufacturer/MPN.")
    if assembly.get("probe_label_net_mismatches"):
        report["open_items"].append("Board test-point labels differ from their electrical net names; reconcile fixture instructions.")
    if report["checks"].get("selective_fill", {}).get("unlisted_via_drills_intersecting_external_pad_openings"):
        report["open_items"].append("Unfilled via drill(s) intersect an external pad opening. Review the assembly process.")
    report["file_comparison_passed"] = not report["errors"]
    report["scope"] = "Digital PCBA release comparison. Vendor process capability, physical first article and complete keyboard procurement are separate."
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(args.output), "errors": report["errors"], "open_items": report["open_items"]}, ensure_ascii=False))
    return int(bool(report["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
