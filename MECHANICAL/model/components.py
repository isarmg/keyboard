"""Nominal PG1353 switch, keycap, package and DIN 965 fastener solids, in mm."""
import csv
from functools import lru_cache

import cadquery as cq
import hardware_design as design

from .key_outline import profile

KEYCAP_SOCKET_Z = 4.45
KEYCAP_SKIRT_Z = 4.90
KEYCAP_INNER_SHOULDER_Z = 5.95
KEYCAP_INNER_ROOF_Z = 7.30
KEYCAP_TOP_Z = 8.30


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


def socket_opening(stop_z):
    """A crossed blind pocket with a 0.20 mm axial lead on all entry faces."""
    bottom = KEYCAP_SOCKET_Z
    # Build each arm separately so the re-entrant corners of the cross stay defined.
    cut = drive_cross(4.10, 1.36, bottom + .19, stop_z)
    wing = (cq.Workplane('XY').workplane(offset=bottom).rect(4.30, 1.56)
            .workplane(offset=.20).rect(4.10, 1.36).loft(ruled=True).val())
    return cut.fuse(wing, wing.rotate((0, 0, 0), (0, 0, 1), 90)).clean()


def retention_features():
    """Four locally compliant fingers avoid a four-wall rigid interference fit."""
    # Each tooth ramps into and out of its short axial contact land; a U-slot
    # behind it leaves a 0.36 mm thick cantilever rooted at Z6.16.
    root_y = .68
    section = [(.70, 4.65), (root_y, 4.65), (.62, 4.88), (.62, 5.08),
               (root_y, 5.30), (.70, 5.30)]
    tooth = cq.Workplane('YZ', origin=(1.35 - .16, 0, 0)).polyline(section).close().extrude(.32).val()
    relief = (box(.99-.27, .99, .54, 1.31, KEYCAP_SOCKET_Z-.01, 6.16)
              .fuse(box(1.71, 1.71+.27, .54, 1.31, KEYCAP_SOCKET_Z-.01, 6.16),
                    box(.99-.01, 1.71+.01, 1.04, 1.31, KEYCAP_SOCKET_Z-.01, 6.16)).clean())
    return ([tooth, tooth.mirror('XZ'), tooth.mirror('YZ'), tooth.rotate((0,0,0), (0,0,1), 180)],
            [relief, relief.mirror('XZ'), relief.mirror('YZ'), relief.rotate((0,0,0), (0,0,1), 180)])


@lru_cache(maxsize=2)
def keycap(units):
    """Straight-sided G4 artwork, with the keycap on its central switch stop."""
    width = {1: 17., 3: 55.}[units]
    outer = profile(units)
    # The inside changes from the relieved skirt mouth to a thicker upper wall.
    # Both profiles have axial straight lands and round internal corners, so the
    # mouth opens towards the tool. The outside is a single straight extrusion.
    def cavity_section(inset, radius, z):
        wire = cq.Workplane('XY', origin=(0, 0, z)).rect(width - 2 * inset, 17. - 2 * inset).val()
        return wire.fillet2D(radius, wire.Vertices())

    mouth = cavity_section(.90, 3.05, KEYCAP_SKIRT_Z)
    upper = cavity_section(1.00, 3.40, KEYCAP_INNER_SHOULDER_Z)
    relief = cq.Solid.makeLoft([mouth, upper], ruled=True)
    cavity = cq.Solid.extrudeLinear(upper, [], cq.Vector(0, 0, KEYCAP_INNER_ROOF_Z - KEYCAP_INNER_SHOULDER_Z))
    shell = cq.Solid.extrudeLinear(outer, [], cq.Vector(0, 0, KEYCAP_TOP_Z - KEYCAP_SKIRT_Z))
    shell = shell.translate((0, 0, KEYCAP_SKIRT_Z)).cut(relief, cavity).clean()

    boss = cylinder(2.65, KEYCAP_SOCKET_Z, KEYCAP_INNER_ROOF_Z + .02)
    teeth, slots = retention_features()
    center = boss.cut(socket_opening(6.40), *slots).fuse(*teeth).clean()
    if units == 1:
        return shell.fuse(center).clean()
    left, right = design.STABILIZER.centers_x
    spacing = (right - left) / 2
    # The two unqualified stabilizer sliders use smooth sample sockets. Their
    # sockets have no centre-switch retention fingers or axial stop at Z6.40.
    outboard = boss.cut(socket_opening(6.56))
    return shell.fuse(center, outboard.translate((-spacing, 0, 0)),
                      outboard.translate((spacing, 0, 0))).clean()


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
