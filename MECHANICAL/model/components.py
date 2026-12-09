"""Nominal PG1353 switch, keycap, package and DIN 965 fastener solids, in mm."""
import csv
from functools import lru_cache

import cadquery as cq
import hardware_design as design

KEYCAP_SKIRT_Z = 3.45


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
    collar = cylinder(4.10, 3.10, 3.50)
    # Clearance envelope for the translating slider at the 3.05 mm travel limit.
    bore = cylinder(3.35, -1.55, 3.55)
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
    # KHA-PG1353S-001 shows a projecting cross inside a circular guard.
    # The unsectioned internal slider floor is nominal.
    slider = cylinder(3.25, 1.60, 6.40)
    guard = slider.cut(cylinder(2.85, 4.03, 6.45))
    return guard.fuse(drive_cross(4.00, 1.30, 4.02, 6.40)).clean()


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
def keycap(units):
    """One-piece nominal keycap with its local Z measured from the switch shoulder."""
    if units not in (1, 3):
        raise ValueError(f'Unsupported keycap width {units}u')
    width = 17.00 + 19.00 * (units - 1)
    cap = (cq.Workplane('XY').workplane(offset=KEYCAP_SKIRT_Z).rect(width, 17.00)
           .workplane(offset=3.75).rect(width - 1.35, 15.65).loft().val())
    # The lower skirt passes the 15.00 mm switch shoulder near full travel.
    lower = rounded_box(width - 1.50, 15.50, .65, 3.30, 4.15)
    upper = rounded_box(width - 3.10, 13.90, .65, 4.14, 6.70)
    shell = cap.cut(lower, upper)
    socket = cylinder(2.60, 4.23, 6.72)
    socket_hole = drive_cross(4.08, 1.36, 4.20, 6.56)
    offsets = (0.,)
    if units == 3:
        left, right = design.STABILIZER.centers_x
        half_span = (right - left) / 2
        offsets = (-half_span, 0., half_span)
    bosses = [socket.translate((x, 0, 0)) for x in offsets]
    holes = [socket_hole.translate((x, 0, 0)) for x in offsets]
    return shell.fuse(*bosses).cut(*holes).clean()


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


@lru_cache(maxsize=1)
def purchased_envelopes():
    """Look up maximum body dimensions of the parts selected in the production BOM."""
    by_ref = {}
    with (design.ROOT / 'FAB/sources/purchasing.csv').open(newline='', encoding='utf-8') as source:
        for row in csv.DictReader(source):
            limits = [row[col] for col in ('Max length mm', 'Max width mm', 'Max height mm')]
            if any(limits):
                size = tuple(float(value) for value in limits)
                for ref in row['Designators'].split(','):
                    by_ref[ref.strip()] = size
    return by_ref


def surface_mount(reference, footprint):
    length, width, height = purchased_envelopes().get(reference, PACKAGES[footprint])
    return box(-length / 2, length / 2, -width / 2, width / 2, 0, height + .05)
