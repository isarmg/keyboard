"""Machine the Atelier65 bottom housing from its plate outline and mounting datums."""
import cadquery as cq

import hardware_design as design
from .base_corner import KNOTS, POLES
from .perimeter import corner_wire


PLATE_LEFT = 3.60
PLATE_RIGHT = 267.40
PLATE_FRONT = 3.60
BOSS_DIAMETER = 3.70
BORE_DIAMETER = 1.90
COUNTERSINK_DIAMETER = 3.15
# A 90-degree countersink gains one radius per mm of depth.
COUNTERSINK_DEPTH = (COUNTERSINK_DIAMETER - BORE_DIAMETER) / 2


def build_base():
    """Return the finished single solid in the common case coordinate system."""
    outline = corner_wire(PLATE_LEFT, PLATE_RIGHT, PLATE_FRONT, design.USB.base_edge_y,
                          POLES, KNOTS)
    stock = cq.Solid.extrudeLinear(outline, [], cq.Vector(0, 0, design.PCB_SEAT_Z))
    bosses = []
    holes = []
    for x, y in design.screw_sites():
        bosses.append(cq.Solid.makeCylinder(BOSS_DIAMETER / 2, design.PCB_SEAT_Z - design.BASE_TOP,
                                            cq.Vector(x, y, design.BASE_TOP)))
        seat = cq.Solid.makeCone(COUNTERSINK_DIAMETER / 2, BORE_DIAMETER / 2, COUNTERSINK_DEPTH,
                                 cq.Vector(x, y, 0))
        bore = cq.Solid.makeCylinder(BORE_DIAMETER / 2, design.PCB_SEAT_Z - COUNTERSINK_DEPTH,
                                     cq.Vector(x, y, COUNTERSINK_DEPTH))
        holes.append(seat.fuse(bore))
    # Face the inside down to the plate datum, leaving the nine integral boss islands.
    face_allowance = cq.Solid.extrudeLinear(
        outline, [], cq.Vector(0, 0, design.PCB_SEAT_Z - design.BASE_TOP)
    ).translate((0, 0, design.BASE_TOP))
    facing = face_allowance.cut(*bosses)
    return stock.cut(facing, *holes).clean().Solids()[0]
