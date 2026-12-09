"""Focused regression checks for the order exporter; full acceptance uses the native design."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from zipfile import ZipFile

import release


class OrderTests(unittest.TestCase):
    def test_input_change_changes_archive_but_clocks_do_not(self):
        with TemporaryDirectory() as temp:
            temp = Path(temp)
            src = temp / "fab"
            src.mkdir()
            out = temp / "board.zip"
            cu = src / "board.gtl"
            def export(date, stroke):
                cu.write_text("%TF.CreationDate," + date + "*%\n%TF.FileFunction,Copper,L1,Top*%\n" + stroke + "\n")
                release.write_order(out, src)
                return out.read_bytes()
            original = export("2026-12-01", "X20Y30D01*")
            self.assertEqual(original, export("2026-12-30", "X20Y30D01*"))
            self.assertNotEqual(original, export("2026-12-30", "X20Y31D01*"))
            with ZipFile(out) as archive:
                self.assertIn(b"X20Y31D01*", archive.read(cu.name))

    def test_purchasing_assigns_biases_to_the_actual_component_family(self):
        parts = [SimpleNamespace(GetReference=lambda r=r: r, IsDNP=lambda: False, IsExcludedFromBOM=lambda: False)
                 for r in ("R7", "R9", "R169", "R133", "LED1")]
        board = SimpleNamespace(GetFootprints=lambda: parts)
        with TemporaryDirectory() as temp:
            output = Path(temp) / "buy.csv"
            release.parts_file(board, release.SHARED / "sources/purchasing.csv", output)
            with output.open() as src:
                parts = {r.strip(): (p["MPN"], p["Board value"]) for p in csv.DictReader(src)
                         for r in p["Designators"].split(",")}
        self.assertEqual(parts["R7"], ("RC0402FR-0710KL", "10k"))
        self.assertEqual(parts["R169"], ("RC0402FR-072K2L", "2.2k"))
        self.assertEqual(parts["R133"], ("RC0402FR-072K7L", "2.7k"))
        self.assertEqual(parts["LED1"][0], "LTST-C190KFKT")
        self.assertEqual(parts["R9"][0], "RC0603FR-071KL")

    def test_excerpt_ground_land_uses_the_original_switch_purchase(self):
        parts = [SimpleNamespace(GetReference=lambda r=r: r, IsDNP=lambda: False, IsExcludedFromBOM=lambda: False)
                 for r in ("SW20", "SW6")]
        with TemporaryDirectory() as temp:
            output = Path(temp) / "buy.csv"
            release.parts_file(SimpleNamespace(GetFootprints=lambda: parts),
                               release.SHARED / "sources/purchasing.csv", output)
            with output.open() as stream:
                row, = csv.DictReader(stream)
        family = "Atelier:SW_Kailh_PG1353_DeepSea_Mini_Islet_Soldered"
        self.assertEqual(row["Designators"], "SW6, SW20")
        self.assertEqual(row["MPN"], "CPG1353S01D01-07")
        self.assertEqual(row["Footprints"], f"{family}|{family}_Edge")

    def test_missing_caps_circuit_is_not_release_ready(self):
        with self.assertRaisesRegex(ValueError, "absent U1"):
            release.final_topology(SimpleNamespace(FindFootprintByReference=lambda ref: None))


if __name__ == "__main__":
    unittest.main()
