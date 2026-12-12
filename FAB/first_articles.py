"""Pack and verify Atelier65 first-article engineering kits without publishing or ordering."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent.parent
VARIANTS = {
    "70-key": {
        "pcb": "PCB/Atelier65-G0B1-70key.kicad_pcb",
        "project": "PCB",
        "firmware": "FIRMWARE",
    },
    "4x4": {
        "pcb": "Atelier65-4x4/KiCad/Atelier65-4x4.kicad_pcb",
        "project": "Atelier65-4x4/KiCad",
        "firmware": "Atelier65-4x4/Firmware",
    },
}
BASE = "c4b5d902ef46ed26e20303e51a1af633c3063def"
VARIANT_BASES = {
    "70-key": "e175fb20579713b4bb861d4488e46735ac1282dd",
    "4x4": "a13b70f25ba4870b739e9dbdd14fecf2fa08f9c4",
}
FAB = ROOT / "FAB" / "First-Article"
FIRMWARE_SOURCE = "Firmware-source/"
KICAD_SOURCE = "Source/KiCad/"
EXCLUDED = {".git", "__pycache__"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def hash_data(data):
    return hashlib.sha256(data).hexdigest()


def file_paths(folder):
    return sorted(
        p for p in folder.rglob("*")
        if p.is_file() and not EXCLUDED.intersection(p.relative_to(folder).parts)
        and p.suffix not in {".pyc", ".kicad_prl", ".lck"}
    )


def package(key, stage, out):
    cfg = VARIANTS[key]
    require(stage.is_dir(), f"Missing staging directory: {stage}")
    out.mkdir(parents=True, exist_ok=True)
    filename = out / f"Atelier65-{key}-FIRST-ARTICLE-REVIEW.zip"
    paths = file_paths(stage)
    members = {p.relative_to(stage).as_posix(): p.read_bytes() for p in paths}
    member_board = KICAD_SOURCE + Path(cfg["pcb"]).name
    require(members.get(member_board) == (ROOT / cfg["pcb"]).read_bytes(),
            f"{key}: staged PCB differs from repository")
    meta = {
        "variant": key,
        "source_commit": VARIANT_BASES.get(key, BASE),
        "board_path": cfg["pcb"],
        "board_sha256": hash_data(members[member_board]),
        "release_status": "engineering-review-only",
        "members": {path: hash_data(data) for path, data in members.items()},
    }
    complete = dict(members)
    complete["MANIFEST.json"] = (json.dumps(meta, ensure_ascii=False, indent=2) + "\n").encode()
    tmp = filename.with_suffix(".tmp")
    with ZipFile(tmp, "w", compression=ZIP_DEFLATED, compresslevel=9) as z:
        for path, data in sorted(complete.items()):
            zi = ZipInfo(path, (2026, 12, 11, 0, 0, 0))
            zi.compress_type = ZIP_DEFLATED
            zi.external_attr = 0o100644 << 16
            z.writestr(zi, data)
    tmp.replace(filename)
    check(filename, key)
    print(f"{hash_data(filename.read_bytes())}  {filename.name}")
    return filename


def check(path, key):
    cfg = VARIANTS[key]
    with ZipFile(path) as z:
        names = z.namelist()
        require(len(names) == len(set(names)), f"{path}: duplicate archive members")
        require(all(not PurePosixPath(p).is_absolute() and ".." not in PurePosixPath(p).parts
                    and "\\" not in p for p in names), f"{path}: unsafe archive name")
        meta = json.loads(z.read("MANIFEST.json"))
        require(meta["variant"] == key and meta["board_path"] == cfg["pcb"]
                and meta["release_status"] == "engineering-review-only" and meta["source_commit"] == VARIANT_BASES.get(key, BASE),
                f"{path}: incorrect revision or variant")
        require(set(meta["members"]) == set(names) - {"MANIFEST.json"}, f"{path}: unexpected members")
        for name, digest in meta["members"].items():
            require(hash_data(z.read(name)) == digest, f"{path}: checksum mismatch in {name}")
        board = ROOT / cfg["pcb"]
        archived_board = KICAD_SOURCE + board.name
        require(meta["board_sha256"] == hash_data(board.read_bytes())
                == hash_data(z.read(archived_board)), f"{path}: PCB source differs")
        proj = ROOT / cfg["project"]
        for f in (board.with_suffix(".kicad_pro"), board.with_suffix(".kicad_dru"),
                  proj / "Atelier.kicad_sym", proj / "fp-lib-table", proj / "sym-lib-table",
                  *proj.glob("*.kicad_sch"), *(proj / "Atelier.pretty").glob("*.kicad_mod")):
            require(z.read(KICAD_SOURCE + f.relative_to(proj).as_posix()) == f.read_bytes(),
                    f"{path}: KiCad source differs: {f.name}")
        fw = ROOT / cfg["firmware"]
        expected_fw = {FIRMWARE_SOURCE + f.relative_to(fw).as_posix(): hash_data(f.read_bytes())
                       for f in file_paths(fw)}
        require(expected_fw == {k:v for k,v in meta["members"].items() if k.startswith(FIRMWARE_SOURCE)},
                f"{path}: firmware source differs")
        if key == "4x4":
            mechanical = ROOT / "Atelier65-4x4" / "Mechanical"
            for name in ("Atelier65-4x4-Upper.stp", "Atelier65-4x4-Base-14p2-Review.stp", "SHA256SUMS"):
                require(z.read("Case-Review-Only/" + name) == (mechanical / name).read_bytes(),
                        f"{path}: mechanical source differs: {name}")
        gbr = [n for n in names if n.endswith("-仅供厂审.zip")]
        require(len(gbr)==1, f"{path}: expect one CAM-only ZIP")
        import io
        with ZipFile(io.BytesIO(z.read(gbr[0]))) as nested:
            raw = {p: nested.read(p) for p in nested.namelist()}
            require(sum(b"FileFunction,Copper,L" in d for d in raw.values()) == 4,
                    f"{path}: expect four copper layers")
            require(len([p for p in raw if p.endswith(".drl")]) == 2, f"{path}: expect PTH and NPTH")
        require(any("BOM" in n and n.endswith(".csv") for n in names) and
                any("CPL" in n and n.endswith(".csv") for n in names), f"{path}: missing assembly records")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=("pack", "verify"))
    ap.add_argument("--staging", type=Path)
    ap.add_argument("--out", type=Path, default=FAB)
    a = ap.parse_args()
    if a.action == "pack":
        require(a.staging is not None, "pack requires --staging with 70-key/ and 4x4/")
        for k in VARIANTS:
            package(k, a.staging/k, a.out)
    else:
        for k in VARIANTS:
            check(a.out/f"Atelier65-{k}-FIRST-ARTICLE-REVIEW.zip", k)
            print(f"{k}: contents, source, PCB, firmware and CAM manifest match")


if __name__ == "__main__":
    main()
