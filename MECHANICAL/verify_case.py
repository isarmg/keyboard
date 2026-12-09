"""Inspect the housing, native bare PCB and mating opening in their exported STEP files."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

import cadquery as cq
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
    return {'width_mm': round(b.xlen, 4), 'height_mm': round(b.zlen, 4),
            'corner_r_mm': [round(e.radius(), 4) for e in arcs], 'mouth_center_xyz_mm': [135.50, 98.50, 3.70],
            'nominal_normal_clearance_to_shield_mm': .15, 'base_rear_edge_y_mm': round(edge_y, 4),
            'base_setback_from_outer_face_mm': round(98.50 - edge_y, 4), 'flat_deck_top_z_mm': 1.50}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stp', type=Path, default=HERE / 'STP')
    parser.add_argument('--bare-board', type=Path, default=HERE / 'review/Atelier65-Bare-PCB.step')
    parser.add_argument('--key-map', type=Path, default=HERE.parent / 'PCB/key-pin-map.csv')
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
    assert not wall(22.70, 59.50, 5.44) and wall(22.70, 59.50, 5.46)
    assert deck(107., 6.70, .79) and not deck(107., 6.70, .81)
    result = {
        'units': 'mm', 'source_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        'top_plane_z': 7.70, 'switch_clip_ledge_z': 6.50, 'plate_at_switch_clips': 1.20,
        'switch_apertures': apertures, 'quarter_arcs_measured': len(apertures) * 4,
        'screw_positions_aligned_to_pcb': screws, 'base_boss_od': 3.70, 'base_boss_seat_z': 3.30,
        'base_through_bore': 1.90, 'base_countersink_major_diameter': 3.15, 'base_countersink_angle_deg': 90,
        'upper_tap': 'M1.6 x 0.35', 'upper_pilot_diameter': 1.25, 'upper_pilot_floor_z': 6.85,
        'spacebar_wire_channels': 1, 'spacebar_wire_channel_floor_z': .80, 'stabilizer_apertures': 2,
        'indicator_aperture_diameter': 2.00, 'indicator_pocket_ceiling_z': 5.45,
        'usb_main_board_clearances': pcb_slot(board), 'usb_sidewall_through_profile': rear_profile(upper, base),
    }
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(f"{len(apertures)} apertures, {len(apertures)*4} quarter circles, {len(screws)} screws, sidewall profile verified")


if __name__ == '__main__':
    main()
