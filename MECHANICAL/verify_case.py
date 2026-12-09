"""Inspect the housing, native bare PCB and mating opening in their exported STEP files."""
import argparse
import csv
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path

import cadquery as cq
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.gp import gp_Pnt
from OCP.TopAbs import TopAbs_IN

HERE = Path(__file__).resolve().parent


def solid(path):
    shape = cq.importers.importStep(str(path)).val()
    assert len(shape.Solids()) == 1 and shape.isValid(), path
    return shape.Solids()[0]


def near(actual, expected):
    return math.isclose(actual, expected, abs_tol=2e-5)


def contains(shape):
    classifier = BRepClass3d_SolidClassifier(shape.wrapped)

    def inside(x, y, z):
        classifier.Perform(gp_Pnt(x, y, z), 1e-6)
        return classifier.State() == TopAbs_IN

    return inside


def circular_edges(shape):
    rings = set()
    for edge in shape.Edges():
        if edge.geomType() == 'CIRCLE' and near(edge.Length(), 2 * math.pi * edge.radius()):
            c = edge.arcCenter()
            rings.add(tuple(round(v, 4) for v in (c.x, c.y, c.z, edge.radius())))
    return rings


def outside_corner_walls(upper, board):
    """Measure the room-side round and its two tangent walls through their full height."""
    faces = upper.Faces()
    planes = [face for face in faces if face.geomType() == 'PLANE']
    cylinders = []
    for face in faces:
        if face.geomType() == 'CYLINDER':
            cylinder = BRepAdaptor_Surface(face.wrapped).Cylinder()
            if near(cylinder.Radius(), 1.0) and near(abs(cylinder.Axis().Direction().Z()), 1):
                center = cylinder.Location()
                cylinders.append((center.X(), center.Y(), face))

    installed_board = board.translate((0, 100, 3.30))
    measurements = []
    for side, cx in (('left', 5.90), ('right', 265.10)):
        for end, cy in (('front', 5.90), ('rear', 94.10)):
            arc, = [face for x, y, face in cylinders if near(x, cx) and near(y, cy)]
            bounds = arc.BoundingBox()
            height = bounds.zlen
            assert near(bounds.zmin, 1.50) and near(bounds.zmax, 7.70), (side, end)
            assert near(arc.Area(), math.pi * height / 2), (side, end)
            tangencies = [edge for edge in arc.Edges() if edge.geomType() == 'LINE']
            assert len(tangencies) == 2 and all(near(edge.Length(), height) for edge in tangencies)
            walls = {}
            for edge in tangencies:
                face, = [plane for plane in planes if any(other.isSame(edge) for other in plane.Edges())]
                extent = face.BoundingBox()
                assert near(extent.zmin, 1.50) and near(extent.zmax, 7.70)
                if near(extent.xlen, 0) and near(abs(extent.xmin - cx), 1):
                    walls['x'] = round(extent.xmin, 5)
                elif near(extent.ylen, 0) and near(abs(extent.ymin - cy), 1):
                    walls['y'] = round(extent.ymin, 5)
            assert set(walls) == {'x', 'y'}, (side, end, walls)
            gap = arc.distance(installed_board)
            assert gap > 0, (side, end, gap)
            measurements.append({'corner': end + '_' + side, 'center_xy_mm': [cx, cy],
                                 'radius_mm': 1.0, 'arc_degrees': 90,
                                 'continuous_wall_z_mm': [round(bounds.zmin, 5), round(bounds.zmax, 5)],
                                 'full_height_tangent_plane_coordinates_mm': walls,
                                 'rounded_wall_to_installed_pcb_mm': round(gap, 5)})
    return measurements


def straight_sidewalls(upper, board):
    sites = [('SW66', 266.10, 9.0), ('SW43', 4.90, 28.0), ('SW29', 4.90, 47.0),
             ('SW15', 4.90, 66.0), ('SW1', 4.90, 85.0)]
    installed = board.translate((0, 100, 3.30))
    results = []
    for switch, x, y in sites:
        direction = 1 if x > 135 else -1
        # Test the full former slot volume on both sides of the finished tangent wall.
        for sign in (1, -1):
            x0 = min(x, x + sign * direction * .30)
            gauge = cq.Solid.makeBox(.30, 5.60, 2.70, (x0, y, 1.50))
            occupied = sum(s.Volume() for s in upper.intersect(gauge).Solids())
            expected = gauge.Volume() if sign > 0 else 0
            assert near(occupied, expected), (switch, occupied, expected)
        wall_wire = cq.Workplane('YZ', origin=(x, y + 2.80, 2.85)).rect(5.60, 2.70).val()
        clearance = cq.Face.makeFromWires(wall_wire).distance(installed)
        assert clearance > 0, (switch, clearance)
        results.append({'switch': switch, 'wall_x_mm': x, 'y_interval_mm': [y, y + 5.60],
                        'z_interval_mm': [1.50, 4.20],
                        'wall_to_installed_pcb_mm': round(clearance, 5)})
    return results


def indicator_pocket(upper):
    floors = []
    for face in upper.Faces():
        b = face.BoundingBox()
        if near(b.zmin, 5.50) and near(b.zlen, 0) and b.xmin < 21.50 < b.xmax and b.ymin < 59.50 < b.ymax:
            floors.append(face)
    ceiling, = floors
    aperture, = ceiling.innerWires()
    for ring, radius in ((ceiling.outerWire(), 1.30), (aperture, 1.00)):
        arcs = ring.Edges()
        assert arcs and all(e.geomType() == 'CIRCLE' and near(e.radius(), radius) for e in arcs)
        assert all(near(e.arcCenter().x, 21.50) and near(e.arcCenter().y, 59.50) for e in arcs)
        assert near(sum(e.Length() for e in arcs), 2 * math.pi * radius)
    assert near(ceiling.Area(), math.pi * (1.30**2 - 1.00**2))
    pocket = cq.Solid.extrudeLinear(ceiling.outerWire(), [], (0, 0, -1.30))
    assert near(sum(s.Volume() for s in upper.intersect(pocket).Solids()), 0)
    former_r9 = cq.Solid.makeBox(1.70, .95, 1.30, (23.95, 59.025, 4.20))
    assert near(sum(s.Volume() for s in upper.intersect(former_r9).Solids()), former_r9.Volume())
    return {'component': 'LED1', 'center_xy_mm': [21.50, 59.50],
            'counterbore_diameter_mm': 2.60, 'pocket_depth_mm': 1.30,
            'ceiling_z_mm': 5.50, 'light_bore_diameter_mm': 2.00,
            'former_r9_position_filled': True}


def controller_lower_corners(upper, apertures):
    """Read the R1 sections that survive where the controller cavity meets four switch wells."""
    # The two corners facing the rear port open into the trimmed electronics cavity.
    height = 5.70
    section = cq.Workplane('XY', origin=(0, 0, height)).newObject([upper]).section().val()
    circles = [edge for edge in section.Edges() if edge.geomType() == 'CIRCLE' and near(edge.radius(), 1)]
    centers = {record['switch']: record['center_xy_mm'] for record in apertures}
    positions = {'SW7': [(-1, 1)], 'SW8': [(1, -1), (1, 1)],
                 'SW21': [(-1, -1), (1, -1)], 'SW22': [(-1, -1), (1, -1), (1, 1)]}
    measured = []
    for ref, corners in positions.items():
        x, y = centers[ref]
        for sx, sy in corners:
            cx, cy = x + sx * 6.10, y + sy * 6.10
            arcs = [edge for edge in circles if near(edge.arcCenter().x, cx) and near(edge.arcCenter().y, cy)]
            sweep = math.degrees(sum(edge.Length() for edge in arcs))
            assert 1 < sweep <= 90.001, (ref, cx, cy, sweep)
            measured.append({'switch': ref, 'radius_mm': 1.0, 'section_z_mm': height,
                             'arc_center_xy_mm': [round(cx, 3), round(cy, 3)],
                             'remaining_arc_deg': round(sweep, 3)})
    return measured


def stabilizer_guides(upper):
    """Check the radii in each window and the restored metal along both guide walls."""
    results = []
    for x in (87.95, 126.05):
        # Crop inside the mounting web, including both former side channels.
        window = cq.Solid.makeBox(8.60, 16.30, 3.50, (x - 4.30, 3.80, 4.20))
        web = upper.intersect(window)
        radii = set()
        for face in web.Faces():
            if face.geomType() == 'CYLINDER':
                cylinder = BRepAdaptor_Surface(face.wrapped).Cylinder()
                if near(abs(cylinder.Axis().Direction().Z()), 1.0):
                    radii.add(round(cylinder.Radius(), 5))
        assert radii and max(radii) <= .50002, (x, radii)

        profiles = {}
        for height in (4.70, 5.80, 7.00):
            section = cq.Workplane('XY', origin=(0, 0, height)).newObject([web]).section().val()
            profiles[height], = [hole for face in section.Faces() for hole in face.innerWires()]
        for height, cy, width, length, radius in ((4.70, 12.35, 7.50, 14.90, .50),
                                                 (7.00, 12.00, 6.70, 15.70, .40)):
            profile = profiles[height]
            bounds = profile.BoundingBox()
            assert near(bounds.xlen, width) and near(bounds.ylen, length)
            assert near((bounds.xmin + bounds.xmax) / 2, x) and near((bounds.ymin + bounds.ymax) / 2, cy)
            arcs = [e for e in profile.Edges() if e.geomType() == 'CIRCLE']
            assert len(arcs) == 4 and all(near(e.radius(), radius) for e in arcs)
        clip = cq.Solid.makeBox(8.60, 16.30, 1.20, (x - 4.30, 3.80, 5.15))
        keyway = profiles[5.80].translate((0, 0, 5.15 - 5.80))
        opening = cq.Solid.extrudeLinear(keyway, [], (0, 0, 1.20))
        expected = clip.cut(opening)
        actual = web.intersect(clip)
        assert near(sum(s.Volume() for s in expected.cut(actual).Solids()), 0), x
        assert near(sum(s.Volume() for s in actual.cut(expected).Solids()), 0), x
        results.append({'center_x_mm': x, 'vertical_corner_radii_mm': sorted(radii),
                        'continuous_guide_z_mm': [5.15, 6.35], 'template_section_z_mm': 5.80})
    return results


def stabilizer_comparison(previous, upper):
    """Record the material change in each guide against a supplied STEP revision."""
    results = []
    for x in (87.95, 126.05):
        window = cq.Solid.makeBox(9.60, 16.60, 3.501, (x - 4.80, 3.70, 4.20))
        old = previous.intersect(window)
        new = upper.intersect(window)
        results.append({'center_x_mm': x,
                        'metal_added_mm3': round(sum(s.Volume() for s in new.cut(old).Solids()), 7),
                        'metal_removed_mm3': round(sum(s.Volume() for s in old.cut(new).Solids()), 7)})
    return results


def vertical_wall_junctions(shape):
    """Locate non-tangent vertical edges and distinguish the transverse USB opening rims."""
    adjacent = defaultdict(list)
    edges = {}
    for face in shape.Faces():
        for edge in face.Edges():
            key = edge.hashCode()
            adjacent[key].append(face)
            edges[key] = edge
    junctions = []
    for key, faces in adjacent.items():
        if len(faces) != 2:
            continue
        edge = edges[key]
        bounds = edge.BoundingBox()
        if edge.geomType() != 'LINE' or bounds.xlen > 1e-5 or bounds.ylen > 1e-5 or bounds.zlen < 1e-5:
            continue
        point = edge.Center()
        normals = [face.normalAt(point) for face in faces]
        if max(abs(n.z) for n in normals) > 1e-5:
            continue
        angle = math.degrees(math.acos(max(-1., min(1., normals[0].dot(normals[1])))))
        if angle < .10:
            continue
        junctions.append({'xy_mm': [round(point.x, 5), round(point.y, 5)],
                          'z_mm': [round(bounds.zmin, 5), round(bounds.zmax, 5)],
                          'wall_normal_angle_deg': round(angle, 4)})
    return sorted(junctions, key=lambda row: (row['xy_mm'], row['z_mm']))


def switch_apertures(upper, path, board_rings):
    roof = max((f for f in upper.Faces() if near(f.BoundingBox().zmin, 7.70)
                and near(f.BoundingBox().zmax, 7.70)), key=lambda f: f.Area())
    openings = {}
    for w in roof.innerWires():
        b = w.BoundingBox()
        openings[round((b.xmin + b.xmax) / 2, 3), round((b.ymin + b.ymax) / 2, 3)] = w
    material = contains(upper)
    results = []
    with path.open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            name = row['switch']
            x, y = float(row['native_x_mm']), 100 - float(row['native_y_mm'])
            w = openings.pop((x, y))
            b = w.BoundingBox()
            arcs = [e for e in w.Edges() if e.geomType() == 'CIRCLE']
            flats = [e for e in w.Edges() if e.geomType() == 'LINE']
            assert near(b.xlen, 14.20) and near(b.ylen, 14.20), name
            assert len(arcs) == len(flats) == 4, name
            assert all(near(e.radius(), 1.0) and near(e.Length(), math.pi / 2) for e in arcs), name
            assert all(near(e.Length(), 12.20) for e in flats), name
            pin_y = any((x, round(y - 100 + sign * 5.90, 4), 0., .60) in board_rings for sign in (-1, 1))
            pin_x = any((round(x + sign * 5.90, 4), y - 100, 0., .60) in board_rings for sign in (-1, 1))
            assert pin_x != pin_y, name
            for sign in (-1, 1):
                for offset in (-2.35, 0., 2.35):
                    dx, dy = (sign * 7.30, offset) if pin_y else (offset, sign * 7.30)
                    assert not material(x + dx, y + dy, 6.49) and material(x + dx, y + dy, 6.51), name
            results.append({'switch': name, 'center_xy_mm': [x, y], 'flat_to_flat_mm': round(b.xlen, 5),
                            'four_corner_radii_mm': [round(e.radius(), 5) for e in arcs],
                            'clip_axis': 'X' if pin_y else 'Y'})
    assert len(results) == 68 and len(openings) == 3
    assert sorted((round(w.BoundingBox().xlen, 2), round(w.BoundingBox().ylen, 2))
                  for w in openings.values()) == [(2.0, 2.0), (6.7, 15.7), (6.7, 15.7)]
    return results


def clip_shoulders(upper, apertures):
    """Read both reverse-curvature arcs at each end of the two clip reliefs per switch."""
    height = 6.38
    section = cq.Workplane('XY', origin=(0, 0, height)).newObject([upper]).section().val()
    profiles = {}
    for face in section.Faces():
        for wire in face.innerWires():
            b = wire.BoundingBox()
            profiles[round((b.xmin + b.xmax) / 2, 3), round((b.ymin + b.ymax) / 2, 3)] = wire
    measurements = []
    for switch in apertures:
        x, y = switch['center_xy_mm']
        shoulder = defaultdict(list)
        for edge in profiles[x, y].Edges():
            if edge.geomType() != 'CIRCLE' or near(edge.radius(), 1.0):
                continue
            assert near(edge.radius(), .50) and near(edge.Length(), .50 * math.acos(.55)), switch
            midpoint = edge.Center()
            shoulder[midpoint.x > x, midpoint.y > y].append(edge)
        assert len(shoulder) == 4
        for (right, rear), pair in shoulder.items():
            first, second = pair
            assert near(first.arcCenter().sub(second.arcCenter()).Length, 1.00)
            joints = [p for p in first.Vertices() if any(near(p.distance(q), 0) for q in second.Vertices())]
            joint, = joints
            dx, dy = abs(joint.X - x), abs(joint.Y - y)
            along, radial = (dy, dx) if switch['clip_axis'] == 'X' else (dx, dy)
            assert near(along, 5.207582327) and near(radial, 7.325)
            measurements.append({'switch': switch['switch'], 'quadrant': [1 if right else -1, 1 if rear else -1],
                                 'section_z_mm': height, 'radii_mm': [round(e.radius(), 5) for e in pair]})
    return measurements


def screw_axes(upper, base, board_rings):
    up, down = circular_edges(upper), circular_edges(base)
    results = []
    for y in (78.5, 21.5):
        for x in (21.5, 78.5, 135.5, 192.5, 249.5):
            if (x, y) == (135.5, 78.5):
                continue
            assert {(x, y, 4.2, .625), (x, y, 6.85, .625)} <= up, (x, y)
            assert {(x, y, 0., 1.575), (x, y, .625, .95), (x, y, 3.3, .95), (x, y, 3.3, 1.85)} <= down, (x, y)
            assert (x, y - 100, 0., 1.) in board_rings, (x, y)
            results.append([x, y])
    return results


def pcb_slot(board):
    walls, roots = [], []
    for f in board.Faces():
        b = f.BoundingBox()
        if f.geomType() != 'PLANE' or not b.zmin < .40 < b.zmax:
            continue
        if near(b.xlen, 0) and b.ymin < -7 < b.ymax and abs(b.xmin - 135.50) < 8:
            walls.append(b.xmin)
        if near(b.ylen, 0) and b.xmin < 135.5 < b.xmax and -13 < b.ymin < -8:
            roots.append(b.ymin)
    left, right = sorted(walls)
    root, = roots
    gaps = [135.50 - 8.96 / 2 - left, right - (135.50 + 8.96 / 2)]
    assert all(near(n, .50) for n in gaps) and near(-10.10 - root, .30)
    return {'slot_wall_x_mm': [round(left, 4), round(right, 4)], 'slot_width_mm': round(right - left, 4),
            'nominal_metal_shell_width_mm': 8.96, 'left_and_right_gaps_mm': [round(g, 4) for g in gaps],
            'root_gap_mm': round(-10.10 - root, 4)}


def rear_profile(upper, base):
    wall, deck = contains(upper), contains(base)
    edge_y = base.BoundingBox().ymax
    assert near(edge_y, 96.40)
    for x in (120., 130.08, 135.50, 140.92, 151.):
        assert deck(x, 96.39, .75) and not deck(x, 96.41, .75)
        assert deck(x, 93., 1.49) and not deck(x, 93., 1.51)
    # Read the actual closed opening from the exterior rear face.
    wires = []
    for face in upper.Faces():
        b = face.BoundingBox()
        if near(b.ymin, 98.50) and near(b.ymax, 98.50):
            for wire in face.innerWires():
                if wire.BoundingBox().xmin < 135.5 < wire.BoundingBox().xmax:
                    wires.append(wire)
    lip, = wires
    b = lip.BoundingBox()
    arcs = [e for e in lip.Edges() if e.geomType() == 'CIRCLE']
    assert near(b.xlen, 9.26) and near(b.zlen, 3.46)
    assert near((b.xmax+b.xmin)/2, 135.50) and near((b.zmax+b.zmin)/2, 3.70)
    assert len(arcs) == 4 and all(near(e.radius(), 1.61) and near(e.Length(), math.pi*1.61/2) for e in arcs)
    for y in (96.55, 97.50, 98.49):
        for horizontal in (-1, 1):
            for vertical in (-1, 1):
                for angle in (10, 45, 80):
                    theta = math.radians(angle)
                    for radius, occupied in ((1.60, False), (1.62, True)):
                        x = 135.50 + horizontal * (3.02 + radius * math.cos(theta))
                        z = 3.70 + vertical * (.12 + radius * math.sin(theta))
                        assert wall(x, y, z) == occupied, (x, y, z)
    for x in (131.02, 135.50, 139.98):
        for y in (89.80, 91.85, 93.5):
            assert not wall(x, y, 4.75), (x, y)
    # Inspect the centre of the former inward projection above the connector opening.
    for x in (134.00, 135.50, 137.00):
        for z in (5.55, 5.80, 5.95):
            assert not wall(x, 95.09, z) and wall(x, 95.11, z), (x, z)
    return {'width_mm': round(b.xlen, 4), 'height_mm': round(b.zlen, 4),
            'corner_r_mm': [round(e.radius(), 4) for e in arcs], 'mouth_center_xyz_mm': [135.50, 98.50, 3.70],
            'nominal_normal_clearance_to_shield_mm': .15, 'base_rear_edge_y_mm': round(edge_y, 4),
            'base_setback_from_outer_face_mm': round(98.50 - edge_y, 4), 'flat_deck_top_z_mm': 1.50,
            'inner_wall_above_connector_y_mm': 95.10}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stp', type=Path, default=HERE / 'STP')
    parser.add_argument('--bare-board', type=Path, default=HERE / 'review/Atelier65-Bare-PCB.step')
    parser.add_argument('--key-map', type=Path, default=HERE.parent / 'PCB/key-pin-map.csv')
    parser.add_argument('--previous-upper', type=Path, help='Previous upper STEP for the stabilizer insertion comparison')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    paths = [args.stp / 'ATELIER65_UPPER.stp', args.stp / 'ATELIER65_BASE.stp', args.bare_board]
    upper, base, board = (solid(p) for p in paths)
    board_rings = circular_edges(board)
    apertures = switch_apertures(upper, args.key_map, board_rings)
    screws = screw_axes(upper, base, board_rings)
    wall, deck = contains(upper), contains(base)
    for x, y in ((97.4, 56.), (103.8, 58.8), (112.5, 78.7)):
        assert wall(x, y, 4.40)
    optical_pocket = indicator_pocket(upper)
    upper_junctions = vertical_wall_junctions(upper)
    base_junctions = vertical_wall_junctions(base)
    assert not base_junctions, base_junctions
    assert len(upper_junctions) == 4
    assert sum(near(j['xy_mm'][1], 98.50) for j in upper_junctions) == 2
    for junction in upper_junctions:
        x, y = junction['xy_mm']
        assert near(abs(x - 135.50), 9.26 / 2) and 95.09 <= y <= 98.51, junction
        assert all(near(v, h) for v, h in zip(junction['z_mm'], (3.58, 3.82))), junction
    assert deck(107., 6.70, .79) and not deck(107., 6.70, .81)
    result = {
        'units': 'mm', 'source_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        'top_plane_z': 7.70, 'switch_clip_ledge_z': 6.50, 'plate_at_switch_clips': 1.20,
        'switch_apertures': apertures, 'quarter_arcs_measured': len(apertures) * 4,
        'clip_shoulder_pairs': clip_shoulders(upper, apertures),
        'outside_corner_inner_walls': outside_corner_walls(upper, board),
        'straight_sidewalls_at_former_led_slots': straight_sidewalls(upper, board),
        'controller_lower_switch_rounds': controller_lower_corners(upper, apertures),
        'vertical_wall_audit': {'minimum_reported_angle_deg': .10, 'base': base_junctions,
                                'upper_transverse_usb_opening_rims': upper_junctions},
        'screw_positions_aligned_to_pcb': screws, 'base_boss_od': 3.70, 'base_boss_seat_z': 3.30,
        'base_through_bore': 1.90, 'base_countersink_major_diameter': 3.15, 'base_countersink_angle_deg': 90,
        'upper_tap': 'M1.6 x 0.35', 'upper_pilot_diameter': 1.25, 'upper_pilot_floor_z': 6.85,
        'spacebar_wire_channels': 1, 'spacebar_wire_channel_floor_z': .80, 'stabilizer_apertures': 2,
        'indicator_aperture_diameter': 2.00, 'indicator_pocket_ceiling_z': 5.50,
        'indicator_pocket': optical_pocket, 'stabilizer_guides': stabilizer_guides(upper),
        'usb_main_board_clearances': pcb_slot(board), 'usb_sidewall_through_profile': rear_profile(upper, base),
    }
    if args.previous_upper:
        previous = solid(args.previous_upper)
        result['stabilizer_material_comparison'] = {
            'reference_upper_sha256': hashlib.sha256(args.previous_upper.read_bytes()).hexdigest(),
            'revised_upper_sha256': result['source_sha256'][paths[0].name],
            'stabilizer_guides': stabilizer_comparison(previous, upper),
        }
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(f"{len(apertures)} apertures, {len(apertures)*4} quarter circles, {len(screws)} screws, sidewall profile verified")


if __name__ == '__main__':
    main()
