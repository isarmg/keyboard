"""Regression cases for physical PCBA defects with valid placement and IPC positions."""
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import unittest
from zipfile import ZipFile

import ezdxf
import pcbnew as pcb
from check_release import SEAT_LAYERS, csv_rows, member, mounting_seats, assembly_data, insulation
from inspect_cam import drills
from cam_connectivity import holes
from stencil import inspect_stencil
from design_population import switch_population

ROOT = Path(__file__).resolve().parents[1]


class PlatedSlotTests(unittest.TestCase):
    """The two ends of a connector anchor must survive the actual drill export."""
    def setUp(self):
        self.board = pcb.BOARD()
        self.board.SetCopperLayerCount(4)
        connector = pcb.FOOTPRINT(self.board)
        connector.SetReference("J1")
        self.board.Add(connector)
        anchor = pcb.PAD(connector)
        anchor.SetAttribute(pcb.PAD_ATTRIB_PTH)
        anchor.SetShape(pcb.PAD_SHAPE_OVAL)
        anchor.SetDrillShape(pcb.PAD_DRILL_SHAPE_OBLONG)
        anchor.SetDrillSize(pcb.VECTOR2I(pcb.FromMM(1.4), pcb.FromMM(.6)))
        anchor.SetPosition(pcb.VECTOR2I(pcb.FromMM(10), pcb.FromMM(20)))
        connector.Add(anchor)

    def package(self, route):
        output = BytesIO()
        content = ("M48\n; #@! TF.FileFunction,Plated,1,4,PTH\nFMAT,2\nMETRIC\n"
                   "T1C0.600\n%\nG90\nG05\nT1\n" + route + "\nG05\nM30\n")
        with ZipFile(output, "w") as archive:
            archive.writestr("anchors-PTH.drl", content)
        return ZipFile(output)

    def test_plated_slot_cutter_and_endpoints(self):
        with self.package("G00X9.6Y-20.0\nM15\nG01X10.4Y-20.0\nM16") as archive:
            self.assertEqual(drills(self.board, archive)["routed_slots"], 1)
            [(center, bore, span, plated)] = holes(archive)
            self.assertEqual((center.x, center.y), (10., -20.))
            self.assertEqual(tuple(span), (1, 2, 3, 4))
            self.assertTrue(plated)
            for actual, expected in zip(bore.bounds, (9.3, -20.3, 10.7, -19.7)):
                self.assertAlmostEqual(actual, expected, places=3)

    def test_wrong_anchor_shape_at_correct_center(self):
        routes = ("X10.0Y-20.0", "G00X10.0Y-19.6\nM15\nG01X10.0Y-20.4\nM16")
        for route in routes:
            with self.subTest(route=route), self.package(route) as archive:
                with self.assertRaisesRegex(ValueError, "Missing or ambiguous drill/slot"):
                    drills(self.board, archive)


class ProcessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (ZipFile(ROOT / "FAB/Atelier65-PCB-fabrication.zip") as fab,
              ZipFile(ROOT / "FAB/Atelier65-PCB-assembly.zip") as assembly):
            cls.seat_layers = {k: member(fab, v) for k, v in SEAT_LAYERS.items()}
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

    def test_missing_one_usb_data_aperture(self):
        pos = self.board.FindFootprintByReference("J1").FindPadByNumber("A6").GetPosition()
        flash = f"X{pos.x}Y{-pos.y}D03*".encode()
        self.assertEqual(self.paste.count(flash), 1)
        with self.assertRaisesRegex(ValueError, "Stencil versus fitted copper land.*J1"):
            self.stencil(self.paste.replace(flash, b""))

    def test_usb_placement_uses_roof_instead_of_mouth(self):
        with (ZipFile(ROOT / "FAB/Atelier65-PCB-assembly.zip") as order,
              ZipFile(BytesIO(), "w") as changed):
            for name in order.namelist():
                data = order.read(name)
                if name.endswith("-pos.csv"):
                    rows = csv_rows(data)
                    connector, = (row for row in rows if row["Ref"] == "J1")
                    origin = self.board.FindFootprintByReference("J1").GetPosition()
                    connector["PosX"] = f"{pcb.ToMM(origin.x):.6f}"
                    connector["PosY"] = f"{-pcb.ToMM(origin.y):.6f}"
                    stream = StringIO()
                    writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
                    writer.writeheader()
                    writer.writerows(rows)
                    data = stream.getvalue().encode()
                changed.writestr(name, data)
            with self.assertRaisesRegex(ValueError, "Position or angle of J1"):
                assembly_data(self.board, changed, ROOT / "FAB/sources/purchasing.csv")

    def test_missing_film_window_even_with_matching_new_hashes(self):
        # A missing cutter contour can be packaged with internally consistent
        # hashes. Independently check that the actual sheet still has every hole.
        review = ROOT / "MECHANICAL/review"
        source = "Atelier65-insulation-front.dxf"
        manifest = json.loads((ROOT / "FAB/verification.json").read_bytes())
        report = json.loads((review / "insulation-check.json").read_bytes())
        with TemporaryDirectory() as temp, ZipFile(BytesIO(), "w") as bundle:
            work = Path(temp)
            document = ezdxf.readfile(review / source)
            model = document.modelspace()
            windows = list(model.query('LWPOLYLINE[layer=="CUT"]'))
            model.delete_entity(windows[-1])
            document.saveas(work / source)
            data = (work / source).read_bytes()
            digest = sha256(data).hexdigest()
            bundle.writestr(source, data)
            manifest["insulation_patterns_sha256"][source] = digest
            report["sides"]["Top"]["dxf_sha256"] = digest
            (work / "insulation-check.json").write_text(json.dumps(report))
            with self.assertRaisesRegex(ValueError, "film contour count"):
                insulation(bundle, manifest, work, report["board_sha256"])

    def test_copper_under_bottom_metal_seat(self):
        # Add one masked copper island 1.5 mm from H1; no IPC terminal moves and
        # the island stays clear of the hole but is underneath the aluminum boss.
        center = self.board.FindFootprintByReference("H1").GetPosition()
        copper = self.bottom.replace(b"G04 APERTURE END LIST*", b"%ADD999C,0.200000*%\nG04 APERTURE END LIST*")
        flash = f"%TD*%\n%LPD*%\nD999*\nX{center.x + 1500000}Y{-center.y}D03*\nM02*".encode()
        with self.assertRaisesRegex(ValueError, r"B\.Cu copper enters the mounting seat at H1"):
            mounting_seats(self.board, {**self.seat_layers, "B.Cu": copper.replace(b"M02*", flash)})


if __name__ == "__main__":
    unittest.main()
