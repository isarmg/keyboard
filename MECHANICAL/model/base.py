"""Backplate footprint datums and countersunk screw cutters."""
import cadquery as cq

import hardware_design as design

PLATE_LEFT = 3.60
PLATE_RIGHT = 267.40
PLATE_FRONT = 3.60
BORE_DIAMETER = 2.20
COUNTERSINK_DIAMETER = 4.00
COUNTERSINK_DEPTH = (COUNTERSINK_DIAMETER - BORE_DIAMETER) / 2


def mounting_tools(bottom, top):
    tools = []
    shoulder = bottom + COUNTERSINK_DEPTH
    for x, y in design.screw_sites():
        seat = cq.Solid.makeCone(COUNTERSINK_DIAMETER / 2, BORE_DIAMETER / 2,
                                 COUNTERSINK_DEPTH, (x, y, bottom))
        bore = cq.Solid.makeCylinder(BORE_DIAMETER / 2, top - shoulder, (x, y, shoulder))
        tools.append(seat.fuse(bore))
    return tools
