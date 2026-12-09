"""Atelier65 PCB-to-enclosure interface. Dimensions are in millimetres.

KiCad X increases to the right and Y towards the front. In the assembly,
X is unchanged, Y increases towards the connector and Z=0 is the base exterior.
"""
import csv
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PIN_MAP = ROOT / "PCB/key-pin-map.csv"
FRONT_LAYOUT = ROOT / "LAYOUT/Atelier65-Grid190-68-Front.svg"
CASE_Y_DATUM = 100.0
BOARD_THICKNESS = 0.80
BASE_TOP = 1.50
PCB_SEAT_Z = 3.30
PCB_POCKET_Z = 4.20
CLIP_SEAT_Z = 6.50
STOCK_TOP = 7.70


@dataclass(frozen=True)
class SwitchInterface:
    opening: float = 14.20
    corner_radius: float = 1.00
    clip_relief: float = 0.50
    shoulder_radius: float = 0.50
    # KHA-PG1353S-001: overall span of the two moulded plate lugs on one face.
    plate_lug_span: float = 6.50
    plate_lug_width: float = 2.00
    clip_land_length: float = 7.50

    @property
    def plateau_half_length(self):
        return self.clip_land_length / 2


@dataclass(frozen=True)
class USBInterface:
    mpn: str = "HK-TYCF-J7C-0165B"
    x: float = 135.50
    outer_y: float = 98.50
    inner_y: float = 95.10
    center_z: float = 3.70
    opening_width: float = 9.26
    opening_height: float = 3.46
    # Incoming 9.01 x 3.21 R1.40 maximum shell plus 0.125 normal clearance.
    # Round 1.525 down to the drawing resolution while retaining the four flat limits.
    opening_radius: float = 1.52
    mouth_width: float = 8.96
    side_clearance: float = 0.50
    root_clearance: float = 0.30
    slot_root_y: float = 89.60
    board_edge_y: float = 94.80
    base_edge_y: float = 96.40

    @property
    def slot_width(self):
        return self.mouth_width + 2 * self.side_clearance


@dataclass(frozen=True)
class IndicatorInterface:
    x: float = 21.50
    y: float = 59.50
    bore_diameter: float = 2.00
    counterbore_diameter: float = 2.60
    ceiling_z: float = 5.50


@dataclass(frozen=True)
class StabilizerInterface:
    """Both space-bar guides share this keyed opening above the wire channel."""
    centers_x: tuple = (87.95, 126.05)
    center_y: float = 12.00
    guide_width: float = 6.00
    guide_length: float = 12.50
    tongue_width: float = 1.70
    tongue_extension: float = 1.10
    corner_radius: float = 0.20
    guide_bottom_z: float = 5.15
    guide_top_z: float = 6.35
    top_width: float = 6.70
    top_length: float = 15.70
    top_radius: float = 0.40
    lower_width: float = 7.50
    lower_length: float = 14.90
    lower_radius: float = 0.50
    lower_center_y_offset: float = 0.35


@dataclass(frozen=True)
class ControllerPocket:
    switches: tuple = ("SW7", "SW8", "SW21", "SW22")
    radius: float = 5.00
    ceiling_z: float = 6.00

    def bounds(self, pin_map=PIN_MAP):
        """Outer tangent planes of the four switch openings, in assembly XY."""
        centers = {ref: (x, y) for ref, x, y, _ in key_sites(pin_map)}
        xs, ys = zip(*(centers[ref] for ref in self.switches))
        half = SWITCH.opening / 2
        return min(xs) - half, max(xs) + half, min(ys) - half, max(ys) + half


CONTROLLER = ControllerPocket()
SWITCH = SwitchInterface()
USB = USBInterface()
INDICATOR = IndicatorInterface()
STABILIZER = StabilizerInterface()


def pcb_to_case(x, y):
    return x, CASE_Y_DATUM - y


def screw_sites():
    """Nine supported through-holes, listed in the drawing's H1–H9 order."""
    return tuple((x, y) for y in (78.50, 21.50)
                 for x in (21.50, 78.50, 135.50, 192.50, 249.50)
                 if (x, y) != (135.50, 78.50))


def key_sites(pin_map=PIN_MAP):
    """Yield (reference, case X, case Y, clip axis) from the switch schedule."""
    with Path(pin_map).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        axes = None
        if "clip_axis" not in (reader.fieldnames or ()):
            # Older electrical pin maps recorded position but omitted clip orientation.
            if Path(pin_map).resolve() == PIN_MAP.resolve():
                raise ValueError(f"{PIN_MAP} is missing clip_axis")
            axes = {ref: axis for ref, _, _, axis in key_sites()}
        for row in reader:
            ref = row["switch"]
            axis = axes[ref] if axes is not None else row["clip_axis"]
            if axis not in ("X", "Y"):
                raise ValueError(f"{ref}: expected clip_axis X or Y, got {axis!r}")
            x, y = pcb_to_case(float(row["native_x_mm"]), float(row["native_y_mm"]))
            yield ref, x, y, axis
