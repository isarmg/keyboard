"""Regression cases for independent electrical reconstruction of the published Gerbers."""
from pathlib import Path
import re
import unittest
from zipfile import ZipFile

from cam_connectivity import connectivity
from design_population import NC_FILE, nc_order
from inspect_cam import ipc_records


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

    def bridge(self, left, right):
        gerber = self.package.read(self.top).decode()
        self.assertNotIn("%ADD999", gerber)
        gerber = gerber.replace("G04 APERTURE END LIST*", "%ADD999C,0.100000*%\nG04 APERTURE END LIST*")
        gerber = gerber.replace("M02*", f"%TD*%\n%LPD*%\nG01*\nD999*\n{left}D02*\n{right}D01*\nM02*")
        return ModifiedArchive(self.package, self.top, gerber.encode())

    def test_unlabelled_copper_bridge(self):
        with self.assertRaisesRegex(ValueError, r"shorts \[\["):
            connectivity(self.bridge(*self.resistor_pad_centers()), self.ipc)

    def test_bridge_between_two_explicit_no_connects(self):
        nc = nc_order(self.package.read(NC_FILE))
        sites = [site for site in ipc_records(self.ipc) if (site.ref, site.pin) in nc]
        _, left, right = min(((a.x - b.x)**2 + (a.y - b.y)**2, a, b)
                             for i, a in enumerate(sites) for b in sites[i + 1:] if a.ref == b.ref)
        coordinates = [f"X{p.x * 2540}Y{p.y * 2540}" for p in (left, right)]
        with self.assertRaisesRegex(ValueError, r"shorts .*N/C"):
            connectivity(self.bridge(*coordinates), self.ipc)

    def test_floating_usb_guide_shorted_to_ground_land(self):
        # Both plated alignment rings have blank pin numbers and the D-356 label
        # N/C. Their bare-board copper must remain individually isolated.
        sites = list(ipc_records(self.ipc))
        left_guide = min((p for p in sites if p.ref == "J1" and p.pin == "" and p.code == "317"),
                         key=lambda p: p.x)
        left_gnd = min((p for p in sites if p.ref == "J1" and p.net == "GND" and p.code == "327"),
                       key=lambda p: p.x)
        points = [f"X{p.x * 2540}Y{p.y * 2540}" for p in (left_guide, left_gnd)]
        with self.assertRaisesRegex(ValueError, r"shorts .*J1 isolated guide"):
            connectivity(self.bridge(*points), self.ipc)

    def test_swapped_explicit_nc_native_names(self):
        # Keep both real pads, assembly file, IPC locations and all copper.
        # Swapping the NNAME destinations must fail rather than merging a prefix.
        aliases = re.findall(r"^(P  NNAME\S+ )(unconnected-\([^\r\n]+?\)) *$", self.ipc, re.M)
        self.assertGreaterEqual(len(aliases), 2)
        (a, first), (b, second) = aliases[:2]
        changed = self.ipc.replace(a + first, a + second).replace(b + second, b + first)
        with self.assertRaisesRegex(ValueError, "NC identity mismatch"):
            connectivity(self.package, changed)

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
