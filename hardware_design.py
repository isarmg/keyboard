"""Atelier65 PCB-to-enclosure interface. Dimensions are in millimetres.

KiCad X increases to the right and Y towards the front. In the assembly,
X is unchanged, Y increases towards the connector and Z=0 is the base exterior.
"""
import csv
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PIN_MAP = ROOT / "PCB/key-pin-map.csv"
FRONT_LAYOUT = ROOT / "LAYOUT/Atelier65-Grid190-70-Front.svg"
KEY_COUNT = 70
CASE_Y_DATUM = 100.0
BOARD_THICKNESS = 0.80
BASE_TOP = 1.50
BASE_RECESS_Z = 1.70
STOCK_TOP = 7.30


def below_plate(depth):
    """Convert a switch-plate depth to its finished case Z datum, in mm."""
    return round(STOCK_TOP - depth, 4)


# The upper, board, straddle connector and switch stack register on the plate.
# The 1.50 mm base and its exterior countersinks register on the outside bottom.
PCB_SEAT_Z = below_plate(5.20)
BOARD_TOP_Z = round(PCB_SEAT_Z + BOARD_THICKNESS, 4)
PCB_POCKET_Z = below_plate(3.50)
CLIP_SEAT_Z = below_plate(1.20)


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
class BaseReliefs:
    depth: float = .45
    floor_radius: float = .20
    post_diameter: float = 6.50
    solder_diameter: float = 3.40
    finished_solder_height: float = .50
    film_thickness: float = .10
    board_deflection: float = .20
    board_thickness_error: float = .05
    seat_error: float = .03
    floor_machining_error: float = .03
    installed_base_flush_error: float = .03

    @property
    def floor_z(self):
        return round(BASE_TOP - self.depth, 4)


BASE_RELIEFS = BaseReliefs()


@dataclass(frozen=True)
class USBInterface:
    mpn: str = "TCR31-16121602-01"
    step_filename: str = "KRCONN-TCR31-16121602-01.step"
    manufacturer_source: str = "KRCONN TCR31-16121602-01, Rev. B, section A-A and recommended PCB layout"
    x: float = 135.50
    outer_y: float = 98.50
    mount_standoff: float = 0.0
    center_z: float = BOARD_TOP_Z
    tongue_setback: float = 1.75
    tongue_to_shroud: float = 2.45
    tongue_to_stop: float = 4.45
    opening_width: float = 8.38
    opening_height: float = 2.58
    opening_radius: float = 1.00
    guide_depth: float = 3.40
    receiver_width: float = 9.92
    receiver_height: float = 4.30
    receiver_radius: float = 1.10
    receiver_center_z: float = round(BOARD_TOP_Z + .11, 4)
    shell_gauge_center_z: float = round(BOARD_TOP_Z + .15, 4)
    machined_profile_tolerance: float = .03
    gauge_source: str = "Project maximum barrel gauge. Measured installed roof-to-switch clearance is qualified independently."
    maximum_shell_width: float = 9.72
    maximum_shell_height: float = 3.64
    minimum_gauge_radius: float = 1.12
    nominal_shell_width: float = 9.54
    nominal_shell_height: float = 3.46
    mouth_width: float = 8.94
    side_clearance: float = .50
    root_clearance: float = .30
    root_shoulder_clearance: float = .15
    slot_root_y: float = 90.10
    neck_radius: float = .30
    board_edge_y: float = 94.80
    inner_y: float = 93.75
    board_wall_y: float = 95.10
    base_edge_y: float = 93.65
    rear_shelf_z: float = 1.57
    bottom_pocket_floor_z: float = .85
    bottom_pocket_plan_radius: float = .45
    bottom_pocket_floor_radius: float = .20
    minimum_paired_switch_gap: float = .27
    paired_measurement_uncertainty: float = .02

    @property
    def bottom_pocket(self):
        """X is relative to the port axis; Y is in the assembly frame."""
        half = ((5.60,88.35), (5.60,89.30), (7.30,91.50), (7.30,94.85))
        return tuple((self.x+x,y) for x,y in half) + tuple((self.x-x,y) for x,y in reversed(half))

    @property
    def guide_end_y(self):
        return round(self.outer_y - self.guide_depth, 4)

    @property
    def tongue_y(self):
        return round(self.outer_y - self.tongue_setback, 4)

    @property
    def shroud_y(self):
        return round(self.tongue_y - self.tongue_to_shroud, 4)

    @property
    def stop_y(self):
        return round(self.tongue_y - self.tongue_to_stop, 4)

    @property
    def slot_width(self):
        return round(self.mouth_width + 2 * self.side_clearance, 4)



@dataclass(frozen=True)
class IndicatorInterface:
    x: float = 21.50
    y: float = 59.50
    bore_diameter: float = 2.00
    counterbore_diameter: float = 2.60
    ceiling_z: float = below_plate(2.20)


@dataclass(frozen=True)
class ControllerPocket:
    switches: tuple = ("SW7", "SW8", "SW21", "SW22")
    radius: float = 5.00
    ceiling_z: float = below_plate(1.55)

    @property
    def inspection_z(self):
        """Cut below the pocket roof and above the adjoining rear USB opening."""
        return round((self.ceiling_z + max(PCB_POCKET_Z, USB.center_z + USB.opening_height / 2)) / 2, 4)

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
