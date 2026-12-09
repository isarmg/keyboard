"""Switch apertures, clip bearing surfaces, bottom-row continuity and the optical bore."""
import math
from collections import defaultdict

import cadquery as cq

from hardware_design import (BASE_RELIEFS, BASE_TOP, BOARD_THICKNESS, BOARD_TOP_Z, CLIP_SEAT_Z, CONTROLLER, INDICATOR, KEY_COUNT, PCB_POCKET_Z, PCB_SEAT_Z,
                             STOCK_TOP, SWITCH, key_sites, pcb_to_case, screw_sites)
from ..model.upper import CLAMP_BORE, CLAMP_DIAMETER
from .geometry import contains, near, openings_by_center, require, rounded_rectangle, section_at, volume

SHOULDER_SECTION_Z = round(CLIP_SEAT_Z - .12, 4)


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
    require(len(apertures) == KEY_COUNT and len(pairs) == 4 * KEY_COUNT, 'Switch and clip shoulder counts')
    extra = sorted((round(w.BoundingBox().xlen, 2), round(w.BoundingBox().ylen, 2)) for w in top.values())
    expected_top = [(INDICATOR.bore_diameter,) * 2]
    require(extra == sorted(expected_top),
            f'Unexpected openings in the upper plate: {extra}')
    controller = {a['switch']: shoulders[tuple(a['center_xy_mm'])] for a in apertures if a['switch'] in CONTROLLER.switches}
    return apertures, pairs, controller


def controller_pocket(upper, apertures, switch_profiles):
    """Compare the mid-depth opening to the union of the pocket and four measured switch profiles."""
    height = CONTROLLER.inspection_z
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


def bottom_row_interfaces(upper, base, installed_board, apertures):
    """Compare the complete local plate thickness and front-row stock on released solids."""
    rows = {row['switch']: row for row in apertures}
    ref = rows['SW60']
    reference_xy = ref['center_xy_mm']
    require(ref['clip_axis'] == 'Y', 'The neighbouring Alt switch must have Y-axis clips')
    # Use the ordinary Alt aperture on the same row as the machining reference.
    # Cover the full 19 mm pitch, including both webs between these keys.
    # The depth encloses both clip pockets and the complete front-side rim.
    width, depth_xy = 19., 16.4
    def plate_patch(x, y):
        box = cq.Solid.makeBox(width, depth_xy, STOCK_TOP - BASE_TOP,
                               (x - width / 2, y - depth_xy / 2, BASE_TOP))
        patch = upper.intersect(box)
        # A corner at the full pitch boundary can contain part of an adjacent
        # screw's pressure ring. Remove only that separately measured annulus;
        # all stock, bridge and switch-pocket material stays in the comparison.
        depth = PCB_POCKET_Z - BOARD_TOP_Z
        for sx, sy in screw_sites():
            if abs(sx-x) > (width+CLAMP_DIAMETER)/2 or abs(sy-y) > (depth_xy+CLAMP_DIAMETER)/2:
                continue
            axis = (sx, sy, BOARD_TOP_Z)
            ring = cq.Solid.makeCylinder(CLAMP_DIAMETER/2, depth, axis).cut(
                cq.Solid.makeCylinder(CLAMP_BORE/2, depth, axis))
            patch = patch.cut(ring)
        return patch.translate((-x, -y, 0))

    template = plate_patch(*reference_xy)
    patches = []
    for ref, x in (('SW69', 88.), ('SW61', 107.), ('SW70', 126.)):
        y = 12.
        require(rows[ref]['clip_axis'] == 'Y' and rows[ref]['center_xy_mm'] == [x, y],
                f'{ref} bottom-row switch registration')
        actual = plate_patch(x, y)
        difference = volume(actual.cut(template)) + volume(template.cut(actual))
        require(difference < .00001, f'{ref} differs from the adjacent 1u aperture by {difference} mm³')
        patches.append({'switch': ref, 'case_center_xy_mm': [x, y],
                        'symmetric_volume_difference_from_SW60_mm3': round(difference, 7)})

    # The plate below the 210 separately inspected blind pockets must be continuous.
    base_region = cq.Solid.makeBox(55., 15., BASE_RELIEFS.floor_z, (79.5, 4.5, 0.))
    missing = volume(base_region.cut(base))
    require(missing < .00001, f'Bottom-row base plate is missing {missing} mm³')

    # Read the external perimeter from a mid-core slice. Interior component,
    # via and mounting drills are intentionally excluded from an edge inspection.
    mid = PCB_SEAT_Z + BOARD_THICKNESS / 2
    face, = section_at(installed_board, mid).Faces()
    outer_stock = cq.Solid.extrudeLinear(face.outerWire(), [], (0, 0, 1.))
    edge_region = cq.Solid.makeBox(49., 14., 1., (82.5, 5.8, mid))
    edge_void = volume(edge_region.cut(outer_stock))
    require(edge_void < .00001, f'Bottom-row PCB outer edge intrudes into the switch span by {edge_void} mm³')
    return {'switch_comparison': patches, 'reference_switch': 'SW60', 'comparison_xy_mm': [width, depth_xy],
            'plate_test_z_mm': [BASE_TOP, STOCK_TOP], 'base_floor_test_xy_mm': [79.5, 4.5, 134.5, 19.5],
            'base_continuous_thickness_under_reliefs_mm': BASE_RELIEFS.floor_z, 'missing_base_volume_mm3': round(missing, 7),
            'pcb_perimeter_test_xy_mm': [82.5, 5.8, 131.5, 19.8], 'missing_board_outline_area_mm2': round(edge_void, 7)}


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
