"""Machine the upper housing from an exterior blank in the assembly's millimetre frame."""
import math

import cadquery as cq
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain

import hardware_design as design
from . import upper_corners as corners
from .perimeter import corner_wire


# XY bounds of each horizontal machining feature.
EXTERIOR = (1.50, 269.50, 1.50, 98.50)
PLATE_SEAT = (3.50, 267.50, 3.50, design.USB.inner_y)
BOARD_CAVITY = (4.90, 266.10, 4.90, 95.10)
BOARD_CAVITY_RADIUS = 1.00

CLAMP_DIAMETER = 3.60
CLAMP_BORE = 2.00
PILOT_DIAMETER = 1.25
PILOT_DEPTH = 2.85
PILOT_FLOOR_Z = round(design.PCB_POCKET_Z + PILOT_DEPTH, 4)


def rounded_block(bounds, radius, bottom, top):
    xmin, xmax, ymin, ymax = bounds
    block = cq.Solid.makeBox(xmax - xmin, ymax - ymin, top - bottom, (xmin, ymin, bottom))
    return cq.Workplane(obj=block).edges('|Z').fillet(radius).val()


def snap_relief():
    """One complete snap strip. The two ends each have two tangent, reversed arcs."""
    switch = design.SWITCH
    radius = switch.shoulder_radius
    depth = switch.clip_relief
    # Each circular arc accounts for half the radial change between the two parallels.
    angle = math.acos(1 - depth / (2 * radius))
    run = radius * math.sin(angle)
    plateau = switch.plateau_half_length
    wall = switch.opening / 2
    outer = wall + depth
    finish = plateau + 2 * run
    first_mid = (plateau + radius * math.sin(angle / 2), outer - radius * (1 - math.cos(angle / 2)))
    last_mid = (finish - radius * math.sin(angle / 2), wall + radius * (1 - math.cos(angle / 2)))
    joint = (plateau + run, wall + depth / 2)

    def reflect(p):
        return -p[0], p[1]

    sketch = (cq.Workplane('XY', origin=(0, 0, design.BASE_RECESS_Z))
              .moveTo(-finish, wall).threePointArc(reflect(last_mid), reflect(joint))
              .threePointArc(reflect(first_mid), (-plateau, outer))
              .lineTo(plateau, outer).threePointArc(first_mid, joint)
              .threePointArc(last_mid, (finish, wall)).close())
    return sketch.extrude(design.CLIP_SEAT_Z - design.BASE_RECESS_Z).val()


def switch_tools():
    half = design.SWITCH.opening / 2
    main = rounded_block((-half, half, -half, half), design.SWITCH.corner_radius,
                         design.BASE_RECESS_Z, design.STOCK_TOP)
    strip = snap_relief()
    template = main.fuse(strip, strip.rotate((0, 0, 0), (0, 0, 1), 180)).clean()
    turned = template.rotate((0, 0, 0), (0, 0, 1), 90)
    sites = list(design.key_sites())
    if len({ref for ref, _, _, _ in sites}) != design.KEY_COUNT or len(sites) != design.KEY_COUNT:
        raise ValueError(f'Expected {design.KEY_COUNT} unique switch sites')
    return [(turned if axis == 'X' else template).translate((x, y, 0))
            for _, x, y, axis in sites]


def build_upper():
    """Return a single upper-case solid, including screw pilots and the transverse USB port."""
    outline = corner_wire(*EXTERIOR, corners.EXTERIOR_POLES, corners.EXTERIOR_KNOTS,
                          corners.EXTERIOR_DEGREE, corners.EXTERIOR_MULTIPLICITIES)
    stock = cq.Solid.extrudeLinear(outline, [], (0, 0, design.STOCK_TOP))
    seat = corner_wire(*PLATE_SEAT, corners.PLATE_SEAT_POLES, corners.PLATE_SEAT_KNOTS,
                       corners.PLATE_SEAT_DEGREE, corners.PLATE_SEAT_MULTIPLICITIES)
    plate_recess = cq.Solid.extrudeLinear(seat, [], (0, 0, design.BASE_RECESS_Z))
    board_room = rounded_block(BOARD_CAVITY, BOARD_CAVITY_RADIUS, design.BASE_RECESS_Z, design.PCB_POCKET_Z)
    # Leave a concentric annular bearing above each NPTH. The clearance bore
    # below the threaded mouth passes the screw without changing its engagement.
    clamp_height = design.PCB_POCKET_Z - design.BOARD_TOP_Z
    rings = []
    for x, y in design.screw_sites():
        start = (x, y, design.BOARD_TOP_Z)
        outer = cq.Solid.makeCylinder(CLAMP_DIAMETER / 2, clamp_height, start)
        bore = cq.Solid.makeCylinder(CLAMP_BORE / 2, clamp_height, start)
        rings.append(outer.cut(bore))
    # A continuous lower rear wall carries the bottom of the shell without
    # projecting into the PCB plane. Its top is below the tilted board path.
    # Run the long shelf into the existing corner tangencies at each end.
    # This keeps all four R1 wall faces continuous through their full height.
    uy = design.USB.inner_y
    by = design.USB.board_wall_y
    rear_profile = (cq.Workplane('XY').moveTo(5.90,by)
                  .bezier([(7.15,by),(8.20,uy),(9.45,uy)], includeCurrent=True)
                  .lineTo(261.55,uy)
                  .bezier([(262.80,uy),(263.85,by),(265.10,by)], includeCurrent=True)
                  .lineTo(265.10,EXTERIOR[3]+1).lineTo(5.90,EXTERIOR[3]+1).close().val())
    rear_floor = cq.Solid.extrudeLinear(rear_profile, [], (0,0,design.USB.rear_shelf_z))
    # The low board carries adhesive film underneath. Face the shelf where the
    # routed board can pass over it, while preserving the exterior and its corners.
    face_depth = design.BASE_RECESS_Z - design.USB.rear_shelf_z
    # Overlap the already-open base recess across its front edge. A cut
    # merely tangent to that rim would create a thin remnant at either end.
    skim = cq.Solid.makeBox(259.20, 12., face_depth+.001, (5.90, 84., design.USB.rear_shelf_z))
    skim = skim.intersect(rounded_block(BOARD_CAVITY, BOARD_CAVITY_RADIUS, design.USB.rear_shelf_z, design.BASE_RECESS_Z+.001))
    # Fade the depth to zero along with the shelf's plan width at each corner.
    # Without this ramp, two opposing vertical walls terminate in a knife edge.
    hi, lo = design.BASE_RECESS_Z+.001, design.USB.rear_shelf_z
    ramps = (cq.Workplane('XZ',origin=(0,99,0)).moveTo(5.90,hi)
             .bezier([(7.08,hi),(8.27,lo),(9.45,lo)],includeCurrent=True)
             .lineTo(261.55,lo)
             .bezier([(262.73,lo),(263.92,hi),(265.10,hi)],includeCurrent=True)
             .lineTo(265.10,hi+.10).lineTo(5.90,hi+.10).close().extrude(12).val())
    skim = skim.intersect(ramps)
    board_room = board_room.cut(*rings, rear_floor)
    usb = design.USB
    # The rectangular cut follows the bounding box of these four square apertures.
    # Its tangent R5 corners lie within the openings. Only a symmetric cross is
    # visible between the two rows and columns of key seats.
    controller = rounded_block(design.CONTROLLER.bounds(), design.CONTROLLER.radius,
                               design.PCB_POCKET_Z, design.CONTROLLER.ceiling_z)

    lamp = design.INDICATOR
    counterbore = cq.Solid.makeCylinder(lamp.counterbore_diameter / 2, lamp.ceiling_z - design.PCB_POCKET_Z,
                                        (lamp.x, lamp.y, design.PCB_POCKET_Z))
    light_bore = cq.Solid.makeCylinder(lamp.bore_diameter / 2, design.STOCK_TOP - lamp.ceiling_z,
                                       (lamp.x, lamp.y, lamp.ceiling_z))
    pilots = [cq.Solid.makeCylinder(PILOT_DIAMETER / 2, PILOT_FLOOR_Z - design.PCB_POCKET_Z,
                                    (x, y, design.PCB_POCKET_Z)) for x, y in design.screw_sites()]
    # Both cuts are in the same side wall. The outer passage guides the plug
    # before it reaches the tongue. The wider inboard profile receives metal.
    def passage(width, height, radius, z, y0, y1):
        billet = cq.Solid.makeBox(width, y1-y0, height, (usb.x-width/2,y0,z-height/2))
        return cq.Workplane(obj=billet).edges('|Y').fillet(radius).val()

    guide = passage(usb.opening_width, usb.opening_height, usb.opening_radius,
                    usb.center_z, usb.guide_end_y, usb.outer_y+1)
    receiver = passage(usb.receiver_width, usb.receiver_height, usb.receiver_radius,
                       usb.receiver_center_z, usb.inner_y-1, usb.guide_end_y)
    frame = stock.cut(plate_recess).cut(board_room, skim).cut(controller).clean()
    frame = frame.cut(*pilots, counterbore, light_bore, guide, receiver).clean()
    switches = [tool.cut(rear_floor) if tool.BoundingBox().ymax > usb.inner_y else tool
                for tool in switch_tools()]
    frame = frame.cut(*switches)
    # Merge coplanar machining patches while keeping the measured spline corners
    # as independent, clamped curves at the mating rim.
    merge = ShapeUpgrade_UnifySameDomain(frame.wrapped, False, True, False)
    merge.AllowInternalEdges(False)
    merge.Build()
    solid, = cq.Shape.cast(merge.Shape()).Solids()
    return solid
