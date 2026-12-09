"""Build the portable configurator twice, test its HTTP server, and verify its Windows PE header."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import struct
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
PRODUCT = "Atelier65-USB13-Configurator.exe"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--go", default="go", help="Path to the Go toolchain")
    args = parser.parse_args()
    host_env = {**os.environ, "CGO_ENABLED": "0", "GOTOOLCHAIN": "local", "GOTELEMETRY": "off",
                "GOSUMDB": "off", "GOPROXY": "off"}
    for var in ("GOOS", "GOARCH"):
        host_env.pop(var, None)
    windows = {**host_env, "GOOS": "windows", "GOARCH": "amd64"}

    def go(*command, env=host_env):
        result = subprocess.run([args.go, *command], cwd=ROOT, env=env, stdout=subprocess.PIPE, text=True)
        if result.returncode:
            raise SystemExit(result.stdout or f"Go failed with status {result.returncode}: {command}")
        return result.stdout

    modules = go("list", "-m", "all").splitlines()
    if modules != ["github.com/isarmg/keyboard/Atelier65-USB13/Windows"]:
        raise ValueError(f"Unexpected module dependencies: {modules}")
    go("test", "-count=1", "./...")
    go("vet", "./...", env=windows)
    flags = ["-trimpath", "-buildvcs=false", "-ldflags=-s -w -H=windowsgui -buildid="]
    with TemporaryDirectory(dir=ROOT) as work:
        binary = Path(work) / PRODUCT
        go("build", *flags, "-o", str(binary), ".", env=windows)
        first = binary.read_bytes()
        second = Path(work) / "rebuild.exe"
        go("build", *flags, "-o", str(second), ".", env=windows)
        if first != second.read_bytes():
            raise ValueError("Independent build outputs differ")
        pe = struct.unpack_from("<I", first, 0x3C)[0]
        if first[:2] != b"MZ" or first[pe:pe + 4] != b"PE\0\0":
            raise ValueError("Invalid Windows PE signature")
        machine, = struct.unpack_from("<H", first, pe + 4)
        magic, = struct.unpack_from("<H", first, pe + 24)
        subsystem, = struct.unpack_from("<H", first, pe + 24 + 68)
        if (machine, magic, subsystem) != (0x8664, 0x20B, 2):
            raise ValueError("Expected x86-64 PE32+ Windows GUI subsystem")
        files = [ROOT / "go.mod", *ROOT.glob("*.go"), Path(__file__).resolve(),
                 *(p for p in (ROOT / "web").rglob("*") if p.is_file())]
        report = {
            "artifact": PRODUCT, "exe_sha256": digest(first), "size_bytes": len(first),
            "source_sha256": {p.relative_to(ROOT).as_posix(): digest(p.read_bytes()) for p in sorted(files)},
            "target": "windows/amd64", "pe_subsystem": "Windows GUI", "pe_format": "PE32+",
            "go": go("version").strip(), "go_flags": flags, "external_go_modules": [],
            "host": platform.system(), "host_http_tests_passed": True, "windows_go_vet_passed": True,
            "two_output_paths_byte_identical": True, "physical_windows_browser_and_device_tested": False,
        }
        destination = Path(work) / "verification.json"
        destination.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        binary.replace(ROOT / PRODUCT)
        destination.replace(ROOT / "verification.json")
    print(PRODUCT, report["exe_sha256"], report["size_bytes"])


if __name__ == "__main__":
    main()
