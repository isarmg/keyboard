"""Regression cases for physical PCBA defects with valid placement and IPC positions."""
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import unittest
from zipfile import ZipFile

import pcbnew as pcb
from check_release import csv_rows, member, mounting_seats
from stencil import inspect_stencil
from design_population import switch_population

ROOT = Path(__file__).resolve().parents[1]


class ProcessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (ZipFile(ROOT / "FAB/Atelier65-PCB-fabrication.zip") as fab,
              ZipFile(ROOT / "FAB/Atelier65-PCB-assembly.zip") as assembly):
            cls.copper, cls.mask = member(fab, ".gtl"), member(fab, ".gts")
            cls.bottom, cls.bottom_mask = member(fab, ".gbl"), member(fab, ".gbs")
            cls.paste = member(assembly, ".gtp")
            cls.refs = {r["Ref"] for r in csv_rows(member(assembly, "-pos.csv"))}
            cls.notes = assembly.read("Assembly-notes.txt").decode()
        cls.board = pcb.LoadBoard(str(ROOT / "PCB/Atelier65-F446-1k.kicad_pcb"))

    def stencil(self, paste):
        return inspect_stencil(self.board, paste, self.copper, self.mask, self.refs, self.notes)

    def test_missing_declared_switch(self):
        rows = (ROOT / "PCB/key-pin-map.csv").read_text().splitlines()
        with TemporaryDirectory() as work:
            altered = Path(work) / "keys.csv"
            altered.write_text("\n".join(rows[:-1]) + "\n")
            with self.assertRaisesRegex(ValueError, "Switch population differs from declared key map"):
                switch_population(self.board, altered)

    def test_undersize_bga_aperture(self):
        # Keep every ball, XY, ref and flash. Reduce the D-code's circle without
        # changing the component's placement or its actual PCB copper terminals.
        bga_group, = re.findall(rb"D(\d+)\*\s+%TO.C,U1\*%", self.paste)
        macro, n = re.subn(rb"(%ADD" + bga_group + rb"C,)[\d.]+(\*%)", rb"\g<1>0.240000\2", self.paste)
        self.assertEqual(n, 1)
        with self.assertRaisesRegex(ValueError, r"Stencil area ratio .*U1\."):
            self.stencil(macro)

    def test_omitted_lands_on_fitted_component(self):
        gap, n = re.subn(rb"%TO.C,R9\*%.*?%TD\*%", b"", self.paste, flags=re.S)
        self.assertEqual(n, 1)
        with self.assertRaisesRegex(ValueError, r"Stencil versus fitted copper land.*R9"):
            self.stencil(gap)

    def test_copper_under_bottom_metal_seat(self):
        # Add one masked copper island 1.5 mm from H1; no IPC terminal moves and
        # the island stays clear of the hole but is underneath the aluminum boss.
        center = self.board.FindFootprintByReference("H1").GetPosition()
        copper = self.bottom.replace(b"G04 APERTURE END LIST*", b"%ADD999C,0.200000*%\nG04 APERTURE END LIST*")
        flash = f"%TD*%\n%LPD*%\nD999*\nX{center.x + 1500000}Y{-center.y}D03*\nM02*".encode()
        with self.assertRaisesRegex(ValueError, "Bottom copper enters the mounting seat at H1"):
            mounting_seats(self.board, copper.replace(b"M02*", flash), self.bottom_mask)


if __name__ == "__main__":
    unittest.main()
