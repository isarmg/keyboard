"""Native 7.00 mm review housing, in the common PCB coordinate system."""
import math

import cadquery as cq
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain

import hardware_design as design
from .base import PLATE_FRONT, PLATE_LEFT, PLATE_RIGHT, mounting_tools
from .base_corner import KNOTS, POLES
from .perimeter import corner_wire
from .upper import EXTERIOR, PLATE_SEAT, build_upper, rounded_block
from . import upper_corners as corners


BOTTOM_Z = .30
MATING_Z = 1.80
BASE_POCKET_SIDE = design.SWITCH.opening
BASE_POCKET_RADIUS = design.SWITCH.corner_radius
BASE_POCKET_DEPTH = design.BASE_RELIEFS.depth
USB_RELIEF_RADIUS = .50
USB_WALL = 2.
SOLDER_SIDE_RELIEF_RADIUS = 1.95


def rect(bounds, z0, z1):
    xmin, xmax, ymin, ymax = bounds
    return cq.Solid.makeBox(xmax - xmin, ymax - ymin, z1 - z0, (xmin, ymin, z0))


def usb_relief_tools():
    """One USB pocket with the two specified local edge blends."""
    port = design.USB
    r = USB_RELIEF_RADIUS
    left, right = port.x - port.opening_width / 2, port.x + port.opening_width / 2
    back = port.outer_y - USB_WALL
    wall = port.board_wall_y
    z = MATING_Z
    ceiling = design.CONTROLLER.ceiling_z
    duration = ceiling - z
    pocket = rounded_block((left - r, right + r, wall - .60, back), r, z, ceiling)

    # Small quarter-round at the plain wall to the left of the pocket.
    x, y = left - r, wall
    q = r / math.sqrt(2)
    edge = (cq.Workplane("XY", origin=(0, 0, z)).moveTo(x - r, y)
            .lineTo(x, y).lineTo(x, y + r)
            .threePointArc((x - r + q, y + r - q), (x - r, y))
            .close().extrude(duration).val())

    # On the other side the existing switch-clip relief is already 0.50 mm deep.
    # Join it to the pocket with two tangent arcs rather than a narrow sliver.
    shallow = wall + design.SWITCH.clip_relief
    cy = shallow + r
    inner_y = back - r
    cx = right + math.sqrt((2 * r) ** 2 - (cy - inner_y) ** 2)
    joint = ((right + cx) / 2, (inner_y + cy) / 2)
    a = math.atan2(joint[1] - inner_y, joint[0] - right)

    def at(x0, y0, angle):
        return x0 + r * math.cos(angle), y0 + r * math.sin(angle)

    switch_x, = (x for ref, x, _, _ in design.key_sites() if ref == "SW8")
    end = switch_x - design.SWITCH.plateau_half_length + .01
    blend = (cq.Workplane("XY", origin=(0, 0, z)).moveTo(right, wall - .10)
             .lineTo(right, back)
             .threePointArc(at(right, inner_y, (math.pi / 2 + a) / 2), joint)
             .threePointArc(at(cx, cy, (a - 1.5 * math.pi) / 2), (cx, shallow))
             .lineTo(end, shallow).lineTo(end, wall - .10).close().extrude(duration).val())
    return pocket, edge, blend


def build_review_upper():
    raw = build_upper()
    xmin, xmax, ymin, ymax = EXTERIOR
    trim = rect((xmin - 1, xmax + 1, ymin - 1, ymax + 1), -1, BOTTOM_Z)
    seat = corner_wire(*PLATE_SEAT,
                       corners.PLATE_SEAT_POLES, corners.PLATE_SEAT_KNOTS,
                       corners.PLATE_SEAT_DEGREE, corners.PLATE_SEAT_MULTIPLICITIES)
    recess = cq.Solid.extrudeLinear(seat, [], (0, 0, MATING_Z))
    body = raw.cut(trim, recess, *usb_relief_tools())
    # Merge coplanar faces without joining the clamped perimeter splines.
    merge = ShapeUpgrade_UnifySameDomain(body.wrapped, False, True, False)
    merge.AllowInternalEdges(False)
    merge.Build()
    solid, = cq.Shape.cast(merge.Shape()).Solids()
    return solid


def pocket_centres():
    """Use the actual positioning plate grid; all reliefs are identical."""
    centres = {(x, y) for _, x, y, _ in design.key_sites()}
    if len(centres) != design.KEY_COUNT:
        raise ValueError("Backplate pockets must match the switch schedule")
    return sorted(centres)


def solder_side_tools(board_path=None):
    """Same-depth circular relief at each switch pin 2, by native PCB position."""
    import pcbnew
    import re

    if board_path is None:
        board_path = design.ROOT / "PCB/Atelier65-G0B1-70key.kicad_pcb"
    board = pcbnew.LoadBoard(str(board_path))
    floor = MATING_Z - BASE_POCKET_DEPTH
    sites = []
    for footprint in board.GetFootprints():
        if not re.fullmatch(r"SW[0-9]+", footprint.GetReference()):
            continue
        pad, = [p for p in footprint.Pads() if p.GetNumber() == "2"
                and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
        sx, sy = design.pcb_to_case(*(pcbnew.ToMM(v) for v in footprint.GetPosition()))
        x, y = design.pcb_to_case(*(pcbnew.ToMM(v) for v in pad.GetPosition()))
        if abs(max(abs(x-sx), abs(y-sy)) - 5.90) > 1e-5:
            raise ValueError(f"Unexpected pin 2 position at {footprint.GetReference()}")
        sites.append((x, y))
    if len(sites) not in (16, design.KEY_COUNT) or len(sites) != len(set(sites)):
        raise ValueError("Unexpected number of unique switch solder sites")
    return [cq.Solid.makeCylinder(SOLDER_SIDE_RELIEF_RADIUS, BASE_POCKET_DEPTH + .05, (x, y, floor))
            for x, y in sorted(sites)]


def build_review_base():
    profile = corner_wire(PLATE_LEFT, PLATE_RIGHT, PLATE_FRONT, design.USB.base_edge_y, POLES, KNOTS)
    stock = cq.Solid.extrudeLinear(profile, [], (0, 0, MATING_Z - BOTTOM_Z)).translate((0, 0, BOTTOM_Z))
    floor = MATING_Z - BASE_POCKET_DEPTH
    half = BASE_POCKET_SIDE / 2
    pocket = rounded_block((-half, half, -half, half), BASE_POCKET_RADIUS, floor, MATING_Z + .1)
    cuts = [pocket.translate((x, y, 0)) for x, y in pocket_centres()]
    solid, = stock.cut(*mounting_tools(BOTTOM_Z, MATING_Z), *cuts, *solder_side_tools()).clean().Solids()
    return solid

