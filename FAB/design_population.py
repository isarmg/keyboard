"""Read published switch assignments and native schematic no-connect flags."""
import csv
import io
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

if __package__:
    from .inspect_cam import need
else:
    from inspect_cam import need

NC_FILE = "Atelier65-no-connects.csv"


def switch_population(board, pin_map):
    with pin_map.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    refs = [row["switch"] for row in rows]
    need(refs and len(refs) == len(set(refs)) and all(re.fullmatch(r"SW[1-9]\d*", ref) for ref in refs),
         "Invalid or duplicate switch in the key-pin map")
    placements = {fp.GetReference(): fp for fp in board.GetFootprints()
                  if re.fullmatch(r"SW\d+", fp.GetReference()) and not fp.IsDNP() and not fp.IsExcludedFromBOM()}
    need(set(placements) == set(refs), f"Switch population differs from declared key map: {set(placements) ^ set(refs)}")
    for row in rows:
        ref = row["switch"]
        nets = {p.GetNumber(): p.GetNetname() for p in placements[ref].Pads() if p.GetNumber()}
        need(nets == {row["signal_pad"]: row["net"], row["ground_pad"]: "GND"}, f"Key assignment differs at {ref}")
    return refs


def schematic_nc(cli, schematic):
    with TemporaryDirectory() as work:
        xml = Path(work) / "netlist.xml"
        subprocess.run([cli, "sch", "export", "netlist", "--format", "kicadxml", "-o", str(xml), str(schematic)],
                       check=True, stdout=subprocess.DEVNULL)
        nets = ET.parse(xml).findall("nets/net")
    contacts = {}
    names = set()
    for net in nets:
        nodes = net.findall("node")
        for node in nodes:
            name = net.attrib["name"]
            marked = "no_connect" in node.attrib["pintype"].split("+")
            need(marked or not name.startswith("unconnected-("), f"Generated NC name without a schematic flag: {name}")
            if marked:
                key = node.attrib["ref"], node.attrib["pin"]
                need(len(nodes) == 1 and key not in contacts and name not in names,
                     f"Schematic no-connect is not a unique terminal: {key} / {name}")
                contacts[key] = name
                names.add(name)
    return contacts


def nc_order(data):
    contacts = {}
    names = set()
    for row in csv.DictReader(io.StringIO(data.decode("utf-8-sig"))):
        key, name = (row["Reference"], row["Pin"]), row["Native net"]
        need(all(key) and name and key not in contacts and name not in names,
             f"Invalid or duplicate declared NC: {key} / {name}")
        contacts[key] = name
        names.add(name)
    return contacts
