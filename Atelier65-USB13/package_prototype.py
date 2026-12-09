"""Package the USB13 snapshot from the same files reviewed in the worktree."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parent
ARCHIVE = "Atelier65-USB13-Prototype.zip"
PARTS = ("FAB", "FIRMWARE", "LAYOUT", "MECHANICAL", "PCB", "VIEWS")


def package(root, output):
    files = [root / name for name in ("README.md", "verification.json", Path(__file__).name)]
    for name in PARTS:
        files.extend(path for path in (root / name).rglob("*")
                     if path.is_file() and not any(part.startswith((".", "__"))
                                                   for part in path.relative_to(root).parts))
    snapshot = {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(files)}
    manifest = "".join(f"{sha256(data).hexdigest()}  {name}\n" for name, data in snapshot.items())
    snapshot["SHA256SUMS.txt"] = manifest.encode()
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix(output.suffix + ".tmp")
    with ZipFile(temp, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for name, data in sorted(snapshot.items()):
            member = ZipInfo(name)
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            archive.writestr(member, data, compress_type=ZIP_DEFLATED, compresslevel=6)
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
    args = parser.parse_args()
    package(ROOT, args.output)
