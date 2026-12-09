"""Verify the USB13 native hierarchy, all physical pads and the first-article circuit.

Usage: /usr/bin/python3 verify_usb13_schematic.py [--project-dir PCB] [--pdf FILE]
Requires KiCad 10 with its pcbnew Python module. Does not rewrite a board or schematic.
"""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from uuid import UUID
import xml.etree.ElementTree as ET

import pcbnew

PROJECT = "Atelier65-USB13"
SHEETS = {"/": PROJECT + ".kicad_sch", "/Controller/": "controller.kicad_sch",
          "/Keys and backlights/": "keys.kicad_sch"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_netlist(root, board):
    sheets = {s.get("name"): (s.get("tstamps"), s.findtext("title_block/source")) for s in root.findall("design/sheet")}
    require({p: v[1] for p, v in sheets.items()} == SHEETS, "Unexpected native hierarchy")
    numbered = [((f.GetReference(), p.GetNumber()), p.GetNetname()) for f in board.GetFootprints()
                for p in f.Pads() if p.GetNumber()]
    pads = dict(numbered)
    require(len(pads) == len(numbered), "USB13 expects each numbered PCB land exactly once")
    footprints = {f.GetReference(): f for f in board.GetFootprints()}
    require(len(footprints) == len(list(board.GetFootprints())), "Duplicate footprint reference")
    components = {c.get("ref"): c for c in root.findall("components/comp")}
    require(len(components) == len(root.findall("components/comp")), "Duplicate schematic reference")
    require(footprints.keys() == components.keys(), f"Missing or extra references: {footprints.keys() ^ components.keys()}")
    for ref, c in components.items():
        fp = footprints[ref]
        require(c.findtext("value") == fp.GetValue(), f"{ref}: value")
        require(c.findtext("footprint") == fp.GetFPID().GetUniStringLibId(), f"{ref}: footprint identifier")
        sheet = c.find("sheetpath")
        sheet_name, sheet_ids = sheet.get("names"), sheet.get("tstamps")
        require(sheets[sheet_name] == (sheet_ids, fp.GetSheetfile()) and fp.GetSheetname() == sheet_name,
                f"{ref}: sheet or sheet filename")
        require(fp.GetPath().AsString() == sheet_ids + str(UUID(c.findtext("tstamps").strip())), f"{ref}: hierarchy UUID")
    nodes, nc = {}, set()
    copper = {t.GetNetname() for t in board.GetTracks()} | {z.GetNetname() for z in board.Zones() if not z.GetIsRuleArea()}
    usage = Counter(pads.values())
    for net in root.findall("nets/net"):
        name = net.get("name")
        ends = net.findall("node")
        for e in ends:
            key = (e.get("ref"), e.get("pin"))
            require(key not in nodes, f"Duplicate node: {key}")
            nodes[key] = name
            is_nc = "no_connect" in e.get("pintype").split("+")
            require(is_nc == name.startswith("unconnected-("), f"{key}: open pin has no explicit NC mark")
            if is_nc:
                require(len(ends) == usage[name] == 1 and name not in copper, f"{key}: NC connected to copper or another pin")
                nc.add(key)
    require(nodes.keys() == pads.keys(), f"Missing/extra pads: {nodes.keys() ^ pads.keys()}")
    for key, name in nodes.items():
        require(name == pads[key], f"{key}: schematic {name}, PCB {pads[key]}")
    return components, nodes, nc


def check_interfaces(components, nodes, project):
    def connected(signal, *pins):
        for ref, pad in pins:
            require(nodes.get((ref, pad)) == signal, f"{ref}.{pad} must connect to {signal}")

    def value(ref, expected):
        require(components[ref].findtext("value") == expected, f"{ref} must be {expected}")

    with (project / "key-pin-map.csv").open(encoding="utf-8", newline="") as stream:
        keys = list(csv.DictReader(stream))
    refs = {row["switch"] for row in keys}
    require(len(keys) == len(refs) == 13 and refs == {r for r in components if r.startswith("SW")}, "Expected 13 switches")
    require(len({row["ball"] for row in keys}) == 13, "Duplicate MCU key ball")
    require({r for r in components if r.startswith("LED")} ==
            {"LED1"} | {f"LED{100 + int(r[2:])}" for r in refs}, "13 key LEDs and one Caps indicator required")
    for row in keys:
        ref, net = row["switch"], row["net"]
        n = int(ref[2:])
        led, resistor = f"LED{n + 100}", f"R{n + 100}"
        connected(net, (ref, row["signal_pad"]), ("U1", row["ball"]))
        connected("GND", (ref, row["ground_pad"]), (led, "1"))
        connected(f"KEY_LED_A_{n:02d}", (led, "2"), (resistor, "1"))
        connected("LED_5V_SW", (resistor, "2"))
        value(ref, "CPG1353S01D01-07")
        value(led, "LTW-C191DS5")
        value(resistor, "2.7k")
    for ref, ball, signal in (("TP3", "A12", "SWDIO"), ("TP4", "A11", "SWCLK"),
                              ("TP5", "F1", "NRST"), ("TP6", "D5", "BOOT0")):
        connected(signal, (ref, "1"), ("U1", ball))
    connected("VBUS", ("TP7", "1"))
    connected("3V3", ("TP8", "1"))
    connected("GND", ("TP9", "1"), ("R4", "2"), ("R7", "2"), ("LED1", "1"))
    connected("BOOT0", ("R4", "1"))
    connected("BOOT1", ("U1", "J5"), ("R7", "1"))
    connected("CAPS_LED", ("U1", "H3"), ("R9", "1"))
    connected("LED_A", ("R9", "2"), ("LED1", "2"))
    connected("BL_EN", ("U1", "B11"), ("U5", "3"), ("R169", "2"))
    value("R4", "10k")
    value("R7", "10k")
    value("R9", "1 kΩ")
    value("LED1", "LTST-C190KFKT")
    value("J1", "PTCFW-H22A-132")
    require(components["J1"].findtext("fields/field[@name='LCSC']") == "C55338454", "J1 order code differs")
    with (project / "YWF-PTCFW-H22A-132-pinout.csv").open(encoding="utf-8", newline="") as stream:
        lands = list(csv.DictReader(stream))
    require(len(lands) == len({r["kicad_pad"] for r in lands}) == 12, "Incomplete USB land table")
    for row in lands:
        pad, net = row["kicad_pad"], row["board_connection"]
        if net == "NC":
            net = f"unconnected-(J1-{row['usb_signal']}-Pad{pad})"
        connected(net, ("J1", pad))
    for pad in ("SH1", "SH2", "SH3", "SH4"):
        connected("GND", ("J1", pad))
    for r, cc in (("R1", "CC1"), ("R2", "CC2")):
        connected(cc, (r, "1"))
        connected("GND", (r, "2"))
        value(r, "5.1 kΩ")
    connected("PORT_DP", ("J1", "A6"), ("J1", "B6"), ("U4", "6"))
    connected("PORT_DN", ("J1", "A7"), ("J1", "B7"), ("U4", "4"))
    connected("USB_DP", ("U4", "1"), ("U1", "B12"))
    connected("USB_DN", ("U4", "3"), ("U1", "C12"))


def verify(project, pdf):
    schematic = project / SHEETS["/"]
    board = pcbnew.LoadBoard(str(project / (PROJECT + ".kicad_pcb")))
    with TemporaryDirectory() as scratch:
        erc, xml = Path(scratch) / "erc.json", Path(scratch) / "netlist.xml"
        subprocess.run(["kicad-cli", "sch", "erc", "--severity-all", "--exit-code-violations",
                        "--format", "json", "-o", str(erc), str(schematic)], check=True)
        report = json.loads(erc.read_bytes())
        require({"warning", "exclusion", "error"} <= set(report["included_severities"]), "Incomplete ERC severities")
        require({s["path"] for s in report["sheets"]} == SHEETS.keys() and
                all(not s["violations"] for s in report["sheets"]), "Not all three sheets passed ERC")
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml",
                        "-o", str(xml), str(schematic)], check=True)
        components, nodes, nc = check_netlist(ET.parse(xml).getroot(), board)
        check_interfaces(components, nodes, project)
    if pdf:
        subprocess.run(["kicad-cli", "sch", "export", "pdf", "-o", str(pdf), str(schematic)], check=True)
    return {"sheets": len(SHEETS), "erc_violations": 0, "footprints": len(components),
            "numbered_pads": len(nodes), "explicit_nc": len(nc), "connected_nets": len({v for k, v in nodes.items() if k not in nc})}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--pdf", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.project_dir.resolve(), args.pdf)))
