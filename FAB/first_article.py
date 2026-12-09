"""Bundle the checked first-article files, preserving repository-relative paths."""
import argparse
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import MappingProxyType
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from PCB import verify_schematic as schematic

BOARD = "PCB/Atelier65-F446-1k.kicad_pcb"
ASSEMBLY = "MECHANICAL/review/Atelier65-Assembly.step"
REVIEW = "MECHANICAL/review/"
UPPER = "MECHANICAL/STP/ATELIER65_UPPER.stp"
BASE = "MECHANICAL/STP/ATELIER65_BASE.stp"
PIN_MAP = "PCB/key-pin-map.csv"
PINS = "PCB/stm32f446-ufbga144.csv"
PROJECT, RULES = (str(Path(BOARD).with_suffix(suffix)) for suffix in (".kicad_pro", ".kicad_dru"))
DRC_INPUTS = (BOARD, PROJECT, RULES, *("PCB/" + name for name in (
    *schematic.SHEETS, "Atelier.kicad_sym", "sym-lib-table", "fp-lib-table")))
LAYOUT = "LAYOUT/Atelier65-Grid190-68-Front.svg"
PURCHASING = "FAB/sources/purchasing.csv"
FIRMWARE = "FIRMWARE/Atelier65-F446-1k-Backlight.bin"
FAB_ZIP = "FAB/Atelier65-PCB-fabrication.zip"
PCBA_ZIP = "FAB/Atelier65-PCB-assembly.zip"
ROUTING = "progress/production-routing.json"
CONTENTS = (
    BOARD, PROJECT, RULES, PINS,
    *("PCB/" + path for path in schematic.SOURCES if "PCB/" + path not in (BOARD, PROJECT)),
    "PCB/" + schematic.PDF, "PCB/" + schematic.REPORT, "PCB/verify_schematic.py",
    "FAB/first-article.md", "FAB/README.md", FAB_ZIP,
    PCBA_ZIP, "FAB/verification.json", "FAB/release-check.json",
    PURCHASING, "FIRMWARE/README.md", "FIRMWARE/verification.json",
    FIRMWARE, PIN_MAP, "PCB/verification.json",
    "PCB/drc.json", "PCB/drc.json.provenance.json", LAYOUT,
    "MECHANICAL/CASE.md", "MECHANICAL/USB/README.md", "MECHANICAL/KEYCAPS.md",
    UPPER, BASE,
    "MECHANICAL/review/Atelier65-case-machining.pdf", ASSEMBLY,
    "MECHANICAL/review/Atelier65-Bare-PCB.step", "MECHANICAL/review/Atelier65-Populated-PCB.step",
    "MECHANICAL/review/Atelier65-USB-port-section.png", "MECHANICAL/review/Atelier65-side-cutaway.png",
    "MECHANICAL/review/Atelier65-controller-pocket.png", "MECHANICAL/review/Atelier65-case-corners.png",
    "MECHANICAL/review/Atelier65-stabilizer-slots.png", "MECHANICAL/review/Atelier65-stabilizer-window.png",
    "MECHANICAL/review/Atelier65-usb-and-clip-detail.png", "MECHANICAL/review/Atelier65-machining-details.png",
    "MECHANICAL/review/Atelier65-keycap-1u.step", "MECHANICAL/review/Atelier65-keycap-3u.step",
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
    require(usb["protected_pair_geometry_unchanged"] is True, "Protected USB pair geometry changed")
    route = snapshot.report(ROUTING)
    snapshot.match(BOARD, route["final_board_sha256"])
    snapshot.match(BOARD, route["pcb_sha256"])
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
    require(parity["components"] == 263 and parity["numbered_pins"] == 663
            and parity["no_connect_pins"] == 39 and parity["connected_nets"] == 159
            and set(parity["test_points"]) == {f"TP{i}" for i in range(1, 10)}
            and set(parity["mechanical_only"]) == {f"H{i}" for i in range(1, 10)},
            "Schematic parity coverage differs from the direct-solder first article")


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


def check_mechanical(snapshot):
    usb = snapshot.report(REVIEW + "USB-port-check.json")
    fit = snapshot.report(REVIEW + "assembly-check.json")
    exports = snapshot.report(REVIEW + "assembly-export.json")
    for record in (exports, fit):
        snapshot.match(UPPER, record["upper_sha256"])
        snapshot.match(BASE, record["base_sha256"])
    snapshot.named_hashes(usb["housing_sha256"], (UPPER, BASE))
    snapshot.named_hashes(snapshot.report(REVIEW + "housing-machining.json")["source_sha256"], (UPPER, BASE))
    bare = REVIEW + "Atelier65-Bare-PCB.step"
    populated = REVIEW + "Atelier65-Populated-PCB.step"
    snapshot.named_hashes(snapshot.report(REVIEW + "housing-inspection.json")["source_sha256"], (UPPER, BASE, bare, PIN_MAP))
    deflection = snapshot.report(REVIEW + "board-deflection.json")
    snapshot.match(UPPER, deflection["upper_sha256"])
    snapshot.match(PURCHASING, deflection["purchasing_sha256"])
    snapshot.match(PURCHASING, exports["purchasing_sha256"])
    published = exports["published_files_sha256"]
    required = [bare, populated, ASSEMBLY, *(REVIEW + f"Atelier65-keycap-{size}u.step" for size in (1, 3)),
                REVIEW + "Atelier65-case-machining.pdf", REVIEW + "Atelier65-side-cutaway.png"]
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
    require(fit["status"] == usb["status"] == "pass", "Unresolved mechanical interference")
    caps = snapshot.report(REVIEW + "keycap-motion.json")
    installed = fit["keycap_registration"]
    require(exports["layout_svg_sha256"] == installed["artwork_sha256"] == caps["layout_svg_sha256"],
            "Keycaps and assembly use different front artwork")
    snapshot.match(LAYOUT, caps["layout_svg_sha256"])
    require(caps["status"] == "pass" and set(caps["caps"]) == {"1u", "3u"}, "Incomplete or failed keycap inspection")
    for size, details in caps["caps"].items():
        path = REVIEW + f"Atelier65-keycap-{size}.step"
        snapshot.match(path, details["step_sha256"])
        snapshot.match(path, installed["part_sha256"][size])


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
                      "键帽 STEP 用于打样。3u 滑块及钢丝仍需供方图纸或样件，配样和试装要求见 MECHANICAL/KEYCAPS.md。\n"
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
