"""Bundle the checked first-article files, preserving repository-relative paths."""
import argparse
from collections import Counter
from collections.abc import Mapping
import csv
from dataclasses import dataclass, field
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from types import MappingProxyType
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from PCB import verify_schematic as schematic
import hardware_design as design
from progress.tools.routing_metrics import BASELINE_70_STRADDLE

BOARD = "PCB/Atelier65-F446-1k.kicad_pcb"
ASSEMBLY = "MECHANICAL/review/Atelier65-Assembly.step"
REVIEW = "MECHANICAL/review/"
FILM_NAMES = {side: f"Atelier65-insulation-{face}" for side, face in (("Top", "front"), ("Bottom", "back"))}
FILM_FILES = tuple(REVIEW + stem + ext for stem in FILM_NAMES.values() for ext in (".dxf", ".step"))
FILM_REPORT = REVIEW + "insulation-check.json"
UPPER = "MECHANICAL/STP/ATELIER65_UPPER.stp"
BASE = "MECHANICAL/STP/ATELIER65_BASE.stp"
CONNECTOR_MODEL = "PCB/3D/YWF-PTCFW-H22A-132.step"
CONNECTOR_NOTE = "PCB/3D/YWF-PTCFW-H22A-132-model.md"
CONTACT_TABLE = "PCB/YWF-PTCFW-H22A-132-pinout.csv"
PIN_DRAWINGS = tuple(REVIEW + "Atelier65-USB-pinout." + ext for ext in ("pdf", "png"))
PIN_MAP = "PCB/key-pin-map.csv"
PINS = "PCB/stm32f446-ufbga144.csv"
PROJECT, RULES = (str(Path(BOARD).with_suffix(suffix)) for suffix in (".kicad_pro", ".kicad_dru"))
DRC_INPUTS = (BOARD, PROJECT, RULES, *("PCB/" + name for name in (
    *schematic.SHEETS, "Atelier.kicad_sym", "sym-lib-table", "fp-lib-table")))
LAYOUT = "LAYOUT/Atelier65-Grid190-70-Front.svg"
PURCHASING = "FAB/sources/purchasing.csv"
FIRMWARE = "FIRMWARE/Atelier65-F446-1k-Backlight.bin"
FAB_ZIP = "FAB/Atelier65-PCB-fabrication.zip"
PCBA_ZIP = "FAB/Atelier65-PCB-assembly.zip"
VIAL = "FIRMWARE/atelier65_f446_1k_backlight/keymaps/default/vial.json"
WINDOWS = "Windows/Atelier65-Configurator.exe"
WEB_LAYOUT = "Windows/web/layout.json"
WEB_FILES = tuple("Windows/web/" + name for name in (
    "app.js", "index.html", "keycodes.mjs", "layers.mjs", "layout.json", "protocol.mjs", "style.css"))
LAUNCHER_SOURCES = tuple("Windows/" + name for name in (
    "browser_windows.go", "go.mod", "main_windows.go", "server.go", "server_test.go", "verify_launcher.py"))
ROUTING = "progress/production-routing.json"
CONTENTS = (
    BOARD, PROJECT, RULES, PINS,
    *("PCB/" + path for path in schematic.SOURCES if "PCB/" + path not in (BOARD, PROJECT)),
    "PCB/" + schematic.PDF, "PCB/" + schematic.REPORT, "PCB/verify_schematic.py",
    "FAB/first-article.md", "FAB/README.md", FAB_ZIP,
    PCBA_ZIP, "FAB/verification.json", "FAB/release-check.json",
    PURCHASING, "FIRMWARE/README.md", "FIRMWARE/verification.json",
    FIRMWARE, VIAL, WINDOWS, "Windows/README.md", "Windows/BUILD.md", "Windows/configurator.png",
    "Windows/verification.json", "Windows/ui-check.json", *WEB_FILES, *LAUNCHER_SOURCES,
    PIN_MAP, "PCB/verification.json",
    "PCB/drc.json", "PCB/drc.json.provenance.json", LAYOUT,
    "MECHANICAL/CASE.md", "MECHANICAL/SCREWS.md", "MECHANICAL/USB/README.md", "MECHANICAL/USB/LOW_PIN_COUNT.md",
    "MECHANICAL/KEYCAPS.md", "MECHANICAL/THICKNESS.md",
    UPPER, BASE, CONNECTOR_MODEL, CONNECTOR_NOTE, FILM_REPORT, *FILM_FILES, *PIN_DRAWINGS, REVIEW + "usb-solder-check.json",
    REVIEW + "Atelier65-USB-soldering.pdf", REVIEW + "Atelier65-USB-soldering.png",
    "MECHANICAL/review/Atelier65-case-machining.pdf", ASSEMBLY,
    "MECHANICAL/review/Atelier65-Bare-PCB.step", "MECHANICAL/review/Atelier65-Populated-PCB.step",
    REVIEW + "Atelier65-USB-edge.png", "MECHANICAL/review/Atelier65-USB-port-section.png", "MECHANICAL/review/Atelier65-side-cutaway.png",
    "MECHANICAL/review/Atelier65-bottom-row.png",
    "MECHANICAL/review/Atelier65-controller-pocket.png", "MECHANICAL/review/Atelier65-case-corners.png",
    "MECHANICAL/review/Atelier65-usb-and-clip-detail.png", "MECHANICAL/review/Atelier65-machining-details.png",
    "MECHANICAL/review/Atelier65-keycap-1u.step",
    "MECHANICAL/review/Atelier65-keycap-geometry.png",
    "MECHANICAL/review/keycap-motion.json",
    "MECHANICAL/review/housing-machining.json", "MECHANICAL/review/housing-inspection.json",
    "MECHANICAL/review/assembly-check.json", "MECHANICAL/review/board-deflection.json",
    "MECHANICAL/review/USB-port-check.json", "MECHANICAL/review/assembly-export.json",
    "progress/current-clearance.json", "progress/current-usb-reference.json", ROUTING,
    "progress/board-top.png", "progress/board-bottom.png",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


@dataclass(frozen=True)
class Snapshot:
    """The path-to-bytes map and all content hashes refer to one read of each file."""
    files: Mapping[str, bytes]
    sha: Mapping[str, str] = field(init=False)

    def __post_init__(self):
        files = MappingProxyType({name: bytes(data) for name, data in self.files.items()})
        object.__setattr__(self, "files", files)
        object.__setattr__(self, "sha", MappingProxyType({name: sha256(data).hexdigest() for name, data in files.items()}))

    @classmethod
    def capture(cls, root, names):
        require(len(names) == len(set(names)), "Duplicate path in first-article inputs")
        for name in names:
            path = Path(name)
            require(not path.is_absolute() and ".." not in path.parts and path.as_posix() == name,
                    f"Invalid repository-relative input: {name}")
        return cls({name: (root / name).read_bytes() for name in names})

    def report(self, path):
        return json.loads(self.files[path])

    def match(self, path, expected):
        require(self.sha[path] == expected, f"Input digest differs: {path}")

    def named_hashes(self, reported, paths):
        # Generated reports use local filenames. Scope each name to an explicit
        # source, rather than searching the repository for a matching basename.
        expected = {Path(path).name: self.sha[path] for path in paths}
        require(len(expected) == len(paths), f"Ambiguous manifest keys for {paths}")
        require(reported == expected, f"Missing, stale or unexpected input for {', '.join(paths)}")


def checked_courtyards(raw, reviewed):
    expected = Counter()
    for finding in raw["violations"]:
        require(finding["type"] == "courtyards_overlap" and finding["severity"] == "warning",
                f"Unreviewed KiCad finding: {finding['type']} ({finding['severity']})")
        descriptions = [item["description"] for item in finding["items"]]
        require(len(descriptions) == 2 and all(d.startswith("Footprint ") for d in descriptions),
                f"Unrecognised courtyard pair: {descriptions}")
        expected[tuple(sorted(d.removeprefix("Footprint ") for d in descriptions))] += 1
    actual = Counter(tuple(sorted(pair["components"])) for pair in reviewed["details"])
    require(actual == expected and reviewed["pairs"] == sum(expected.values())
            and all(pair["minimum_mm"] > 0 for pair in reviewed["details"]),
            "Native courtyard pairs and positive assembly clearances do not match")


def check_board(snapshot):
    pcb = snapshot.report("PCB/verification.json")
    provenance = snapshot.report("PCB/drc.json.provenance.json")
    snapshot.named_hashes(provenance["input_sha256"], DRC_INPUTS)
    require(provenance.get("schematic_parity_enabled") is True, "Native board DRC omitted schematic parity")
    snapshot.match("PCB/drc.json", provenance["report_sha256"])
    require(pcb["drc_source"] == provenance, "PCB report disagrees with the DRC provenance")
    raw = snapshot.report("PCB/drc.json")
    counts = dict(Counter(item["severity"] for item in raw["violations"]))
    require(Path(raw["source"]).name == Path(BOARD).name and {"error", "warning", "exclusion"} <= set(raw["included_severities"])
            and counts == pcb["drc_severities"] and not counts.get("error")
            and not raw["unconnected_items"] and not raw["schematic_parity"] and pcb["drc_unconnected"] == 0,
            "Open or inconsistent native DRC")
    reviewed = snapshot.report(REVIEW + "assembly-check.json")["projected_courtyard_review"]
    snapshot.match("PCB/drc.json", reviewed["native_drc_sha256"])
    checked_courtyards(raw, reviewed)
    snapshot.match(PINS, pcb["controller"]["pinout_sha256"])
    require(pcb["controller"]["ball_count"] == 144, "Incomplete controller pin check")
    clearance = snapshot.report("progress/current-clearance.json")
    usb = snapshot.report("progress/current-usb-reference.json")
    snapshot.match(PURCHASING, clearance["purchasing_sha256"])
    require(clearance["failures"] == [], "Board clearance report contains failures")
    route = snapshot.report(ROUTING)
    snapshot.match(BOARD, route["final_board_sha256"])
    snapshot.match(BOARD, route["pcb_sha256"])
    require(usb["baseline_sha256"] == route["baseline_pcb_sha256"] == BASELINE_70_STRADDLE,
            "USB routing comparison uses a different reference board")
    protected = route["protected_conductors_equal"]
    require(usb["protected_pair_geometry_unchanged"] is False
            and all(protected[n] is True for n in ("USB_DP", "USB_DN", "HSE_IN", "HSE_OUT"))
            and all(protected[n] is False for n in ("PORT_DP", "PORT_DN")),
            "Reworked USB launch or protected controller and crystal routing differs")
    change = route["receptacle_change"]
    placements = route["placements"]
    j1_site = [round(mm, 6) for mm in design.pcb_to_case(design.USB.x, design.USB.footprint_case_y)]
    expected_move = {"J1": {"at": [[135.5, 1.5], j1_site], "angle": [0, 0], "side": ["F.Cu", "F.Cu"]}}
    require(change["current_mpn"] == design.USB.mpn and change["unchanged_other_references"] == 268
            and placements["changed"] == expected_move
            and not any(placements[k] for k in ("added", "removed", "renumbered")),
            "Unexpected placement or component change outside the J1 replacement")
    if "drc_sha256" in route:
        snapshot.match("PCB/drc.json", route["drc_sha256"])


def check_schematic(snapshot):
    report = snapshot.report("PCB/" + schematic.REPORT)
    require(report["inputs_sha256"] == {p: snapshot.sha["PCB/" + p] for p in schematic.SOURCES},
            "Schematic verification inputs differ from the archived project")
    snapshot.match("PCB/" + schematic.PDF, report["pdf_sha256"])
    parity = report["parity"]
    require(report["status"] == "pass" and report["erc_violations"] == 0
            and {"warning", "error", "exclusion"} <= set(report["erc_included_severities"])
            and report["pdf_pages"] == len(schematic.SHEETS) == len(report["page_image_sha256_at_72dpi"]),
            "Incomplete four-page schematic or nonzero ERC findings")
    require(parity["components"] == 269 and parity["numbered_pins"] == 680
            and parity["no_connect_pins"] == 39 and parity["connected_nets"] == 163
            and set(parity["test_points"]) == {f"TP{i}" for i in range(1, 10)}
            and set(parity["mechanical_only"]) == {f"H{i}" for i in range(1, 10)},
            "Schematic parity coverage differs from the direct-solder first article")


def check_key_layout(snapshot):
    """Compare the actual switch centres and physical order to each of the two key editors."""
    pins = sorted(csv.DictReader(StringIO(snapshot.files[PIN_MAP].decode("utf-8-sig"))),
                  key=lambda r: (float(r["native_y_mm"]), float(r["native_x_mm"])))
    coordinates = {r["switch"]: [float(r["native_x_mm"]), float(r["native_y_mm"])] for r in pins}
    require(len(pins) == len(coordinates) == 70 and
            coordinates == snapshot.report("PCB/" + schematic.REPORT)["parity"]["switch_centers_mm"],
            "Pin-map coordinates differ from native switch footprint positions")
    layout = [{"ref": r["switch"], "legend": r["base"], "row": int(r["matrix_row"]), "col": int(r["matrix_col"])}
              for r in pins]
    require(snapshot.report(WEB_LAYOUT) == layout, "Windows layout differs from physical pin-map order")
    matrix = [f"{r['row']},{r['col']}" for r in layout]
    vial = snapshot.report(VIAL)
    require(vial["matrix"] == {"rows": 5, "cols": 15} and len(set(matrix)) == 70
            and vial["layouts"]["keymap"] == [matrix[i:i+14] for i in range(0, 70, 14)],
            "Vial key rows differ from the five physical rows of fourteen 1u caps")
    art = ET.fromstring(snapshot.files[LAYOUT])
    outlines = {}
    for path in art.findall(".//{*}g[@id='keycap-outlines']/{*}path"):
        # The four straight sides in the G4 artwork give its exact axis extrema.
        ends = [[float(v) for v in args.replace(",", " ").split()][-2:]
                for op, args in re.findall(r"([a-zA-Z])([^a-zA-Z]*)", path.attrib["d"]) if op in ("M", "L")]
        bounds = [(min(axis), max(axis)) for axis in zip(*ends)]
        require(len(bounds) == 2 and all(abs(hi-lo-17.0) < .001 for lo, hi in bounds),
                "Keycap artwork is not the released 17 mm 1u outline")
        shift = [0., 0.]
        if "transform" in path.attrib:
            move = re.fullmatch(r"translate\(([^()]*)\)", path.attrib["transform"])
            require(move is not None, "Unsupported artwork transform")
            shift = [float(v) for v in move[1].replace(",", " ").split()]
            require(len(shift) == 2, "Expected a two-axis keycap translation")
        # The artwork origin lies at native board coordinates (1.50, 1.50) mm.
        xy = tuple(round((lo + hi)/2 + d + 1.50, 4) for (lo, hi), d in zip(bounds, shift))
        require(xy not in outlines, f"Overlapping keycap artwork at {xy}")
        outlines[xy] = path.attrib["data-label"]
    require(outlines == {tuple(coordinates[r["switch"]]): r["base"] for r in pins},
            "Keycap artwork centres or legends differ from native switch positions")


def check_configurator(snapshot):
    windows = snapshot.report("Windows/verification.json")
    snapshot.match(WINDOWS, windows["exe_sha256"])
    expected = {path.removeprefix("Windows/"): snapshot.sha[path] for path in (*WEB_FILES, *LAUNCHER_SOURCES)}
    require(windows["source_sha256"] == expected
            and windows["target"] == "windows/amd64" and windows["two_output_paths_byte_identical"] is True,
            "Windows executable and embedded web assets lack matching build evidence")
    ui = snapshot.report("Windows/ui-check.json")
    snapshot.match(FIRMWARE, ui["firmware_sha256"])
    require(ui["status"] == "pass" and ui["elf_sha256"] == snapshot.report("FIRMWARE/verification.json")["elf_sha256"]
            and ui["web_sha256"] == {Path(path).name: snapshot.sha[path] for path in WEB_FILES}
            and ui["circuit_power_cycle_simulated"] is True
            and ui["restored_factory_layout"] is True and ui["physical_positions"] == 70
            and ui["fn_top_row_hid_usages"] == list(range(58, 70))
            and all(ui["prefix_layers_after_cold_boot"].get(k) == v for k, v in
                    {"Fn+2": "F8", "Space+J": "Left", "Space tap": "Space"}.items()),
            "UI and compiled firmware lack matching Fn row, prefix, cold-boot or factory reset evidence")
    check_key_layout(snapshot)


def check_cam(snapshot):
    if __package__:
        from .cam_connectivity import connectivity
    else:
        from cam_connectivity import connectivity
    release = snapshot.report("FAB/release-check.json")
    require(release["file_comparison_passed"] is True and release["errors"] == {} and release["open_items"] == [],
            "Unresolved manufacturing package findings")
    snapshot.named_hashes(release["inputs_sha256"], (BOARD, FAB_ZIP, PCBA_ZIP, FIRMWARE, PURCHASING))
    manifest = snapshot.report("FAB/verification.json")
    snapshot.named_hashes(manifest["archives"], (FAB_ZIP, PCBA_ZIP))
    snapshot.match(FIRMWARE, manifest["firmware_sha256"])
    drawings = {"Atelier65-USB-soldering.pdf": "usb_soldering_drawing_sha256",
                "Atelier65-USB-pinout.pdf": "usb_pinout_drawing_sha256"}
    for name, key in drawings.items():
        snapshot.match(REVIEW + name, release["checks"]["order_instructions"][key])
    with ZipFile(BytesIO(snapshot.files[PCBA_ZIP])) as assembly:
        names = list(drawings)
        for side, stem in FILM_NAMES.items():
            name = stem + ".dxf"
            row = release["checks"]["insulation_patterns"]["sides"][side]
            require(row["dxf"] == name, f"Unexpected {side} cutting file")
            snapshot.match(REVIEW + name, row["sha256"])
            names.append(name)
        for name in names:
            require(assembly.namelist().count(name) == 1 and assembly.read(name) == snapshot.files[REVIEW + name],
                    f"The assembled-board order contains a different {name}")
    reference = release["checks"]["cam_connectivity"]
    require(not reference["open_nets"] and not reference["shorted_nets"] and reference["ipc_sites_mapped"] > 0
            and reference["named_nets"] == release["checks"]["ipc_d356"]["named_nets"],
            "Invalid CAM connectivity evidence")
    with ZipFile(BytesIO(snapshot.files[FAB_ZIP])) as archive:
        names = archive.namelist()
        ipc_paths = [name for name in names if name.lower().endswith(".d356")]
        require(len(names) == len(set(names)) and len(ipc_paths) == 1, "Ambiguous fabrication archive entries or IPC netlist")
        actual = connectivity(archive, archive.read(ipc_paths[0]).decode())
    # JSON converts the physical layer numbers in the extractor to string keys.
    require(json.loads(json.dumps(actual)) == reference, "Fabrication copper or drill connectivity differs from CAM report")


def check_case_datums(housing, machining, usb):
    measured = housing["usb_sidewall_through_profile"]
    require(housing["top_plane_z"] == machining["plate_top_z"] == design.STOCK_TOP
            and housing["base_boss_seat_z"] == machining["pcb_bottom_z"] == design.PCB_SEAT_Z
            and measured["flat_deck_top_z_mm"] == design.BASE_TOP
            and machining["case_bottom_z"] == 0, "Released case and PCB seat differ from the design heights")
    require(usb["socket_mpn"] == design.USB.mpn
            and all(abs(a - b) <= .005 for a, b in zip(usb["system_entry_xyz_mm"],
                    measured["mouth_center_xyz_mm"], strict=True))
            and abs(usb["system_entry_xyz_mm"][2] - design.USB.center_z) <= .005,
            "USB receptacle and enclosure aperture differ from the mounted design")


def check_films(snapshot):
    film = snapshot.report(FILM_REPORT)
    snapshot.match(BOARD, film["board_sha256"])
    require(film["status"] == "pass" and film["units"] == "mm"
            and film["permanent_thickness_with_adhesive_mm"] == .10
            and set(film["sides"]) == set(FILM_NAMES), "Missing or invalid PCB insulation")
    for side, stem in FILM_NAMES.items():
        row = film["sides"][side]
        z0 = design.BOARD_TOP_Z if side == "Top" else design.PCB_SEAT_Z - .10
        z1, z2 = row["reopened_step_z_mm"]
        require(row["adhesive_normal_in_assembly_z"] == (-1 if side == "Top" else 1)
                and abs(z1 - z0) < .0001 and abs(z2 - z0 - .10) < .0001
                and row["minimum_toleranced_gap_mm"] > 0 and row["holes"] > 0,
                f"Incorrect {side} film placement or toleranced clearance")
        for suffix in ("dxf", "step"):
            snapshot.match(REVIEW + stem + "." + suffix, row[suffix + "_sha256"])


def check_mechanical(snapshot):
    usb = snapshot.report(REVIEW + "USB-port-check.json")
    fit = snapshot.report(REVIEW + "assembly-check.json")
    exports = snapshot.report(REVIEW + "assembly-export.json")
    for record in (exports, fit):
        snapshot.match(UPPER, record["upper_sha256"])
        snapshot.match(BASE, record["base_sha256"])
    snapshot.named_hashes(usb["housing_sha256"], (UPPER, BASE))
    machining = snapshot.report(REVIEW + "housing-machining.json")
    snapshot.named_hashes(machining["source_sha256"], (UPPER, BASE))
    bare = REVIEW + "Atelier65-Bare-PCB.step"
    populated = REVIEW + "Atelier65-Populated-PCB.step"
    housing = snapshot.report(REVIEW + "housing-inspection.json")
    snapshot.named_hashes(housing["source_sha256"], (UPPER, BASE, bare, PIN_MAP))
    deflection = snapshot.report(REVIEW + "board-deflection.json")
    snapshot.match(UPPER, deflection["upper_sha256"])
    snapshot.match(PURCHASING, deflection["purchasing_sha256"])
    snapshot.match(PURCHASING, exports["purchasing_sha256"])
    snapshot.named_hashes(exports["connector_source_sha256"], (CONNECTOR_MODEL,))
    solder = snapshot.report(REVIEW + "usb-solder-check.json")
    snapshot.match(CONNECTOR_MODEL, solder["model_sha256"])
    snapshot.match(BOARD, solder["board_sha256"])
    snapshot.match(CONTACT_TABLE, solder["pinout_sha256"])
    snapshot.match(CONTACT_TABLE, snapshot.report("PCB/verification.json")["j1"]["pinout_sha256"])
    pinout = list(csv.DictReader(StringIO(snapshot.files[CONTACT_TABLE].decode("utf-8"))))
    require(solder["land_order_along_positive_case_x"] == [r["kicad_pad"] for r in reversed(pinout)]
            and (solder["contact_count"], solder["tail_count"], solder["land_count"]) == (16, 16, 12),
            "The mounted USB connector and the reference land table differ")
    guides = solder["mechanical_guides"]
    require(set(guides) == {"left", "right"} and all(row["native_pad"] is None and row["net"] is None
            and row["worst_screened_corner_to_minimum_hole_wall_mm"] > 0 for row in guides.values()),
            "The two YWF guide holes must be separate, isolated and pass the fit gauge")
    require(solder["status"] == "pass" and len(solder["solder_tails"]) == 16
            and len(solder["rear_stakes"]) == len(solder["front_stakes"]) == 2
            and solder["tongue_tip_setback_from_case_mm"] == design.USB.tongue_setback
            and solder["exposed_tongue_in_front_of_shield_mm"] == design.USB.tongue_to_shroud,
            "USB connector, solder tails or mounting geometry differs")
    relief = housing["base_reliefs"]
    counts = relief["native_aligned_pockets"]
    require(counts["post"]["count"] == design.KEY_COUNT and counts["solder"]["count"] == 2 * design.KEY_COUNT
            and relief["max_solder_below_back_copper_mm"] == .50
            and min(relief["worst_peak_to_local_floor_mm"], relief["worst_post_to_local_floor_mm"],
                    relief["worst_back_film_to_flat_field_mm"]) > 0,
            "Base pockets or finished back-side clearance differ from the first-article limits")
    check_films(snapshot)
    published = exports["published_files_sha256"]
    required = [bare, populated, ASSEMBLY, REVIEW + "Atelier65-USB-edge.png", *FILM_FILES, *PIN_DRAWINGS, REVIEW + "Atelier65-keycap-1u.step", REVIEW + "Atelier65-bottom-row.png",
                REVIEW + "Atelier65-case-machining.pdf", REVIEW + "Atelier65-side-cutaway.png",
                REVIEW + "Atelier65-USB-soldering.pdf", REVIEW + "Atelier65-USB-soldering.png"]
    require(all(Path(path).name in published for path in required), "Mechanical export manifest omits a required output")
    for name, digest in published.items():
        require(Path(name).name == name, f"Unexpected filename in mechanical export: {name}")
        snapshot.match(REVIEW + name, digest)
    section = exports["side_cutaway"]
    require(section["filename"] == "Atelier65-side-cutaway.png", "Unexpected cutaway image")
    snapshot.match(ASSEMBLY, section["source_assembly_sha256"])
    snapshot.match(REVIEW + section["filename"], section["image_sha256"])
    for label, path in (("Assembly", ASSEMBLY), ("Bare-PCB", bare), ("Populated-PCB", populated)):
        snapshot.match(path, fit["reopened_step_files"][label]["sha256"])
    snapshot.match(ASSEMBLY, usb["source_assembly_sha256"])
    snapshot.match(CONNECTOR_MODEL, usb["source_socket_sha256"])
    require(fit["status"] == usb["status"] == "pass", "Unresolved mechanical interference")
    require(fit["minimum_smt_or_port_envelope_to_switch_model"]["mm"] > 0,
            "A switch contacts a component or the USB connector in the released assembly")
    notch = usb["PCB_notch"]
    require(notch["exposed_tongue_over_pcb_projection_mm3"] == 0
            and notch["projected_tongue_to_board_gap_mm"] > 0
            and abs(usb["entry_to_tongue_mm"] - design.USB.tongue_setback) < .001
            and notch["unsupported_tongue_length_mm"] == design.USB.tongue_to_shroud,
            "The released PCB must carry the root and clear the full projecting tongue")
    plug = usb["plug"]
    seats = plug["seating_by_orientation"]
    require(set(seats) == {"0", "180"} and min(row["first_contact_depth_bracket_mm"][0] for row in seats.values()) >= 6.00
            and all(row["minimum_depth_clearance_mm"] > 0 for row in seats.values())
            and 6.0 <= plug["entry_to_supplier_hard_stop_mm"] <= 6.4,
            "USB entry length or reversible rigid-plug travel differs from the mounted design")
    loaded = usb["low_board_and_switch_fit"]
    require(set(loaded["paired_switches"]) == {"SW7", "SW8"}
            and all(info["nominal_body_to_shield_vertical_mm"] >= loaded["minimum_actual_paired_gap_before_load_mm"]
                    for info in loaded["paired_switches"].values())
            and loaded["guaranteed_gap_for_measured_accepted_pairs_mm"] > 0
            and min(loaded["maximum_registered_and_loaded_barrel_to_base_mm"],
                    loaded["maximum_registered_and_loaded_barrel_to_upper_mm"]) > 0
            and loaded["flat_base_top_z_mm"] == design.BASE_TOP and loaded["under_connector_pocket_depth_mm"] == 0
            and loaded["maximum_finished_peak_mm"] == design.USB.finished_stake_solder_height
            and set(loaded["maximum_solder_envelope_to_base_mm"]) == {"SH1", "SH2", "SH3", "SH4", "locator_left", "locator_right"}
            and min(loaded["maximum_solder_envelope_to_base_mm"].values()) > 0,
            "The accepted switch/socket pairing or loaded connector exceeds the available pocket")
    travel = usb["installation_motion"]["insulation_film_travel"]
    require(travel["status"] == "pass" and set(travel["layers"]) == set(FILM_NAMES)
            and travel["phases"] and all(min(p["wall_clearance_bound_mm"], p["clamp_pass_margin_mm"]) > 0
                                        for p in travel["phases"]),
            "Insulation would catch a clamp or a wall during board installation")
    check_case_datums(housing, machining["drawing_datums"], usb)
    caps = snapshot.report(REVIEW + "keycap-motion.json")
    installed = fit["keycap_registration"]
    require(exports["layout_svg_sha256"] == installed["artwork_sha256"] == caps["layout_svg_sha256"],
            "Keycaps and assembly use different front artwork")
    snapshot.match(LAYOUT, caps["layout_svg_sha256"])
    require(caps["status"] == "pass" and set(caps["caps"]) == {"1u"}, "Incomplete or failed keycap inspection")
    for size, details in caps["caps"].items():
        path = REVIEW + f"Atelier65-keycap-{size}.step"
        snapshot.match(path, details["step_sha256"])
        snapshot.match(path, installed["part_sha256"][size])


def check_prefix_firmware(replay):
    require(replay["definition_decompressed_from_device"] is True and replay["dynamic_layers"] == 4
            and replay["dynamic_combo_slots"] == 0 and replay["layer_3_edit_survives_cold_boot"] is True,
            "Missing four-layer firmware or persistent dynamic keymap evidence")
    factory = replay["factory_fn_layer"]
    released = "00 00 00 00 00 00 00 00"

    def tap(usage):
        return [f"00 00 {usage:02x} 00 00 00 00 00", released]

    for number, key in enumerate("1234567890-=", start=1):
        result = factory["top_row"][key]
        require(result["output"] == f"F{number}" and result["reports_hex"] == tap(0x39 + number),
                f"Incorrect factory Fn+{key} press or release")
    custom = replay["prefix_layers_after_cold_boot"]
    require(factory["all_top_row_base_usages_restored"] is True and custom["fn_2"] == "F8"
            and custom["fn_2_reports_hex"] == tap(0x41) and custom["release_fn_then_2_reports_hex"] == tap(0x1f)
            and custom["space_keycode"] == "0x422C" and custom["space_hold_j"] == "Left"
            and custom["space_j_reports_hex"] == tap(0x50) and custom["space_tap_reports_hex"] == tap(0x2c)
            and custom["release_space_then_j_reports_hex"] == tap(0x0d)
            and custom["raw_hid_reset_restores_defaults_after_reboot"] is True,
            "Incorrect held prefix, base key after release, tap or reset after cold boot")


def digital_inputs(snapshot):
    for path in ("PCB/verification.json", "FAB/verification.json", REVIEW + "assembly-export.json",
                 REVIEW + "assembly-check.json", REVIEW + "USB-port-check.json", REVIEW + "board-deflection.json",
                 "progress/current-clearance.json", "progress/current-usb-reference.json"):
        snapshot.match(BOARD, snapshot.report(path)["pcb_sha256"])
    check_board(snapshot)
    check_schematic(snapshot)
    check_mechanical(snapshot)
    firmware = snapshot.report("FIRMWARE/verification.json")
    snapshot.match(FIRMWARE, firmware["binary_sha256"])
    snapshot.match(PIN_MAP, firmware["pin_map_sha256"])
    require(firmware["flash_matches_elf_byte_for_byte"] is True and firmware["usb_identity_hex"] == "FEED:676D",
            "Prototype firmware identity or rebuild differs")
    snapshot.match(VIAL, firmware["vial_definition_sha256"])
    require(firmware["verified_direct_gpio_entries"] == firmware["verified_base_and_fn_positions_each"] == 70,
            "Vial firmware and the 70-key layout differ")
    check_prefix_firmware(firmware["vial_protocol_replay"])
    check_configurator(snapshot)
    check_cam(snapshot)
    return snapshot.sha[BOARD]


def put(archive, name, data):
    item = ZipInfo(name)
    item.compress_type = ZIP_DEFLATED
    item.external_attr = 0o100644 << 16
    archive.writestr(item, data)


def bundle(output):
    if output.suffix.lower() != ".zip":
        raise ValueError("Use a .zip filename for the first-article package")
    if output.resolve() in {(ROOT / name).resolve() for name in CONTENTS}:
        raise ValueError("Choose an output distinct from the input files")
    snapshot = Snapshot.capture(ROOT, CONTENTS)
    board = digital_inputs(snapshot)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        staged = Path(temporary) / output.name
        sums = []
        with ZipFile(staged, "w") as archive:
            readme = ("Atelier65 首件交付\n\n从 FAB/first-article.md 开始，按工序填写实测记录。\n"
                      "四页原理图见 PCB/Atelier65-schematic.pdf。KiCad 源文件、项目库表和验收记录均在 PCB 目录。\n"
                      "制板与贴装分别使用 FAB 下的两个 ZIP，CNC 工厂使用 MECHANICAL/STP 与加工检验图。\n"
                      "正反绝缘膜的 DXF 在贴装包内，与 MECHANICAL/review 的 STEP 同向。\n"
                      "70 个轴位均使用 1u 键帽，加工尺寸见 MECHANICAL/KEYCAPS.md。Windows 配置程序及说明位于 Windows 目录。\n"
                      f"样机固件使用 FEED:676D。原生主板 SHA-256 为 {board}。\n")
            put(archive, "START-HERE.txt", readme.encode("utf-8"))
            sums.append(f"{sha256(readme.encode('utf-8')).hexdigest()}  START-HERE.txt")
            for name, data in snapshot.files.items():
                put(archive, name, data)
                sums.append(f"{snapshot.sha[name]}  {name}")
            put(archive, "SHA256SUMS.txt", ("\n".join(sums) + "\n").encode("utf-8"))
        staged.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "build/Atelier65-first-article.zip")
    bundle(parser.parse_args().output)
