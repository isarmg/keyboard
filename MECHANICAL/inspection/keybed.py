"""Switch apertures, clip bearing surfaces, space-bar guides and the optical bore."""
import math
from collections import defaultdict

import cadquery as cq

from hardware_design import (CLIP_SEAT_Z, CONTROLLER, INDICATOR, PCB_POCKET_Z, STABILIZER,
                             STOCK_TOP, SWITCH, key_sites, pcb_to_case)
from .geometry import contains, near, openings_by_center, require, rounded_rectangle, section_at, vertical_cylinder, volume

SHOULDER_SECTION_Z = 6.38


def switch_shoulders(profile, ref, x, y, axis):
    radius = SWITCH.shoulder_radius
    # Opposite-curvature arcs bridge the lateral clip relief in two equal turns.
    cos_angle = 1 - SWITCH.clip_relief / (2 * radius)
    arc_length = radius * math.acos(cos_angle)
    junction_along = SWITCH.plateau_half_length + radius * math.sqrt(1 - cos_angle**2)
    junction_radial = (SWITCH.opening + SWITCH.clip_relief) / 2
    center = x if axis == 'X' else y
    along_center = y if axis == 'X' else x
    clip_extent = SWITCH.opening / 2 + SWITCH.clip_relief
    lands = {}
    return_points = defaultdict(list)
    quadrants = defaultdict(list)
    for edge in profile.Edges():
        if edge.geomType() == 'LINE':
            a, b = edge.startPoint(), edge.endPoint()
            r1, r2 = (a.x, b.x) if axis == 'X' else (a.y, b.y)
            if near(r1, r2) and near(abs(r1 - center), clip_extent):
                side = 1 if r1 > center else -1
                require(side not in lands, f'{ref} split clip land')
                start, end = sorted((a.y, b.y) if axis == 'X' else (a.x, b.x))
                require(near((start + end) / 2, along_center), f'{ref} off-centre clip land')
                lands[side] = {'side': side, 'radial_flat_offset_mm': round(r1 - center, 5),
                               'radial_relief_mm': round(abs(r1 - center) - SWITCH.opening / 2, 5),
                               'straight_length_mm': round(edge.Length(), 5)}
            continue
        if edge.geomType() != 'CIRCLE' or near(edge.radius(), SWITCH.corner_radius):
            continue
        require(near(edge.radius(), radius) and near(edge.Length(), arc_length), f'{ref} clip shoulder arc')
        midpoint = edge.Center()
        quadrants[midpoint.x > x, midpoint.y > y].append(edge)
    require(set(lands) == {-1, 1} and all(near(land['straight_length_mm'], SWITCH.clip_land_length) for land in lands.values()),
            f'{ref} clip lands at ±{clip_extent}: {lands}')
    require(len(quadrants) == 4, f'{ref} has {len(quadrants)} clip shoulders')
    rows = []
    for (right, rear), pair in quadrants.items():
        require(len(pair) == 2, f'{ref} clip shoulder has {len(pair)} arcs')
        first, second = pair
        require(near((first.arcCenter() - second.arcCenter()).Length, 2 * radius), f'{ref} reverse tangency')
        joint, = [p for p in first.Vertices() if any(near(p.distance(q), 0) for q in second.Vertices())]
        dx, dy = abs(joint.X - x), abs(joint.Y - y)
        along, radial = (dy, dx) if axis == 'X' else (dx, dy)
        require(near(along, junction_along) and near(radial, junction_radial), f'{ref} shoulder location')
        ends = [v for edge in pair for v in edge.Vertices() if not near(v.distance(joint), 0)]
        side = 1 if (right if axis == 'X' else rear) else -1
        along_sign = 1 if (rear if axis == 'X' else right) else -1
        for v in ends:
            radial = side * ((v.X if axis == 'X' else v.Y) - center)
            along = (v.Y if axis == 'X' else v.X) - along_center
            arc, = [edge for edge in pair if any(near(v.distance(q), 0) for q in edge.Vertices())]
            # The radius at the end of a tangent arc is perpendicular to its axial flat.
            circle = arc.arcCenter()
            require(near(along + along_center, circle.y if axis == 'X' else circle.x),
                    f'{ref} clip shoulder is not tangent to its wall')
            if near(radial, SWITCH.opening / 2):
                return_points[side].append(along)
            else:
                require(near(radial, clip_extent) and near(along, along_sign * SWITCH.plateau_half_length),
                        f'{ref} shoulder does not meet the measured land')
        rows.append({'switch': ref, 'quadrant': [1 if right else -1, 1 if rear else -1],
                     'section_z_mm': SHOULDER_SECTION_Z, 'radii_mm': [round(e.radius(), 5) for e in pair]})
    for side, land in lands.items():
        lo, hi = sorted(return_points[side])
        require(near(lo, -hi), f'{ref} asymmetric transitions on side {side}')
        land['length_including_shoulders_mm'] = round(hi - lo, 5)
    return rows, [lands[side] for side in (-1, 1)]


def switch_apertures(upper, upper_faces, board_rings, pin_map):
    roof = max((f for f in upper_faces if near(f.BoundingBox().zmin, STOCK_TOP)
                and near(f.BoundingBox().zmax, STOCK_TOP)), key=lambda f: f.Area())
    top = openings_by_center([roof])
    shoulders = openings_by_center(section_at(upper, SHOULDER_SECTION_Z).Faces())
    roof_z = roof.BoundingBox().zmin
    ledges = [b for face in upper_faces if face.geomType() == 'PLANE'
              and near((b := face.BoundingBox()).zlen, 0) and abs(b.zmin - CLIP_SEAT_Z) < .05]
    material = contains(upper)
    board_y_origin = pcb_to_case(0, 0)[1]
    apertures = []
    pairs = []
    for ref, x, y, axis in key_sites(pin_map):
        center = round(x, 3), round(y, 3)
        size, radii = rounded_rectangle(top.pop(center), SWITCH.opening, SWITCH.opening,
                                        SWITCH.corner_radius, ref)
        # Use the actual plated switch drill position to corroborate the expected orientation.
        board_y = y - board_y_origin
        pin_x = any((round(x + sign * 5.90, 4), round(board_y, 4), 0., .60) in board_rings for sign in (-1, 1))
        pin_y = any((round(x, 4), round(board_y + sign * 5.90, 4), 0., .60) in board_rings for sign in (-1, 1))
        require(pin_x != pin_y and axis == ('X' if pin_y else 'Y'), f'{ref} clip axis or switch drill')
        radial = (SWITCH.opening + SWITCH.clip_relief) / 2
        ledge_heights = {}
        for sign in (-1, 1):
            dx, dy = (sign * radial, 0) if axis == 'X' else (0, sign * radial)
            ledge, = [b for b in ledges if b.xmin < x + dx < b.xmax and b.ymin < y + dy < b.ymax]
            require(near(ledge.zmin, CLIP_SEAT_Z), f'{ref} measured clip ledge height {ledge.zmin}')
            ledge_heights[sign] = ledge.zmin
            for along in (-2.35, 0., 2.35):
                dx, dy = (sign * radial, along) if axis == 'X' else (along, sign * radial)
                require(material(x + dx, y + dy, CLIP_SEAT_Z + .01)
                        and not material(x + dx, y + dy, CLIP_SEAT_Z - .01), f'{ref} clip ledge')
        shoulder_rows, lands = switch_shoulders(shoulders[center], ref, x, y, axis)
        for land in lands:
            z = ledge_heights[land['side']]
            land.update(bearing_z_mm=round(z, 5), plate_thickness_mm=round(roof_z - z, 5))
        apertures.append({'switch': ref, 'center_xy_mm': [x, y], 'flat_to_flat_mm': size[0],
                          'four_corner_radii_mm': radii, 'clip_axis': axis, 'clip_lands': lands})
        pairs.extend(shoulder_rows)
    require(len(apertures) == 68 and len(pairs) == 272, 'Switch and clip shoulder counts')
    extra = sorted((round(w.BoundingBox().xlen, 2), round(w.BoundingBox().ylen, 2)) for w in top.values())
    expected_top = [(INDICATOR.bore_diameter,) * 2] + [(STABILIZER.top_width, STABILIZER.top_length)] * len(STABILIZER.centers_x)
    require(extra == sorted(expected_top),
            f'Unexpected openings in the upper plate: {extra}')
    controller = {a['switch']: shoulders[tuple(a['center_xy_mm'])] for a in apertures if a['switch'] in CONTROLLER.switches}
    return apertures, pairs, controller


def controller_pocket(upper, apertures, switch_profiles):
    """Compare the mid-depth opening to the union of the pocket and four measured switch profiles."""
    height = 5.70
    centers = {a['switch']: a['center_xy_mm'] for a in apertures if a['switch'] in CONTROLLER.switches}
    xs, ys = zip(*centers.values())
    half = SWITCH.opening / 2
    left, rear = min(xs) - half, max(ys) + half
    width, length = max(xs) - min(xs) + 2 * half, max(ys) - min(ys) + 2 * half
    blank = cq.Solid.makeBox(width, length, 1., (left, rear - length, height))
    pocket = cq.Workplane(obj=blank).edges('|Z').fillet(CONTROLLER.radius).val()
    holes = [cq.Solid.extrudeLinear(w.translate((0, 0, height - SHOULDER_SECTION_Z)), [], (0, 0, 1.))
             for w in switch_profiles.values()]
    expected = pocket.fuse(*holes).clean()
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    section = section_at(upper, height)
    actual_wire, = [w for f in section.Faces() for w in f.innerWires()
                    if w.BoundingBox().xmin < cx < w.BoundingBox().xmax and w.BoundingBox().ymin < cy < w.BoundingBox().ymax]
    # At the central cross the four switch cut-outs are clear of the straight pocket walls.
    horizontal, vertical = set(), set()
    for edge in actual_wire.Edges():
        if edge.geomType() != 'LINE':
            continue
        a, b = edge.startPoint(), edge.endPoint()
        if near(a.x, b.x) and min(a.y, b.y) <= cy <= max(a.y, b.y):
            horizontal.add(round(a.x, 5))
        if near(a.y, b.y) and min(a.x, b.x) <= cx <= max(a.x, b.x):
            vertical.add(round(a.y, 5))
    require(sorted(horizontal) == [round(left, 5), round(left + width, 5)]
            and sorted(vertical) == [round(rear - length, 5), round(rear, 5)],
            f'Controller midplane boundaries X={horizontal}, Y={vertical}')
    actual = cq.Solid.extrudeLinear(actual_wire, [], (0, 0, 1.))
    extra, missing = volume(actual.cut(expected)), volume(expected.cut(actual))
    require(near(extra, 0) and near(missing, 0), f'Controller pocket area differences {extra}, {missing}')
    gauge = cq.Edge.makeLine((cx, cy, PCB_POCKET_Z), (cx, cy, STOCK_TOP))
    metal, = upper.intersect(gauge).Edges()
    ceiling = metal.BoundingBox().zmin
    require(near(ceiling, CONTROLLER.ceiling_z) and near(metal.Length(), STOCK_TOP - ceiling),
            'Controller pocket ceiling or roof thickness')
    # Keep the per-arc output for consumers of the earlier housing report.
    retained = []
    offset = half - SWITCH.corner_radius
    arcs = defaultdict(float)
    for edge in actual_wire.Edges():
        if edge.geomType() == 'CIRCLE' and near(edge.radius(), SWITCH.corner_radius):
            c = edge.arcCenter()
            arcs[round(c.x, 4), round(c.y, 4)] += math.degrees(edge.Length() / edge.radius())
    for ref, (x, y) in sorted(centers.items()):
        for sx, sy in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            center = round(x + sx * offset, 4), round(y + sy * offset, 4)
            if center in arcs:
                retained.append({'switch': ref, 'radius_mm': SWITCH.corner_radius, 'section_z_mm': height,
                                 'arc_center_xy_mm': list(center), 'remaining_arc_deg': round(arcs[center], 3)})
    return retained, {'section_z_mm': height, 'ceiling_z_mm': round(ceiling, 5),
                      'center_xy_mm': [cx, cy], 'horizontal_section_wall_x_mm': sorted(horizontal),
                      'vertical_section_wall_y_mm': sorted(vertical),
                      'pocket_width_length_mm': [round(max(horizontal) - min(horizontal), 4),
                                                 round(max(vertical) - min(vertical), 4)],
                      'reference_tool_corner_radius_mm': CONTROLLER.radius,
                      'corner_measurement': 'Tool corners fall inside the four switch openings. The exposed union profile is compared by area.',
                      'extra_void_area_mm2': round(extra, 6), 'missing_void_area_mm2': round(missing, 6)}


def keyed_stabilizer_profile(wire, x):
    """Measure the T opening from its eight flats and single-arc corner transitions."""
    guide = STABILIZER
    y = guide.center_y
    body_edge, tongue_edge = guide.guide_width / 2, guide.tongue_width / 2
    body_end = guide.guide_length / 2
    vertical, horizontal, radii = [], [], []
    for edge in wire.Edges():
        if edge.geomType() == 'CIRCLE':
            radius = edge.radius()
            require(near(radius, guide.corner_radius) and near(edge.Length(), math.pi * radius / 2),
                    f'Stabilizer at {x} has an unexpected transition')
            radii.append(round(radius, 5))
        else:
            require(edge.geomType() == 'LINE', 'Stabilizer guide must use circular arcs and straight lands')
            b = edge.BoundingBox()
            if near(b.xlen, 0):
                vertical.append(round(b.xmin - x, 5))
            elif near(b.ylen, 0):
                horizontal.append(round(b.ymin - y, 5))
            else:
                raise ValueError(f'Stabilizer at {x} has a nonaxial land')
    require(len(radii) == 8 and sorted(vertical) == [-body_edge, -tongue_edge, tongue_edge, body_edge]
            and sorted(horizontal) == [-body_end, body_end, body_end, round(body_end + guide.tongue_extension, 5)],
            f'Stabilizer at {x} has an incorrect T profile')
    return {'body_width_mm': round(max(vertical) - min(vertical), 5),
            'body_length_mm': round(sorted(horizontal)[1] - min(horizontal), 5),
            'tongue_width_mm': round(sorted(vertical)[2] - sorted(vertical)[1], 5),
            'tongue_extension_mm': round(max(horizontal) - sorted(horizontal)[1], 5),
            'corner_radii_mm': radii}


def stabilizer_guides(upper):
    results = []
    spec = STABILIZER
    sections = (
        ((PCB_POCKET_Z + spec.guide_bottom_z) / 2, spec.center_y + spec.lower_center_y_offset,
         spec.lower_width, spec.lower_length, spec.lower_radius),
        ((spec.guide_top_z + STOCK_TOP) / 2, spec.center_y, spec.top_width, spec.top_length, spec.top_radius),
    )
    for x in spec.centers_x:
        # Isolate the mounting web so the guide and any secondary cavities are both measured.
        window = cq.Solid.makeBox(8.60, 16.30, STOCK_TOP - PCB_POCKET_Z, (x - 4.30, 3.80, PCB_POCKET_Z))
        web = upper.intersect(window)
        radii = set()
        for face in web.Faces():
            cylinder = vertical_cylinder(face)
            if cylinder is not None:
                radii.add(round(cylinder.Radius(), 5))
        expected_radii = {spec.lower_radius, spec.top_radius, spec.corner_radius}
        require(radii == expected_radii, f'Stabilizer at {x} has radii {radii}')
        outer_profiles = []
        for height, y, width, length, radius in sections:
            profiles = openings_by_center(section_at(web, height).Faces())
            require(set(profiles) == {(x, y)}, f'Stabilizer opening(s) at Z={height}: {list(profiles)}')
            size, arcs = rounded_rectangle(profiles[x, y], width, length, radius, f'Stabilizer at {x}, Z={height}')
            outer_profiles.append({'section_z_mm': round(height, 5), 'center_xy_mm': [x, y],
                                   'width_length_mm': size, 'corner_radii_mm': arcs})

        # The middle layer must be an extrusion of one clip opening through the complete bearing height.
        bottom, top = spec.guide_bottom_z, spec.guide_top_z
        guide_z = (bottom + top) / 2
        guide, = openings_by_center(section_at(web, guide_z).Faces()).values()
        keyed_profile = keyed_stabilizer_profile(guide, x)
        bearing = cq.Solid.makeBox(8.60, 16.30, top - bottom, (x - 4.30, 3.80, bottom))
        opening = cq.Solid.extrudeLinear(guide.translate((0, 0, bottom - guide_z)), [], (0, 0, top - bottom))
        expected = bearing.cut(opening)
        actual = web.intersect(bearing)
        require(near(volume(expected.cut(actual)), 0) and near(volume(actual.cut(expected)), 0),
                f'Stabilizer at {x} has a discontinuous guide wall')
        # Measure the two actual change-of-section planes in the intact metal.
        # This strip is inside both outer openings and outside the central guide.
        probe_x = x + (spec.top_width + spec.guide_width) / 4
        gauge = cq.Edge.makeLine((probe_x, spec.center_y, PCB_POCKET_Z), (probe_x, spec.center_y, STOCK_TOP))
        land, = web.intersect(gauge).Edges()
        extent = land.BoundingBox()
        require(near(extent.zmin, bottom) and near(extent.zmax, top), f'Stabilizer {x} guide height')
        results.append({'center_x_mm': x, 'vertical_corner_radii_mm': sorted(radii),
                        'continuous_guide_z_mm': [round(extent.zmin, 5), round(extent.zmax, 5)],
                        'template_section_z_mm': guide_z, 'keyed_profile': keyed_profile,
                        'lower_and_upper_openings': outer_profiles})
    return results


def stabilizer_comparison(previous, upper):
    results = []
    for x in STABILIZER.centers_x:
        window = cq.Solid.makeBox(9.60, 16.60, STOCK_TOP - PCB_POCKET_Z + .001, (x - 4.80, 3.70, PCB_POCKET_Z))
        old, new = previous.intersect(window), upper.intersect(window)
        results.append({'center_x_mm': x, 'metal_added_mm3': round(volume(new.cut(old)), 7),
                        'metal_removed_mm3': round(volume(old.cut(new)), 7)})
    return results


def indicator_pocket(faces, upper):
    lamp = INDICATOR
    floors = []
    for face in faces:
        b = face.BoundingBox()
        if near(b.zmin, lamp.ceiling_z) and near(b.zlen, 0) and b.xmin < lamp.x < b.xmax and b.ymin < lamp.y < b.ymax:
            floors.append(face)
    ceiling, = floors
    aperture, = ceiling.innerWires()
    rd, rb = lamp.counterbore_diameter / 2, lamp.bore_diameter / 2
    for ring, radius in ((ceiling.outerWire(), rd), (aperture, rb)):
        arcs = ring.Edges()
        require(arcs and all(e.geomType() == 'CIRCLE' and near(e.radius(), radius) for e in arcs),
                'Indicator counterbore must have circular boundaries')
        require(all(near(e.arcCenter().x, lamp.x) and near(e.arcCenter().y, lamp.y) for e in arcs)
                and near(sum(e.Length() for e in arcs), 2 * math.pi * radius), 'Indicator ring centre or sweep')
    require(near(ceiling.Area(), math.pi * (rd**2 - rb**2)), 'Indicator counterbore shoulder area')
    depth = lamp.ceiling_z - PCB_POCKET_Z
    pocket = cq.Solid.extrudeLinear(ceiling.outerWire(), [], (0, 0, -depth))
    require(near(volume(upper.intersect(pocket)), 0), 'Indicator counterbore is obstructed')
    return {'component': 'LED1', 'center_xy_mm': [lamp.x, lamp.y],
            'counterbore_diameter_mm': lamp.counterbore_diameter, 'pocket_depth_mm': round(depth, 5),
            'ceiling_z_mm': lamp.ceiling_z, 'light_bore_diameter_mm': lamp.bore_diameter}
