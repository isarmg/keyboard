"""Regression cases for independent electrical reconstruction of the published Gerbers."""
from pathlib import Path
import re
import unittest
from zipfile import ZipFile

from cam_connectivity import connectivity


class ModifiedArchive:
    """Read a production ZIP with one changed Gerber held in memory."""
    def __init__(self, archive, name, content):
        self.archive, self.name, self.content = archive, name, content

    def namelist(self):
        return self.archive.namelist()

    def read(self, name):
        return self.content if name == self.name else self.archive.read(name)


class ReleaseCopperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = ZipFile(Path(__file__).with_name("Atelier65-PCB-fabrication.zip"))
        cls.addClassCleanup(cls.package.close)
        cls.ipc = cls.package.read("Atelier65-IPC-D-356.d356").decode()
        cls.top, = (n for n in cls.package.namelist() if n.endswith(".gtl"))
        cls.mask, = (n for n in cls.package.namelist() if n.endswith(".gts"))

    def resistor_pad_centers(self):
        mask = self.package.read(self.mask).decode()
        group = mask.split("%TO.C,R9*%", 1)[1].split("%TD*%", 1)[0]
        points = re.findall(r"(X-?\d+Y-?\d+)D03\*", group)
        self.assertEqual(len(points), 2)
        return points

    def test_open_trace_with_netlist_untouched(self):
        # Drop only KEY_01 top routing. Its pads, vias, Gerber net attributes,
        # drill files, stackup and IPC references still describe the same net.
        result = []
        net = None
        for line in self.package.read(self.top).decode().splitlines():
            if line.startswith("%TO.N,"):
                net = line[6:-2]
            elif line.startswith("%TD"):
                net = None
            if net == "KEY_01" and line.endswith("D01*"):
                line = line.removesuffix("D01*") + "D02*"
            result.append(line)
        changed = ModifiedArchive(self.package, self.top, "\n".join(result).encode())
        with self.assertRaisesRegex(ValueError, "open nets.*KEY_01"):
            connectivity(changed, self.ipc)

    def test_unlabelled_copper_bridge(self):
        # The bridge has no net attribute: labels alone cannot flag this short.
        left, right = self.resistor_pad_centers()
        gerber = self.package.read(self.top).decode()
        self.assertNotIn("%ADD999", gerber)
        gerber = gerber.replace("G04 APERTURE END LIST*", "%ADD999C,0.100000*%\nG04 APERTURE END LIST*")
        gerber = gerber.replace("M02*", f"%TD*%\n%LPD*%\nG01*\nD999*\n{left}D02*\n{right}D01*\nM02*")
        with self.assertRaisesRegex(ValueError, r"shorts \[\["):
            connectivity(ModifiedArchive(self.package, self.top, gerber.encode()), self.ipc)

    def test_missing_soldermask_window(self):
        pad, _ = self.resistor_pad_centers()
        gerber = self.package.read(self.mask)
        flash = (pad + "D03*").encode()
        self.assertEqual(gerber.count(flash), 1)
        changed = ModifiedArchive(self.package, self.mask, gerber.replace(flash, b""))
        with self.assertRaisesRegex(ValueError, r"Mask blocks solderable terminal R9\."):
            connectivity(changed, self.ipc)


if __name__ == "__main__":
    unittest.main()
