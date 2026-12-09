"""Nominal PG1353 switch, keycap, package and DIN 965 fastener solids, in mm."""
from functools import lru_cache

import cadquery as cq
import hardware_design as design


def box(x0, x1, y0, y1, z0, z1):
    return cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, cq.Vector(x0, y0, z0))


def cylinder(r, z0, z1):
    return cq.Solid.makeCylinder(r, z1 - z0, cq.Vector(0, 0, z0))


def rounded_box(width, depth, radius, z0, z1):
    return (cq.Workplane('XY', origin=(0, 0, z0)).rect(width, depth)
            .extrude(z1 - z0).edges('|Z').fillet(radius).val())


def drive_cross(span, thickness, z0, z1):
    arm = box(-span / 2, span / 2, -thickness / 2, thickness / 2, z0, z1)
    return arm.fuse(arm.rotate((0, 0, 0), (0, 0, 1), 90)).clean()


# PG1353 switch dimensions are relative to its shoulder on the upper plate.
@lru_cache(maxsize=None)
def switch_housing():
    body = rounded_box(13.95, 13.95, .95, -2.20, 0)
    flange = rounded_box(15.00, 15.00, 1.20, 0, .70)
    deck = (cq.Workplane('XY').workplane(offset=.69).rect(13.60, 13.60)
            .workplane(offset=2.41).rect(12.20, 12.20).loft().val())
    collar = cylinder(3.25, 3.10, 3.50)
    bore = cylinder(2.90, .75, 3.55)
    latches = []
    lug_width = design.SWITCH.plate_lug_width
    lug_span = design.SWITCH.plate_lug_span
    lug_top = -1.35  # KHA-PG1353S-001: shoulder to the plate lugs' bearing face.
    for sign in (-1, 1):
        profile = [(sign * 6.90, -2.09), (sign * 7.25, lug_top - .21),
                   (sign * 7.25, lug_top), (sign * 6.90, lug_top)]
        for start_x in (-lug_span / 2, lug_span / 2 - lug_width):
            latches.append(cq.Workplane('YZ', origin=(start_x, 0, 0)).polyline(profile)
                           .close().extrude(lug_width).val())
    return body.fuse(flange, deck, collar, *latches).cut(bore).clean()


@lru_cache(maxsize=None)
def stem():
    return cylinder(2.85, 1.60, 6.40).cut(drive_cross(4.00, 1.30, 4.03, 6.45)).clean()


def switch(orientation, legs):
    """Leg centres are in the case axes, relative to the switch centre in XY."""
    body = switch_housing().rotate((0, 0, 0), (0, 0, 1), orientation)
    pieces = [body, stem(), cylinder(2.40, -5.50, -2.20)]
    for number, dx, dy in legs:
        thickness = .40 if number == '1' else .20
        blade = box(-.40, .40, -thickness / 2, thickness / 2, -5.20, -2.20)
        pieces.append(blade.rotate((0, 0, 0), (0, 0, 1), orientation).translate((dx, dy, 0)))
    return cq.Compound.makeCompound(pieces)


@lru_cache(maxsize=None)
def keycap(width):
    cap = (cq.Workplane('XY').workplane(offset=3.45).rect(width, 17.00)
           .workplane(offset=3.75).rect(width - 1.35, 15.65).loft().val())
    hollow = rounded_box(width - 3.10, 13.90, .65, 3.30, 6.54)
    return cap.cut(hollow).fuse(drive_cross(3.84, 1.19, 4.28, 6.55)).clean()


@lru_cache(maxsize=None)
def screw():
    """DIN 965 M1.6 × 6, nominal head and shank in the seated position."""
    head = cq.Solid.makeCone(1.50, .80, .70, cq.Vector(0, 0, .075))
    return head.fuse(cylinder(.80, .774, 6.075)).clean()


# Maximum external package envelopes from the assembly drawings (length, width, height).
PACKAGES = {
    'C_0402_1005Metric': (1.10, .60, .55),
    'C_0402_1005Metric_CompactSilk': (1.10, .60, .55),
    'R_0402_1005Metric': (1.10, .60, .55),
    'L_0402_1005Metric': (1.10, .60, .55),
    'C_0603_1608Metric': (1.70, .95, .90),
    'R_0603_1608Metric': (1.70, .95, .90),
    'LED_0603_1608Metric': (1.70, .95, .95),
    'Crystal_SMD_3225-4Pin_CompactSilk': (3.30, 2.60, .85),
    'UFBGA-144_10x10mm_Layout12x12_P0.8mm': (10.10, 10.10, 1.20),
    'SOT-23-5': (2.95, 1.75, 1.45),
    'SOT-363_SC-70-6': (2.20, 1.35, 1.10),
    'SOT-666': (1.70, 1.35, .65),
}


def surface_mount(reference, footprint):
    length, width, height = PACKAGES[footprint]
    if reference == 'C2' and footprint == 'C_0603_1608Metric':
        height = .95  # GRM188Z71A475KE15D
    return box(-length / 2, length / 2, -width / 2, width / 2, 0, height + .05)
