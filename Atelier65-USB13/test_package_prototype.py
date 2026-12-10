"""Check clean-clone STEP recovery without using the large production archive."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock
from zipfile import ZipFile

from package_prototype import ARCHIVE, ASSEMBLY, ASSEMBLY_FLAT, package, restore_assembly_views


class AssemblyViews(unittest.TestCase):
    def setUp(self):
        source = TemporaryDirectory()
        self.addCleanup(source.cleanup)
        self.root = Path(source.name)
        self.zip = self.root / ARCHIVE
        self.views = {ASSEMBLY: b"named", ASSEMBLY_FLAT: b"flat"}
        self.cad_report = json.dumps(
            {"sha256": {Path(name).name: sha256(data).hexdigest()
                        for name, data in self.views.items()}}
        ).encode()
        self.snapshot = {"MECHANICAL/revision-check.json": self.cad_report}

    def write_zip(self, entries):
        with ZipFile(self.zip, "w") as archive:
            for name, data in entries:
                archive.writestr(name, data)

    def test_recovers_only_the_two_reviewed_views(self):
        self.write_zip([*self.views.items(), ("PCB/cannot-reuse.kicad_pcb", b"older board")])
        restore_assembly_views(self.snapshot, self.zip)
        self.assertEqual(self.snapshot, {"MECHANICAL/revision-check.json": self.cad_report, **self.views})

    def test_local_views_take_precedence_even_without_archive(self):
        self.snapshot.update(self.views)
        restore_assembly_views(self.snapshot, self.zip)
        self.assertEqual(self.snapshot, {"MECHANICAL/revision-check.json": self.cad_report, **self.views})

    def test_rejects_stale_archive(self):
        self.write_zip([(ASSEMBLY, b"stale"), (ASSEMBLY_FLAT, self.views[ASSEMBLY_FLAT])])
        with self.assertRaisesRegex(ValueError, "STEP differs from current CAD report"):
            restore_assembly_views(self.snapshot, self.zip)

    def test_requires_missing_view_in_archive(self):
        self.write_zip([(ASSEMBLY_FLAT, self.views[ASSEMBLY_FLAT])])
        with self.assertRaisesRegex(ValueError, "Expected one .*Assembly.stp"):
            restore_assembly_views(self.snapshot, self.zip)

    def test_rejects_corrupt_archive(self):
        self.zip.write_bytes(b"incomplete write")
        with self.assertRaisesRegex(ValueError, "Cannot recover STEP views"):
            restore_assembly_views(self.snapshot, self.zip)

    def test_input_zip_can_also_be_the_output(self):
        for name, data in {
            "README.md": b"README",
            "verification.json": b"{}",
            "package_prototype.py": b"pack",
            **self.snapshot,
        }.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.write_zip(self.views.items())
        with mock.patch("package_prototype.verify_ywf") as verify:
            package(self.root, self.zip, ywf=True, compact=True)
            for name, content in self.views.items():
                self.assertEqual(verify.call_args.args[0][name], content)
        with ZipFile(self.zip) as archive:
            self.assertEqual({name: archive.read(name) for name in self.views}, self.views)


if __name__ == "__main__":
    unittest.main()
