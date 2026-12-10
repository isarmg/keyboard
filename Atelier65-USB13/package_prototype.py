"""Package the USB13 snapshot from the same files reviewed in the worktree."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parent
ARCHIVE = "Atelier65-USB13-Prototype.zip"
REFERENCE_VIEWS = frozenset({"MECHANICAL/Atelier65-USB13-Bare-PCB.stp",
                             "MECHANICAL/Atelier65-USB13-PCBA.stp"})
ASSEMBLY = "MECHANICAL/Atelier65-USB13-Assembly.stp"
ASSEMBLY_FLAT = "MECHANICAL/Atelier65-USB13-Assembly-flat.stp"
PARTS = ("FAB", "FIRMWARE", "LAYOUT", "MECHANICAL", "PCB", "VIEWS", "Windows")


def restore_assembly_views(snapshot, source):
    """Recover only omitted STEP views from the previous package, never extract it."""
    missing = [name for name in (ASSEMBLY, ASSEMBLY_FLAT) if name not in snapshot]
    if not missing:
        return
    cad = json.loads(snapshot["MECHANICAL/revision-check.json"])
    try:
        with ZipFile(source) as archive:
            entries = archive.namelist()
            for name in missing:
                if entries.count(name) != 1:
                    raise ValueError(f"Expected one {name} in {source.name}; regenerate the STEP views")
                data = archive.read(name)
                if sha256(data).hexdigest() != cad["sha256"][Path(name).name]:
                    raise ValueError(f"STEP differs from current CAD report: {name}; regenerate the STEP views")
                snapshot[name] = data
    except (FileNotFoundError, BadZipFile) as exc:
        raise ValueError(f"Cannot recover STEP views from {source.name}; regenerate them in MECHANICAL/") from exc


def verify_ywf(snapshot):
    def report(name):
        return json.loads(snapshot[name])

    def match(name, hexdigest):
        if sha256(snapshot[name]).hexdigest() != hexdigest:
            raise ValueError(f"Mixed revision in YWF package: {name}")

    board = "PCB/Atelier65-USB13.kicad_pcb"
    cad = report("MECHANICAL/revision-check.json")
    fab = report("FAB/verification.json")
    display = cad["independent_import_freecad"]
    if cad["positive_volume_interference_mm3"] or cad["assembly"]["free_roots"] != 1:
        raise ValueError("Mechanical validation did not pass")
    if display["visible_direct_parts"] != cad["assembly"]["component_occurrences"]:
        raise ValueError("FreeCAD did not display the entire assembly")
    match(ASSEMBLY_FLAT, cad["flat"]["step_sha256"])
    for name, checksum in cad["sha256"].items():
        path = "MECHANICAL/" + name
        if path in snapshot or path not in REFERENCE_VIEWS:
            match(path, checksum)
    for name, checksum in report("verification.json")["reports"].items():
        match(name, checksum)
    if cad["flat"]["component_occurrences"] != 0 or cad["flat"]["solids"] != cad["assembly"]["solids"]:
        raise ValueError("Flat colour product differs from named assembly")
    match(board, cad["board_sha256"])
    match(board, fab["board_sha256"])
    match(ASSEMBLY, display["assembly_sha256"])
    match("FAB/Atelier65-USB13-Fabrication.zip", fab["fabrication_zip_sha256"])
    match("FAB/Atelier65-USB13-Assembly.zip", fab["assembly_zip_sha256"])
    match("FIRMWARE/Atelier65-USB13.bin", fab["binary_sha256"])


def package(root, output, *, ywf=False, compact=False):
    files = [root / name for name in ("README.md", "verification.json", Path(__file__).name)]
    for name in PARTS:
        files.extend(path for path in (root / name).rglob("*")
                     if path.is_file() and path.suffix not in (".kicad_prl", ".pyc", ".tmp")
                     and not any(part.startswith((".", "__", "~")) or part in ("node_modules", "build")
                                 for part in path.relative_to(root).parts))
    snapshot = {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(files)}
    if ywf:
        restore_assembly_views(snapshot, root / ARCHIVE)
        verify_ywf(snapshot)
    if compact:
        snapshot = {name: data for name, data in snapshot.items() if name not in REFERENCE_VIEWS}
    manifest = "".join(f"{sha256(data).hexdigest()}  {name}\n" for name, data in snapshot.items())
    snapshot["SHA256SUMS.txt"] = manifest.encode()
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix(output.suffix + ".tmp")
    with ZipFile(temp, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in sorted(snapshot.items()):
            member = ZipInfo(name)
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            archive.writestr(member, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(temp) as archive:
        if set(archive.namelist()) != set(snapshot) or archive.testzip() is not None or any(
            archive.read(name) != data for name, data in snapshot.items()
        ):
            raise ValueError("Archive readback does not match the packaging snapshot")
    temp.replace(output)
    (root / "SHA256SUMS.txt").write_bytes(snapshot["SHA256SUMS.txt"])
    print(f"{output.name}: {len(snapshot) - 1} files verified")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ARCHIVE)
    parser.add_argument("--ywf", action="store_true", help="Require complete YWF manufacturing provenance")
    parser.add_argument("--compact", action="store_true", help="Skip duplicate bare/populated PCB preview views")
    args = parser.parse_args()
    package(ROOT, args.output, ywf=args.ywf, compact=args.compact)
