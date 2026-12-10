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

BOARD = "PCB/Atelier65-F446-1k.kicad_pcb"
REVIEW = "MECHANICAL/review/"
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
BARE = REVIEW + "Atelier65-Bare-PCB.step"
CAD_REPORT = REVIEW + "current-review.json"
CAD_ARCHIVE = REVIEW + "Atelier65-current-assembly.zip"
CAD_MEMBERS = ("Atelier65-Assembly.step", "Atelier65-Populated-PCB.step")
APPROVAL = REVIEW + "first-article-approval.json"
UI_REPORT = "Windows/ui-check.json"
CONTENTS = (
    BOARD, PROJECT, RULES, PINS,
    *("PCB/" + path for path in schematic.SOURCES if "PCB/" + path not in (BOARD, PROJECT)),
    "PCB/" + schematic.PDF, "PCB/" + schematic.REPORT, "PCB/verify_schematic.py",
    "FAB/first-article.md", "FAB/README.md", FAB_ZIP,
    PCBA_ZIP, "FAB/verification.json", "FAB/release-check.json",
    PURCHASING, "FIRMWARE/README.md", "FIRMWARE/verification.json",
    FIRMWARE, VIAL, WINDOWS, "Windows/README.md", "Windows/BUILD.md", "Windows/configurator.png",
    "Windows/verification.json", *WEB_FILES, *LAUNCHER_SOURCES,
    PIN_MAP, "PCB/verification.json",
    "PCB/drc.json", "PCB/drc.json.provenance.json", LAYOUT,
    "MECHANICAL/CASE.md", "MECHANICAL/SCREWS.md", "MECHANICAL/USB/README.md", "MECHANICAL/USB/LOW_PIN_COUNT.md",
    "MECHANICAL/KEYCAPS.md", "MECHANICAL/THICKNESS.md",
    UPPER, BASE, CONNECTOR_MODEL, CONNECTOR_NOTE, *PIN_DRAWINGS, REVIEW + "usb-solder-current.json",
    REVIEW + "Atelier65-USB-soldering.pdf", REVIEW + "Atelier65-USB-soldering.png",
    BARE, CAD_REPORT, CAD_ARCHIVE, REVIEW + "housing-machining.json",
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
    reviewed = snapshot.report(CAD_REPORT)["projected_courtyard_review"]
    snapshot.match("PCB/drc.json", reviewed["native_drc_sha256"])
    checked_courtyards(raw, reviewed)
    snapshot.match(PINS, pcb["controller"]["pinout_sha256"])
    require(pcb["controller"]["ball_count"] == 144, "Incomplete controller pin check")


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


def check_configurator(snapshot, *, require_browser=True):
    windows = snapshot.report("Windows/verification.json")
    snapshot.match(WINDOWS, windows["exe_sha256"])
    expected = {path.removeprefix("Windows/"): snapshot.sha[path] for path in (*WEB_FILES, *LAUNCHER_SOURCES)}
    require(windows["source_sha256"] == expected
            and windows["target"] == "windows/amd64" and windows["two_output_paths_byte_identical"] is True,
            "Windows executable and embedded web assets lack matching build evidence")
    check_key_layout(snapshot)
    if not require_browser:
        return
    ui = snapshot.report(UI_REPORT)
    snapshot.match(FIRMWARE, ui["firmware_sha256"])
    require(ui["status"] == "pass" and ui["elf_sha256"] == snapshot.report("FIRMWARE/verification.json")["elf_sha256"]
            and ui["web_sha256"] == {Path(path).name: snapshot.sha[path] for path in WEB_FILES}
            and ui["circuit_power_cycle_simulated"] is True
            and ui["restored_factory_layout"] is True and ui["physical_positions"] == 70
            and ui["fn_top_row_hid_usages"] == list(range(58, 70))
            and all(ui["prefix_layers_after_cold_boot"].get(k) == v for k, v in
                    {"Fn+2": "F8", "Space+J": "Left", "Space tap": "Space"}.items()),
            "UI and compiled firmware lack matching Fn row, prefix, cold-boot or factory reset evidence")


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
        require(not any("insulation" in name.lower() for name in assembly.namelist()),
                "Obsolete insulation drawing in assembled-board order")
        for name in drawings:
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


def check_mechanical(snapshot, *, manufacturing=False):
    current = snapshot.report(CAD_REPORT)
    snapshot.match(BOARD, current["pcb_sha256"])
    snapshot.named_hashes(current["source_sha256"], (UPPER, BASE, BARE))
    snapshot.named_hashes(snapshot.report(REVIEW + "housing-machining.json")["source_sha256"], (UPPER, BASE))
    snapshot.match(CAD_ARCHIVE, current["model_zip_sha256"])
    with ZipFile(BytesIO(snapshot.files[CAD_ARCHIVE])) as archive:
        require(sorted(archive.namelist()) == sorted(CAD_MEMBERS), "Unexpected current STEP package contents")
        for name in CAD_MEMBERS:
            require(sha256(archive.read(name)).hexdigest() == current["assembly"][name]["sha256"],
                    f"Mixed or stale STEP: {name}")
    holes = current["fasteners"]
    require(current["status"] == "pass" and current["shell_height_mm"] == 7 and current["pcb_thickness_mm"] == .8
            and current["backplate_relief_count"] == 70 and current["backplate_relief_depth_mm"] == .5
            and set(holes) == {f"H{i}" for i in range(1, 10)}
            and {tuple(row["case_xy_mm"]) for row in holes.values()} == set(design.screw_sites())
            and all(row["pcb_bore_mm"] == row["base_bore_mm"] == 2.2 and row["pilot_diameter_mm"] == 1.6
                    and row["pilot_depth_mm"] == 2 and row["base_countersink_mm"] == 4
                    and row["base_countersink_angle_deg"] == 90 for row in holes.values()),
            "Unresolved current 7 mm housing, PCB or fastener geometry")
    solder = snapshot.report(REVIEW + "usb-solder-current.json")
    snapshot.match(BOARD, solder["board_sha256"])
    snapshot.match(CONNECTOR_MODEL, solder["model_sha256"])
    snapshot.match(CONTACT_TABLE, solder["pinout_sha256"])
    require(solder["status"] == "pass", "Unresolved receptacle solder geometry")
    if manufacturing:
        require(current.get("assembly_digital_fit_passed") is True,
                "Full assembly clearances are not yet approved for manufacturing")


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


def digital_inputs(snapshot, *, manufacturing=False):
    for path in ("PCB/verification.json", "FAB/verification.json", CAD_REPORT):
        snapshot.match(BOARD, snapshot.report(path)["pcb_sha256"])
    check_board(snapshot)
    check_schematic(snapshot)
    check_mechanical(snapshot, manufacturing=manufacturing)
    firmware = snapshot.report("FIRMWARE/verification.json")
    snapshot.match(FIRMWARE, firmware["binary_sha256"])
    snapshot.match(PIN_MAP, firmware["pin_map_sha256"])
    require(firmware["flash_matches_elf_byte_for_byte"] is True and firmware["usb_identity_hex"] == "FEED:676D",
            "Prototype firmware identity or rebuild differs")
    snapshot.match(VIAL, firmware["vial_definition_sha256"])
    require(firmware["verified_direct_gpio_entries"] == firmware["verified_base_and_fn_positions_each"] == 70,
            "Vial firmware and the 70-key layout differ")
    check_prefix_firmware(firmware["vial_protocol_replay"])
    check_configurator(snapshot, require_browser=manufacturing)
    check_cam(snapshot)
    return snapshot.sha[BOARD]


def put(archive, name, data):
    item = ZipInfo(name)
    item.compress_type = ZIP_DEFLATED
    item.external_attr = 0o100644 << 16
    archive.writestr(item, data)


def bundle(output, *, review_only=False):
    # A missing or stale approval never opens the manufacturing gate.
    if not review_only and not (ROOT / APPROVAL).is_file():
        raise ValueError("70-key fabrication on hold: missing a signed-off first-article approval")
    if output.suffix.lower() != ".zip":
        raise ValueError("Use a .zip filename for the first-article package")
    if output.resolve() in {(ROOT / name).resolve() for name in CONTENTS}:
        raise ValueError("Choose an output distinct from the input files")
    snapshot = Snapshot.capture(ROOT, CONTENTS if review_only else (*CONTENTS, APPROVAL, UI_REPORT))
    if not review_only:
        approved = snapshot.report(APPROVAL)
        require(approved.get("status") == "approved" and approved.get("physical_checks") ==
                {"m2_clamp_and_thread": True, "usb_and_switch_fit": True, "factory_record": True},
                "70-key fabrication on hold: physical acceptance is incomplete")
        snapshot.named_hashes(approved.get("input_sha256"), (BOARD, UPPER, BASE, CAD_REPORT))
    board = digital_inputs(snapshot, manufacturing=not review_only)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        staged = Path(temporary) / output.name
        sums = []
        with ZipFile(staged, "w") as archive:
            label = "Atelier65 数字审阅包：不得据此投产" if review_only else "Atelier65 首件交付"
            readme = (f"{label}\n\n从 FAB/first-article.md 开始，按工序填写实测记录。\n"
                      "70 键 PCB 外形 260.60 × 89.20 mm，不是 100 × 100 mm 小板。\n"
                      "四页原理图见 PCB/Atelier65-schematic.pdf。KiCad 源文件、项目库表和验收记录均在 PCB 目录。\n"
                      "制板与贴装分别使用 FAB 下的两个 ZIP，机壳标称模型见 MECHANICAL/STP；整机和贴装 STEP 见当前审阅 ZIP。\n"
                      "绝缘膜由装配方自制，本包不含膜图或为膜预留的尺寸。\n"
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
    parser.add_argument("--review-only", action="store_true", help="Export checked digital review files; not a production order")
    args = parser.parse_args()
    bundle(args.output, review_only=args.review_only)
