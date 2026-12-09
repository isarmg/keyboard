"""Bundle the checked first-article files, preserving repository-relative paths."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
BOARD = "PCB/Atelier65-F446-1k.kicad_pcb"
ASSEMBLY = "MECHANICAL/review/Atelier65-Assembly.step"
CONTENTS = (
    "FAB/first-article.md", "FAB/README.md", "FAB/Atelier65-PCB-fabrication.zip",
    "FAB/Atelier65-PCB-assembly.zip", "FAB/verification.json", "FAB/release-check.json",
    "FAB/sources/purchasing.csv", "FIRMWARE/README.md", "FIRMWARE/verification.json",
    "FIRMWARE/Atelier65-F446-1k-Backlight.bin", "PCB/key-pin-map.csv", "PCB/verification.json",
    "PCB/drc.json", "PCB/drc.json.provenance.json", "LAYOUT/Atelier65-Grid190-68-Front.svg",
    "MECHANICAL/CASE.md", "MECHANICAL/USB/README.md", "MECHANICAL/KEYCAPS.md",
    "MECHANICAL/STP/ATELIER65_UPPER.stp", "MECHANICAL/STP/ATELIER65_BASE.stp",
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
    "MECHANICAL/review/assembly-check.json",
    "MECHANICAL/review/USB-port-check.json", "MECHANICAL/review/assembly-export.json",
    "progress/current-clearance.json", "progress/current-usb-reference.json", "progress/first-article-routes.json",
    "progress/board-top.png", "progress/board-bottom.png",
)


def report(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digital_inputs():
    paths = {Path(path).name: ROOT / path for path in (BOARD, *CONTENTS)}

    def check_digests(digests):
        for name, expected in digests.items():
            require(sha256(paths[name].read_bytes()).hexdigest() == expected, f"Input changed: {name}")

    board = sha256((ROOT / BOARD).read_bytes()).hexdigest()
    inputs = report("FAB/release-check.json")
    require(inputs["file_comparison_passed"], "Manufacturing package comparison failed")
    check_digests(inputs["inputs_sha256"])
    for path in ("PCB/verification.json", "FAB/verification.json", "MECHANICAL/review/assembly-export.json",
                 "MECHANICAL/review/assembly-check.json", "MECHANICAL/review/USB-port-check.json",
                 "progress/current-clearance.json", "progress/current-usb-reference.json"):
        require(report(path)["pcb_sha256"] == board, f"Board revision differs in {path}")
    assembly = sha256((ROOT / ASSEMBLY).read_bytes()).hexdigest()
    usb = report("MECHANICAL/review/USB-port-check.json")
    fit = report("MECHANICAL/review/assembly-check.json")
    exports = report("MECHANICAL/review/assembly-export.json")
    section = exports["side_cutaway"]
    require(section["source_assembly_sha256"] == assembly, "Section image belongs to a different assembly")
    check_digests(exports["published_files_sha256"])
    check_digests({section["filename"]: section["image_sha256"], "purchasing.csv": exports["purchasing_sha256"]})
    check_digests(report("MECHANICAL/review/housing-inspection.json")["source_sha256"])
    caps = report("MECHANICAL/review/keycap-motion.json")
    layout = "Atelier65-Grid190-68-Front.svg"
    check_digests({layout: caps["layout_svg_sha256"]})
    installed = fit["keycap_registration"]
    require(exports["layout_svg_sha256"] == installed["artwork_sha256"] == caps["layout_svg_sha256"],
            "Keycaps and assembly use different front artwork")
    require(caps["status"] == "pass", "Keycap travel failed")
    require(installed["part_sha256"] == {size: details["step_sha256"] for size, details in caps["caps"].items()},
            "Installed keycaps differ from the inspected parts")
    check_digests({f"Atelier65-keycap-{size}.step": details["step_sha256"] for size, details in caps["caps"].items()})
    require(usb["source_assembly_sha256"] == assembly and
            fit["reopened_step_files"]["Assembly"]["sha256"] == assembly, "Assembly inspection is stale")
    require(fit["status"] == usb["status"] == "pass", "Unresolved mechanical interference")
    drc = report("PCB/verification.json")
    check_digests({"drc.json": drc["drc_source"]["report_sha256"]})
    require(not drc["drc_unconnected"] and not drc["drc_severities"].get("error"), "Open DRC errors or connections")
    firmware = report("FIRMWARE/verification.json")
    check_digests({"Atelier65-F446-1k-Backlight.bin": firmware["binary_sha256"],
                   "key-pin-map.csv": firmware["pin_map_sha256"]})
    require(firmware["flash_matches_elf_byte_for_byte"] and firmware["usb_identity_hex"] == "FEED:676D",
            "Prototype firmware identity or rebuild differs")
    return board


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
    board = digital_inputs()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        staged = Path(temporary) / output.name
        sums = []
        with ZipFile(staged, "w") as archive:
            readme = ("Atelier65 首件交付\n\n从 FAB/first-article.md 开始，按工序填写实测记录。\n"
                      "制板与贴装分别使用 FAB 下的两个 ZIP，CNC 工厂使用 MECHANICAL/STP 与加工检验图。\n"
                      "键帽 STEP 用于打样。3u 滑块及钢丝仍需供方图纸或样件，配样和试装要求见 MECHANICAL/KEYCAPS.md。\n"
                      f"样机固件使用 FEED:676D。原生主板 SHA-256 为 {board}。\n")
            put(archive, "START-HERE.txt", readme.encode("utf-8"))
            sums.append(f"{sha256(readme.encode('utf-8')).hexdigest()}  START-HERE.txt")
            for name in CONTENTS:
                data = (ROOT / name).read_bytes()
                put(archive, name, data)
                sums.append(f"{sha256(data).hexdigest()}  {name}")
            put(archive, "SHA256SUMS.txt", ("\n".join(sums) + "\n").encode("utf-8"))
        staged.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "build/Atelier65-first-article.zip")
    bundle(parser.parse_args().output)
