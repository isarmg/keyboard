"""Export and independently verify the USB13 supplier orders. Requires KiCad 10, Gerbonara and Shapely.

Run from a checkout with its common FAB/ CAM readers. Only publish after all gates pass:
    python3 Atelier65-USB13/FAB/release.py --output build/usb13-fab
"""
import argparse
import csv
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import pcbnew as pcb

HERE = Path(__file__).resolve().parent
VARIANT = HERE.parent
SHARED = VARIANT.parent / "FAB"
sys.path.insert(0, str(SHARED))
import check_release as review
import export as manufacture
from cam_connectivity import connectivity
from design_population import NC_FILE, switch_population
from inspect_cam import drills, ipc, need
from stencil import inspect_stencil
import connector

NAME = "Atelier65-USB13"
FAB_ZIP, ASM_ZIP = (f"{NAME}-{v}.zip" for v in ("Fabrication", "Assembly"))
BOARD = f"PCB/{NAME}.kicad_pcb"
PIN_MAP = "PCB/key-pin-map.csv"
USB_MAP = "PCB/YWF-PTCFW-H22A-132-pinout.csv"
BIN = f"FIRMWARE/{NAME}.bin"
NOTES = ("Fabrication-notes.txt", "Assembly-notes.txt")
ACCEPTANCE = "FAB/YWF-first-article.md"
QMK = "FIRMWARE/atelier65_usb13/keyboard.json"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def command(cli, *args):
    subprocess.run([cli, *map(str, args)], check=True, stdout=subprocess.DEVNULL)


def parts_file(board, source, output):
    """Use the shared purchasing catalogue, but R169 is USB13's enable pulldown, not LED69."""
    fitted = {f.GetReference() for f in board.GetFootprints() if not f.IsDNP() and not f.IsExcludedFromBOM()}
    with source.open(encoding="utf-8", newline="") as src, output.open("w", encoding="utf-8", newline="") as dst:
        rows = csv.DictReader(src)
        writer = csv.DictWriter(dst, rows.fieldnames, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            refs = [r.strip() for r in row["Designators"].split(",")]
            dest = [ref for ref in refs if ref in fitted and ref != "R169"]
            if "R4" in refs and "R7" in fitted:
                dest.append("R7")  # Same 10k 0402; dedicated BOOT1 bias for USB13.
            if "R10" in refs and "R169" in fitted:
                dest.append("R169")
            if dest:
                footprints = row["Footprints"]
                # Offset copper at an excerpt boundary does not change the orderable switch.
                kailh = "Atelier:SW_Kailh_PG1353_DeepSea_Mini_Islet_Soldered"
                if footprints == kailh and {"SW5", "SW20", "SW18"}.intersection(dest):
                    footprints += "|" + kailh + "_Edge"
                writer.writerow({**row, "Designators": ", ".join(dest), "Footprints": footprints})


def family(board, mapping):
    refs = switch_population(board, mapping)
    with mapping.open(encoding="utf-8", newline="") as source:
        keys = list(csv.DictReader(source))
    led_refs = {f.GetReference() for f in board.GetFootprints() if f.GetValue() == "LTW-C191DS5"}
    need(led_refs == {"LED" + str(100 + int(k[2:])) for k in refs}, "Expected a dedicated white LED at each switch")
    need(len(refs) == 12 and all(float(row["width_u"]) == 1 for row in keys)
         and any(row["switch"] == "SW18" and row["base"] == "Space" for row in keys),
         "Expected twelve 1U keys with SW18 as Space")
    socket = board.FindFootprintByReference("J1")
    need(socket and socket.GetValue() == "PTCFW-H22A-132" and
         socket.GetFPIDAsString() == "Atelier:USB_C_YWF_PTCFW_H22A_132", "Not a YWF USB13 board")
    need(board.GetCopperLayerCount() == 4 and board.GetDesignSettings().GetBoardThickness() == 800000,
         "Expected the 0.80 mm four-layer USB13 board")
    return refs


def final_topology(board):
    """Reject the intermediate YWF board lacking the Caps LED or a defined ROM BOOT1 level."""
    def signal(ref, pin):
        footprint = board.FindFootprintByReference(ref)
        pad = footprint.FindPadByNumber(pin) if footprint else None
        need(pad and pad.GetNetname(), f"Unconnected or absent {ref}.{pin}")
        return pad.GetNetname()
    caps = signal("U1", "H3")
    need(caps == "CAPS_LED" and caps == signal("R9","1") and signal("R9","2") == signal("LED1","2")
         and signal("LED1","1") == "GND", "Caps indicator must be wired from PC2 through R9 to LED1")
    boot = signal("U1","J5")
    need(boot != "GND" and not boot.startswith("unconnected-(")
         and {signal("R7","1"), signal("R7","2")} == {boot, "GND"}, "BOOT1 must have a physical R7 pulldown")
    for ref, net in (("R1","CC1"), ("R2","CC2")):
        need({signal(ref,"1"), signal(ref,"2")} == {net,"GND"}, f"Missing {net} pull-down")
    return {"caps_gpio": "PC2", "boot1_gpio": "PB2", "boot1_bias": "R7 10k to GND"}


def net_intent(board, xml):
    doc = ET.fromstring(xml)
    footprints = {f.GetReference(): f for f in board.GetFootprints()}
    components = {c.attrib["ref"]: c for c in doc.findall("components/comp") if c.findtext("footprint")}
    need(components.keys() == footprints.keys(), "USB13 schematic and PCB component sets differ")
    expected, isolated = {}, {}
    for group in doc.findall("nets/net"):
        nodes = group.findall("node")
        name = group.attrib["name"]
        for node in nodes:
            pin = (node.attrib["ref"], node.attrib["pin"])
            need(pin not in expected, f"Duplicate schematic terminal {pin}")
            expected[pin] = name
            nc = "no_connect" in node.attrib.get("pintype", "").split("+")
            need(nc == name.startswith("unconnected-(") and (not nc or len(nodes) == 1),
                 f"Incorrect explicit schematic no-connect at {pin}")
            if nc:
                isolated[pin] = name
    actual = {}
    for ref, fp in footprints.items():
        spec = components[ref]
        need(spec.findtext("value") == fp.GetValue() and spec.findtext("footprint") == fp.GetFPIDAsString(),
             f"Schematic/PCB value or footprint mismatch: {ref}")
        for pad in fp.Pads():
            if pad.GetNumber():
                actual[ref, pad.GetNumber()] = pad.GetNetname()
    need(actual == expected, f"Schematic/PCB terminal mismatch: {list(actual.items() ^ expected.items())[:4]}")
    need({("J1","A8"), ("J1","B8")} <= isolated.keys(), "Missing independent J1 SBU no-connects")
    return isolated


def write_order(path, folder):
    """Stable ZIP headers. Normalize only KiCad's generated wall-clock metadata, never geometry."""
    with ZipFile(path, "w") as archive:
        for item in sorted(p for p in folder.rglob("*") if p.is_file()):
            data = item.read_bytes()
            if item.suffix in {".gbl",".gbo",".gbs",".gm1",".gtl",".gto",".gts",".g1",".g2",".gtp"}:
                data = b"\n".join(line for line in data.splitlines()
                                   if not line.startswith((b"%TF.CreationDate,", b"G04 Created by KiCad "))) + b"\n"
            elif item.suffix == ".drl":
                data = b"\n".join(line for line in data.splitlines()
                                   if not line.startswith((b"; DRILL file KiCad ", b"; #@! TF.CreationDate,"))) + b"\n"
            elif item.suffix == ".gbrjob":
                job = json.loads(data)
                job["Header"].pop("CreationDate", None)
                data = (json.dumps(job, indent=2, ensure_ascii=False) + "\n").encode()
            elif item.name == "Drill-report.txt":
                data = b"\n".join(line for line in data.splitlines() if not line.startswith(b"Created on ")) + b"\n"
            info = ZipInfo(item.relative_to(folder).as_posix())
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=6)


def orders(cli, variant, work, board, isolated, refs, purchase):
    fab, asm = work / "fabrication", work / "assembly"
    gerber, drill = fab / "Gerber", fab / "Drill"
    for d in (gerber, drill, asm):
        d.mkdir(parents=True)
    native = variant / BOARD
    def export(kind, *opts):
        command(cli, "pcb", "export", kind, *opts, native)
    export("gerbers", "--check-zones", "--layers", manufacture.LAYERS, "-o", str(gerber) + "/")
    export("drill", "--format", "excellon", "--drill-origin", "absolute", "--excellon-units", "mm",
           "--excellon-separate-th", "--excellon-oval-format", "route", "--generate-report",
           "--report-path", drill / "Drill-report.txt", "-o", str(drill) + "/")
    export("ipcd356", "-o", fab / f"{NAME}-IPC-D-356.d356")
    manufacture.write_csv(fab / NC_FILE, ("Reference", "Pin", "Native net"),
                          ((ref, pin, net) for (ref, pin), net in sorted(isolated.items())))
    _, fills = manufacture.write_fill_list(board, fab / f"{NAME}-filled-vias.csv")
    export("gerbers", "--check-zones", "--layers", "F.Paste", "-o", str(asm) + "/")
    for job in asm.glob("*.gbrjob"):
        job.unlink()
    pos = asm / f"{NAME}-front-pos.csv"
    export("pos", "--side", "front", "--format", "csv", "--units", "mm", "--smd-only", "--exclude-dnp", "-o", pos)
    manufacture.set_receptacle_pickup(board, pos)
    front, switches = manufacture.write_bom(board, pos, asm / f"{NAME}-BOM.csv", purchase)
    need(switches == len(refs), "Wrong through-hole key count")
    values = dict(fill_count=fills["total"], front_count=front, switch_count=switches)
    for name, dest in zip(NOTES, (fab, asm)):
        (dest / name).write_text((HERE / "sources" / name).read_text(encoding="utf-8").format(**values), encoding="utf-8")
    shutil.copyfile(variant / ACCEPTANCE, fab / Path(ACCEPTANCE).name)
    for source in (ACCEPTANCE, USB_MAP, BIN):
        shutil.copyfile(variant / source, asm / Path(source).name)
    for name, folder in ((FAB_ZIP, fab), (ASM_ZIP, asm)):
        write_order(work / name, folder)
    return front, fills["total"]


def validate_cam(cli, native, board, work, isolated, purchase):
    with ZipFile(work / FAB_ZIP) as fab, ZipFile(work / ASM_ZIP) as asm:
        need(fab.testzip() is None and asm.testzip() is None, "Archive CRC failed")
        ipc_text = review.member(fab, ".d356").decode()
        checks = {
            "gerbers": review.plots(SimpleNamespace(kicad_cli=cli, board=native), board, fab, asm),
            "drills": drills(board, fab), "ipc": ipc(board, ipc_text, isolated),
            "connectivity": connectivity(fab, ipc_text), "selective_fill": review.fill(board, fab),
            "usb": connector.inspect(board, fab, asm, review.member), "assembly": review.assembly_data(board, asm, purchase)}
        refs = {r["Ref"] for r in review.csv_rows(review.member(asm, "-pos.csv"))}
        checks["stencil"] = inspect_stencil(board, review.member(asm,".gtp"), review.member(fab,".gtl"),
                                            review.member(fab,".gts"), refs, asm.read(NOTES[1]).decode())
        spans = checks["drills"]["hits_by_file_function"]
        need(set(spans) == {"Plated,1,2,Blind", "Plated,3,4,Blind", "Plated,1,4,PTH", "NonPlated,1,4,NPTH"},
             "Missing or unexpected drill span")
        x0, y0, x1, y1 = checks["gerbers"]["edge_cuts"]["centerline_bounds_mm"]
        need(abs(x1-x0-70.94) < .001 and abs(y1-y0-51.20) < .001, "Native profile differs from the named USB13 order size")
        return checks


def bindings(variant):
    pcbdir = variant / "PCB"
    names = [BOARD, PIN_MAP, USB_MAP, BIN, "FIRMWARE/verification.json", ACCEPTANCE, QMK]
    for pat in ("*.kicad_sch", "*.kicad_sym", "*.kicad_pro", "*.kicad_dru", "Atelier.pretty/*.kicad_mod",
                "sym-lib-table", "fp-lib-table"):
        names.extend(p.relative_to(variant).as_posix() for p in pcbdir.glob(pat))
    return {name: digest(variant / name) for name in sorted(set(names))}


def verify_firmware(variant, hashes):
    keyboard = json.loads((variant / QMK).read_bytes())
    need(keyboard["indicators"]["caps_lock"] == "C2" and int(keyboard["usb"]["vid"], 16) == 0xFEED
         and int(keyboard["usb"]["pid"], 16) == 0x677D, "Wrong firmware family, USB identity or Caps GPIO")
    firmware = json.loads((variant / "FIRMWARE/verification.json").read_bytes())
    need(firmware["binary_sha256"] == hashes[BIN] and firmware["pin_map_sha256"] == hashes[PIN_MAP]
         and firmware["pcb_sha256"] == hashes[BOARD],
         "USB13 flash verification does not match the binary, key map and native board")


def native_checks(cli, variant, scratch, board):
    schematic = (variant / BOARD).with_suffix(".kicad_sch")
    need(schematic.is_file(), "A dedicated native USB13 schematic is required; the 70-key or old HK board is not a substitute")
    xml = scratch / "netlist.xml"
    command(cli, "sch", "export", "netlist", "--format","kicadxml", "-o", xml, schematic)
    isolated = net_intent(board, xml.read_bytes())
    summary = {}
    for kind, mode, path, extras in (("sch","erc",schematic,[]),("pcb","drc",variant/BOARD,["--schematic-parity"])):
        out = scratch / f"release-{mode}.json"
        command(cli, kind, mode, "--format","json","--severity-all", *extras, "-o", out, path)
        data = json.loads(out.read_bytes())
        rows = data.get("violations", []) if mode == "drc" else [r for s in data["sheets"] for r in s["violations"]]
        errors = [r for r in rows if r["severity"] == "error"]
        need(not errors, f"KiCad {mode} errors: {[r['type'] for r in errors[:5]]}")
        if mode == "drc":
            need(not data["unconnected_items"] and not data["schematic_parity"], "KiCad DRC: unrouted pads or schematic differences")
        summary[mode] = {"errors": len(errors), "warnings_by_rule": dict(Counter(r["type"] for r in rows if r["severity"] == "warning"))}
        if mode == "drc":
            summary[mode].update(unconnected=0, schematic_parity_mismatches=0)
        data.pop("date", None)
        write_json(out, data)
    return isolated, summary


def release(variant, destination, cli):
    source, destination = variant.resolve(), destination.resolve()
    sources = bindings(source)
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        # KiCad may rewrite the project sidecar while reading ERC/DRC settings.
        # Run it on a complete, hash-checked snapshot rather than dirtying the checkout.
        variant = work / "input"
        for name, expected in sources.items():
            target = variant / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, target)
            need(digest(target) == expected, f"Input changed before export: {name}")
        native = variant / BOARD
        board = pcb.LoadBoard(str(native))
        refs = family(board, variant / PIN_MAP)
        topology = final_topology(board)
        verify_firmware(variant, sources)
        isolated, native_summary = native_checks(cli, variant, work, board)
        data = SHARED / "sources/purchasing.csv"
        purchase = work / "purchasing.csv"
        parts_file(board, data, purchase)
        front, filled = orders(cli, variant, work, board, isolated, refs, purchase)
        checks = validate_cam(cli, native, board, work, isolated, purchase)
        checks["topology"] = topology
        checks["native"] = native_summary
        with ZipFile(work / ASM_ZIP) as archive:
            for file in (ACCEPTANCE, BIN, USB_MAP):
                need(sha256(archive.read(Path(file).name)).hexdigest() == sources[file], f"Wrong attachment: {file}")
        current = bindings(source)
        changed = sorted(k for k in sources.keys() | current.keys() if current.get(k) != sources.get(k))
        need(not changed, f"Design inputs changed during export, retry from one revision: {changed}")
        outfiles = {name: work / name for name in (FAB_ZIP, ASM_ZIP, "release-drc.json", "release-erc.json")}
        for folder, name in (("assembly", f"{NAME}-BOM.csv"), ("assembly",f"{NAME}-front-pos.csv"),
                             ("fabrication",f"{NAME}-filled-vias.csv"),("fabrication",NOTES[0]),("assembly",NOTES[1])):
            outfiles[name] = work / folder / name
        report = {"board_sha256": sources[BOARD], "binary_sha256": sources[BIN],
                  "fabrication_zip_sha256": digest(work / FAB_ZIP), "assembly_zip_sha256": digest(work / ASM_ZIP),
                  "drc_report_sha256": digest(work / "release-drc.json"), "erc_report_sha256": digest(work / "release-erc.json"),
                  "native_drc_erc_and_schematic_pcb_parity_passed": True, "kicad": pcb.Version(),
                  "front_reflow_positions": front, "populated_through_hole_switches": len(refs), "filled_via_count": filled,
                  "explicitly_isolated_electrical_pins": len(isolated), "source_sha256": sources,
                  "purchasing_catalogue_sha256": digest(data), "checks": checks,
                  "order_tools_sha256": {str(p.relative_to(VARIANT.parent)): digest(p) for p in
                                         [HERE / "release.py", HERE / "connector.py", *(HERE / "sources" / n for n in NOTES),
                                          *(SHARED / n for n in ("export.py", "check_release.py", "inspect_cam.py",
                                                                  "cam_connectivity.py", "design_population.py","stencil.py"))]},
                  "notes": "Digital first article only. Plating, actual-lot mating and electrical, stencil, loaded clearance and physical process approval are pending."}
        write_json(work / "verification.json", report)
        outfiles["verification.json"] = work / "verification.json"
        destination.mkdir(parents=True, exist_ok=True)
        # Stage on the destination filesystem; publish the manifest only after both orders.
        with TemporaryDirectory(dir=destination) as temp:
            staged = Path(temp)
            for name, file in outfiles.items():
                shutil.copyfile(file, staged / name)
            for name in outfiles:
                (staged / name).replace(destination / name)
    print(f"USB13 {sources[BOARD][:12]}: {front} SMT, {len(refs)} switches; both supplier orders verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", type=Path, default=VARIANT, help="USB13 source tree")
    parser.add_argument("--output", type=Path, default=VARIANT.parent / "build/usb13-fab",
                        help="Independent directory; production files are published only after all validations pass")
    parser.add_argument("--kicad-cli", default="kicad-cli")
    args = parser.parse_args()
    release(args.variant, args.output, args.kicad_cli)
