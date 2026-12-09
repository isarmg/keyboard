"""Run native KiCad ERC, compare its XML netlist with the board, and publish the four-sheet PDF.

Run with Python providing KiCad's pcbnew and PyMuPDF, and kicad-cli on PATH.
Use --archive FILE to repeat the checks on the archived project without changing it.
"""
import argparse
import csv
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from uuid import UUID
import xml.etree.ElementTree as ET
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
NAME = "Atelier65-F446-1k"
BOARD = NAME + ".kicad_pcb"
SHEETS = (NAME + ".kicad_sch", "controller.kicad_sch", "keys-01-34.kicad_sch", "keys-35-70.kicad_sch")
LOCAL_FOOTPRINTS = tuple("Atelier.pretty/" + name + ".kicad_mod" for name in (
    "C_0402_1005Metric_CompactSilk", "Crystal_SMD_3225-4Pin_CompactSilk", "MountingHole_2.20mm_4mm_Seat",
    "SW_Kailh_PG1353_DeepSea_Mini_Islet_Soldered", "USB_C_YWF_PTCFW_H22A_132"))
CUSTOMER_PINOUT = "YWF-PTCFW-H22A-132-pinout.csv"
SOURCES = (BOARD, CUSTOMER_PINOUT, NAME + ".kicad_pro", *SHEETS, "Atelier.kicad_sym", "sym-lib-table", "fp-lib-table", *LOCAL_FOOTPRINTS)
PDF = "Atelier65-schematic.pdf"
REPORT = "schematic-check.json"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def nanometers(mm):
    # KiCad FromMM truncates some binary floats, including 4.10 mm, by one nm.
    return round(mm * 1_000_000)


def hexdigest(data):
    return sha256(data).hexdigest()


def native(cli, *args):
    return subprocess.run([cli, *map(str, args)], text=True, capture_output=True, check=True).stdout.strip()


def read_netlist(cli, project):
    destination = project / "netlist.xml"
    native(cli, "sch", "export", "netlist", "--format", "kicadxml", "-o", destination, project / SHEETS[0])
    return ET.parse(destination).getroot()


def usb_interface(result, receptacle, pinout_path):
    """Prove both orientations terminate at independent Rd and the MCU USB FS pins."""
    import pcbnew

    # YUWENFA PTCFW-H22A-132, component-side land pattern (sheet 2).
    # Each wide power/ground land accepts two metal solder tails.
    # The customer supplied the separate numbering table for the twelve lands.
    connector_pins = {
        "A1_B12": "GND", "A4_B9": "VBUS", "A5": "CC1", "A6": "PORT_DP", "A7": "PORT_DN", "A8": None,
        "B8": None, "B7": "PORT_DN", "B6": "PORT_DP", "B5": "CC2", "A9_B4": "VBUS", "A12_B1": "GND",
        "SH1": "GND", "SH2": "GND", "SH3": "GND", "SH4": "GND",
    }
    require(result["J1"][0] == "PTCFW-H22A-132", "Expected YUWENFA PTCFW-H22A-132")
    require(result["J1"][3] == connector_pins, "J1 contact functions disagree with the USB pin contract")
    # The component-side manufacturer's drawing shows the mouth downward.
    # Our installed connector faces negative board Y, rotating it through 180°.
    customer_table = ("A1/B12", "A4/B9", "A5", "B8", "B7", "A6", "B6", "A7", "B5", "A8", "B4/A9", "A12/B1")
    # One joined land is named in A/B order in KiCad and B/A order on the table.
    order = tuple("A9_B4" if tail == "B4/A9" else tail.replace("/", "_") for tail in reversed(customer_table))
    with pinout_path.open(encoding="utf-8", newline="") as source:
        reference = list(csv.DictReader(source))
    signals = ("GND", "VBUS", "CC1", "SBU2", "D-", "D+", "D+", "D-", "CC2", "SBU1", "VBUS", "GND")
    require(len(reference) == len(customer_table) and all(
        row["reference_pad"] == str(i) and row["contacts"] == contacts and row["kicad_pad"] == pad and
        row["board_connection"] == (connector_pins[pad] or "NC") and
        row["usb_signal"] == signal
        for i, (row, contacts, pad, signal) in enumerate(zip(reference, customer_table, reversed(order), signals), 1)),
        "Customer USB land table disagrees with the quoted contact order or circuit")
    offsets = (-3.27, -2.42, -1.75, -1.25, -.75, -.25, .25, .75, 1.25, 1.75, 2.42, 3.27)
    board_axis = receptacle.GetPosition().x
    row = sorted((pad for pad in receptacle.Pads() if pad.GetNumber() in order), key=lambda p: p.GetPosition().x)
    require(tuple(p.GetNumber() for p in row) == order and len({p.GetPosition().y for p in row}) == 1 and
            all(p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and p.IsOnLayer(pcbnew.F_Cu) and
                p.GetSize().y == nanometers(.80) and
                p.GetSize().x == nanometers(.65 if "_" in p.GetNumber() else .30) and
                p.GetPosition().x - board_axis == nanometers(offset) for p, offset in zip(row, offsets)),
            "J1 front-copper tail order, pitch or land size differs from the specified layout")
    anchors = {p.GetNumber(): p for p in receptacle.Pads() if p.GetNumber() in ("SH1", "SH2", "SH3", "SH4")}
    # Finished slot sizes are the project's first-article dimensions. The
    # centres and the electrical land row come from the component drawing.
    for left, right, dims in (("SH1", "SH2", (.55, 1.90)), ("SH3", "SH4", (.50, 1.55))):
        require(anchors[left].GetPosition().x < board_axis < anchors[right].GetPosition().x and
                all(p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and p.IsOnLayer(pcbnew.F_Cu) and
                    p.IsOnLayer(pcbnew.B_Cu) and p.GetDrillShape() == pcbnew.PAD_DRILL_SHAPE_OBLONG and
                    (p.GetDrillSize().x, p.GetDrillSize().y) == tuple(nanometers(d) for d in dims)
                    for p in (anchors[left], anchors[right])),
                f"Incorrect plated mounting or handedness for J1 shell anchors {left} and {right}")
    require(anchors["SH1"].GetPosition().y > anchors["SH3"].GetPosition().y and
            anchors["SH2"].GetPosition().y > anchors["SH4"].GetPosition().y,
            "J1 front and rear shell anchors are reversed")
    for name, x in (("SH1", -5.65), ("SH2", 5.65), ("SH3", -5.35), ("SH4", 5.35)):
        require(anchors[name].GetPosition().x - board_axis == nanometers(x),
                f"J1 shell {name} differs from the manufacturer's lateral datum")
    guides = sorted((p for p in receptacle.Pads() if not p.GetNumber()), key=lambda p: p.GetPosition().x)
    require(len(guides) == 2 and all(
        p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and not p.GetNetCode()
        and p.GetDrillShape() == pcbnew.PAD_DRILL_SHAPE_CIRCLE
        and p.GetDrillSize().x == p.GetDrillSize().y == nanometers(.52)
        and p.IsOnLayer(pcbnew.F_Cu) and p.IsOnLayer(pcbnew.B_Cu)
        and p.GetPosition().x - board_axis == nanometers(offset)
        for p, offset in zip(guides, (-4.10, 4.10))), "J1 needs two isolated unnumbered plated guide holes")
    for ref, net in (("R1", "CC1"), ("R2", "CC2")):
        value = result[ref][0].lower().replace(" ", "").replace("ω", "")
        require(value in ("5.1k", "5k1") and set(result[ref][3].values()) == {net, "GND"},
                f"{ref} must present independent 5.1 kOhm Rd from {net} to ground")
    protector = {"6": "PORT_DP", "1": "USB_DP", "4": "PORT_DN", "3": "USB_DN", "5": "VBUS", "2": "GND"}
    require(result["U4"][0] == "USBLC6-2P6" and result["U4"][3] == protector,
            "USB differential pair does not use the expected two USBLC6 channels")
    require(result["U1"][3]["B12"] == "USB_DP" and result["U1"][3]["C12"] == "USB_DN",
            "Incorrect STM32F446 OTG-FS differential pair")
    return {"receptacle": result["J1"][0],
            "drawing": "https://datasheet.lcsc.com/datasheet/pdf/e758431fb8b41bb5ba6c58e1eca03f75.pdf",
            "lcsc": "C55338454", "contact_tails": 16, "electrical_lands": 12,
            "grounded_rear_plated_slots": ["SH1", "SH2"], "grounded_front_plated_slots": ["SH3", "SH4"],
            "project_finished_slot_mm": {"rear": [.55, 1.90], "front": [.50, 1.55]},
            "unnumbered_mechanical_plated_guides": {"count": 2, "vendor_diameter_mm": .50,
                                                "finished_diameter_mm": .52, "tolerance_mm": .02, "electrical_net": None},
            "customer_land_table_component_side_mouth_down": list(customer_table),
            "land_assignment_source": "Customer-supplied 12-land table, used for the first-article design.",
            "drawing_scope": "YUWENFA P-TCF-200, rev A0, sheets 1–2: dimensions, tongue pin functions and outermost land IDs.",
            "incoming_part_verification": "Pending physical continuity measurement of each bare PTCFW-H22A-132 tail before PCB production.",
            "front_copper_lands_left_to_right": list(order), "land_offsets_mm": list(offsets),
            "isolated_terminals": ["A8", "B8"],
            "pins": connector_pins, "rd_ohms": {"CC1": 5100, "CC2": 5100},
            "esd": {"part": result["U4"][0], "pins": protector},
            "stm32_usb_fs_balls": {"D+": "B12", "D-": "C12"}}


def compare_netlist(xml, board_path):
    import pcbnew

    board = pcbnew.LoadBoard(str(board_path))
    footprints = {}
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        require(ref not in footprints, f"Duplicate board reference {ref}")
        footprints[ref] = fp

    sheets = {sheet.get("name"): (sheet.get("tstamps"), sheet.findtext("title_block/source"))
              for sheet in xml.findall("design/sheet")}
    require(len(sheets) == len(SHEETS) and {v[1] for v in sheets.values()} == set(SHEETS),
            f"Unexpected native hierarchy: {sheets}")
    libpins = {(part.get("lib"), part.get("part")): {p.attrib["num"] for p in part.findall("pins/pin")}
               for part in xml.findall("libparts/libpart")}
    netlist = {}
    no_connect_names = {}
    for net in xml.findall("nets/net"):
        name = net.attrib["name"]
        nodes = net.findall("node")
        for node in nodes:
            pin = (node.attrib["ref"], node.attrib["pin"])
            nc = "no_connect" in node.attrib["pintype"].split("+")
            require(not nc or (len(nodes) == 1 and name.startswith("unconnected-(")),
                    f"{pin} marked no-connect on {name}")
            require(not name.startswith("unconnected-(") or nc, f"{pin} has no explicit no-connect designation")
            require(pin not in netlist, f"Duplicate XML node {pin}")
            netlist[pin] = None if nc else name
            if nc:
                no_connect_names[pin] = name

    result = {}
    physical = {}
    pad_usage = Counter(pad.GetNetname() for fp in footprints.values() for pad in fp.Pads() if pad.GetNetCode())
    copper_nets = {t.GetNetname() for t in board.GetTracks()} | {
        z.GetNetname() for z in board.Zones() if not z.GetIsRuleArea()}
    for comp in xml.findall("components/comp"):
        ref = comp.attrib["ref"]
        footprint = comp.findtext("footprint", "")
        if ref.startswith("#FLG") and not footprint:
            continue
        require(ref not in result and ref in footprints, f"Duplicate or unexpected schematic reference {ref}")
        fp = footprints[ref]
        value = comp.findtext("value")
        require(value == fp.GetValue(), f"{ref} value {value!r} differs from board {fp.GetValue()!r}")
        if ref == "J1":
            for key, ordered in (("MPN", "PTCFW-H22A-132"), ("LCSC", "C55338454")):
                require(fp.HasField(key) and fp.GetFieldText(key) == ordered and
                        comp.findtext(f"fields/field[@name='{key}']") == ordered,
                        f"J1 schematic and board must specify {key} {ordered}")
            for key, tag, expected in (("Datasheet", "datasheet", "https://www.lcsc.com/product-detail/C55338454.html"),
                                       ("Description", "description", "")):
                require(comp.findtext(tag, "") == fp.GetFieldText(key) == expected,
                        f"J1 {key} differs between schematic, board or ordered product")
        require(footprint == fp.GetFPID().GetUniStringLibId(), f"{ref} footprint differs from {footprint}")
        lib = comp.find("libsource")
        symbol_pins = libpins[(lib.attrib["lib"], lib.attrib["part"])]
        sheet = comp.find("sheetpath")
        path = sheet.attrib["tstamps"]
        sheet_name = sheet.attrib["names"]
        require(sheet_name in sheets and sheets[sheet_name] == (path, fp.GetSheetfile()) and
                sheet_name == fp.GetSheetname(), f"{ref} sheet name, filename or UUID differs")
        symbol_id = str(UUID(comp.findtext("tstamps", "").strip()))
        instance = path + symbol_id
        require(instance == fp.GetPath().AsString(), f"{ref} hierarchy UUID {instance} differs from board")
        pad_numbers = set()
        for pad in fp.Pads():
            number = pad.GetNumber()
            if not number:
                continue  # Unnumbered mechanical holes have no schematic pin; J1 guides are checked separately.
            pad_numbers.add(number)
            key = (ref, number)
            require(key in netlist, f"No schematic node for {ref}.{number}")
            actual = pad.GetNetname() if pad.GetNetCode() else None
            if key in no_connect_names:
                require(actual == no_connect_names[key] and pad_usage[actual] == 1 and actual not in copper_nets,
                        f"{ref}.{number} requires its isolated native no-connect net, found {actual!r}")
                actual = None
            require(netlist[key] == actual, f"{ref}.{number} schematic {netlist[key]!r}, PCB {actual!r}")
            physical[key] = actual
        require(pad_numbers == symbol_pins,
                f"{ref} numbered board lands and library pins differ: {sorted(pad_numbers ^ symbol_pins)}")
        result[ref] = [value, footprint, instance, {n: physical[ref, n] for n in sorted(pad_numbers)}]
    require(set(result) == set(footprints), f"Board-only references: {sorted(set(footprints) - set(result))}")
    require(physical.keys() == netlist.keys(), f"Unexpected schematic pins: {sorted(netlist.keys() - physical.keys())}")
    return {"components": len(result), "numbered_pins": len(physical), "no_connect_pins": sum(n is None for n in physical.values()),
            "connected_nets": len(set(physical.values()) - {None}), "test_points": sorted(r for r in result if r.startswith("TP")),
            "switch_centers_mm": {r: [pcbnew.ToMM(c) for c in footprints[r].GetPosition()]
                                  for r in sorted(result) if r.startswith("SW")},
            "mechanical_only": sorted(r for r, part in result.items() if not part[3]),
            "usb_type_c": usb_interface(result, footprints["J1"], board_path.parent / CUSTOMER_PINOUT),
            "component_and_pin_sha256": hexdigest(json.dumps(result, sort_keys=True, ensure_ascii=False).encode())}


def pages(pdf):
    import pymupdf

    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        require(len(document) == len(SHEETS), f"Expected four PDF pages, found {len(document)}")
        return [hexdigest(page.get_pixmap(alpha=False, annots=False).samples) for page in document]


def evidence(project, cli):
    erc_file = project / "erc.json"
    run = subprocess.run([cli, "sch", "erc", "--severity-all", "--exit-code-violations", "--format", "json",
                          "-o", str(erc_file), str(project / SHEETS[0])], capture_output=True, text=True)
    if not erc_file.is_file():
        raise RuntimeError(f"ERC failed ({run.returncode}): {run.stderr or run.stdout}")
    erc = json.loads(erc_file.read_bytes())
    violations = [v for s in erc["sheets"] for v in s["violations"]]
    require(not violations and run.returncode == 0, f"ERC returned {run.returncode}: {violations[:6]}")
    require(len(erc["sheets"]) == len(SHEETS) and {"warning", "error", "exclusion"} <= set(erc["included_severities"]),
            "ERC must cover all four sheets and all severities")
    parity = compare_netlist(read_netlist(cli, project), project / BOARD)
    native(cli, "sch", "export", "pdf", "-o", project / PDF, project / SHEETS[0])
    pdf = (project / PDF).read_bytes()
    return {"status": "pass", "kicad_version": native(cli, "version"), "erc_violations": 0,
            "erc_included_severities": sorted(erc["included_severities"]),
            "erc_ignored_rule_keys": sorted(r["key"] for r in erc.get("ignored_checks", [])), "parity": parity,
            "pdf_pages": len(SHEETS), "page_image_sha256_at_72dpi": pages(pdf), "pdf_sha256": hexdigest(pdf),
            "inputs_sha256": {name: hexdigest((project / name).read_bytes()) for name in SOURCES}}, pdf


def verified(files, cli):
    with TemporaryDirectory() as temp:
        project = Path(temp)
        for name in SOURCES:
            path = project / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(files[name])
        return evidence(project, cli)


def recheck_archive(path, cli):
    with ZipFile(path) as archive:
        names = Counter(archive.namelist())
        files = {}
        for name in (*SOURCES, PDF, REPORT):
            member = "PCB/" + name
            require(names[member] == 1, f"Missing or duplicate archive member {member}")
            files[name] = archive.read(member)
    recorded = json.loads(files[REPORT])
    require(hexdigest(files[PDF]) == recorded["pdf_sha256"], "Archived schematic PDF digest differs")
    rerun, _ = verified(files, cli)
    require(pages(files[PDF]) == rerun["page_image_sha256_at_72dpi"], "Archived PDF differs from native sheet rendering")
    # PDF creation metadata and object IDs may differ between otherwise identical native exports.
    for field in rerun.keys() - {"pdf_sha256", "kicad_version"}:
        require(rerun[field] == recorded[field], f"Archived schematic evidence differs: {field}")
    return rerun


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-dir", type=Path, default=HERE)
    parser.add_argument("--archive", type=Path, help="recheck project data and published PDF inside a first-article ZIP")
    parser.add_argument("--kicad-cli", default="kicad-cli")
    args = parser.parse_args()
    if args.archive:
        report = recheck_archive(args.archive, args.kicad_cli)
    else:
        directory = args.project_dir.resolve()
        files = {name: (directory / name).read_bytes() for name in SOURCES}
        report, pdf = verified(files, args.kicad_cli)
        require(all((directory / name).read_bytes() == data for name, data in files.items()),
                "Schematic inputs changed during verification. Repeat on the new revision.")
        with TemporaryDirectory(dir=directory) as temp:
            stage = Path(temp)
            (stage / PDF).write_bytes(pdf)
            (stage / REPORT).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            os.replace(stage / PDF, directory / PDF)
            os.replace(stage / REPORT, directory / REPORT)
    print(json.dumps(report["parity"], ensure_ascii=False))


if __name__ == "__main__":
    main()
