"""Read back the current 7 mm shell and matching PCB. No screw is approved here."""
import argparse
from hashlib import sha256
import json
from math import degrees
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import pcbnew
from OCP.BRepAdaptor import BRepAdaptor_Surface

import hardware_design as design
from MECHANICAL.inspection.geometry import circular_edges, contains, near, require, solid, vertical_cylinder
from MECHANICAL.model import base as base_spec, case7, upper as upper_spec

PCB = design.ROOT / 'PCB/Atelier65-F446-1k.kicad_pcb'


def check_pcb(board_path, bare):
    b = pcbnew.LoadBoard(str(board_path))
    rings = circular_edges(bare)
    holes = {}
    for n in range(1, 10):
        ref = f'H{n}'
        pad, = b.FindFootprintByReference(ref).Pads()
        point = pad.GetPosition()
        x, y = (pcbnew.ToMM(v) for v in (point.x, point.y))
        dx, dy = (pcbnew.ToMM(v) for v in (pad.GetDrillSize().x, pad.GetDrillSize().y))
        expected = base_spec.BORE_DIAMETER
        require(pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH and near(dx, expected) and near(dy, expected),
                f'{ref}: expected a non-plated Ø{expected:.2f} PCB bore')
        dims = sorted((z, r) for px, py, z, r in rings if near(px, x) and near(py, -y))
        require(len(dims) >= 2 and all(near(d[1] * 2, dx) for d in dims)
                and near(dims[-1][0] - dims[0][0], design.BOARD_THICKNESS),
                f'{ref}: PCB STEP bore or body span differs from KiCad: {dims}')
        holes[ref] = {'case_xy_mm': design.pcb_to_case(x, y), 'pcb_bore_mm': dx}
    require({tuple(row['case_xy_mm']) for row in holes.values()} == set(design.screw_sites()), 'PCB and shell screw axes differ')
    return holes


def check_seats(upper, base, holes):
    def rings_of_cylinders(body, xy):
        for face in body.Faces():
            cylinder = vertical_cylinder(face)
            if cylinder is not None:
                c = cylinder.Location()
                if near(c.X(), xy[0]) and near(c.Y(), xy[1]):
                    b = face.BoundingBox()
                    yield (2 * cylinder.Radius(), b.zmin, b.zmax)

    upper_inside, base_inside = contains(upper), contains(base)
    for ref, hole in holes.items():
        x, y = hole['case_xy_mm']
        # Imported cylinders can be split into two faces; require the full axial span.
        def match(values, expected):
            return any(all(near(a, b) for a, b in zip(row, expected, strict=True)) for row in values)
        require(match(rings_of_cylinders(upper, (x, y)),
                      (upper_spec.PILOT_DIAMETER, design.PCB_POCKET_Z, upper_spec.PILOT_FLOOR_Z)),
                f'{ref}: upper pilot diameter, mouth or floor differs')
        require(not upper_inside(x, y, upper_spec.PILOT_FLOOR_Z - .01)
                and upper_inside(x, y, upper_spec.PILOT_FLOOR_Z + .01), f'{ref}: pilot is not blind')
        shoulder = case7.BOTTOM_Z + base_spec.COUNTERSINK_DEPTH
        require(match(rings_of_cylinders(base, (x, y)),
                      (base_spec.BORE_DIAMETER, shoulder, case7.MATING_Z)), f'{ref}: backplate bore differs')
        angles = []
        for face in base.Faces():
            if face.geomType() == 'CONE':
                cone = BRepAdaptor_Surface(face.wrapped).Cone()
                c = cone.Location()
                if near(c.X(), x) and near(c.Y(), y):
                    angles.append(degrees(2 * abs(cone.SemiAngle())))
        require(any(near(a, 90) for a in angles), f'{ref}: no 90° countersink')
        require(not base_inside(x + base_spec.COUNTERSINK_DIAMETER / 2 - .02, y, case7.BOTTOM_Z + .01)
                and base_inside(x + base_spec.COUNTERSINK_DIAMETER / 2 + .02, y, case7.BOTTOM_Z + .01),
                f'{ref}: countersink major diameter differs')
        hole.update(pilot_diameter_mm=upper_spec.PILOT_DIAMETER, pilot_depth_mm=upper_spec.PILOT_DEPTH,
                    base_bore_mm=base_spec.BORE_DIAMETER, base_countersink_mm=base_spec.COUNTERSINK_DIAMETER,
                    base_countersink_angle_deg=90)


def inspect(stp, bare_board, board_path=PCB):
    paths = [stp / 'ATELIER65_UPPER.stp', stp / 'ATELIER65_BASE.stp', bare_board]
    upper, base, bare = (solid(p) for p in paths)
    limits = upper.BoundingBox()
    require(all(near(x, y) for x, y in zip(
        (limits.xlen, limits.ylen, limits.zmin, limits.zmax),
        (268., 97., case7.BOTTOM_Z, design.STOCK_TOP), strict=True)), 'Upper envelope differs')
    bounds = base.BoundingBox()
    require(near(bounds.zmin, case7.BOTTOM_Z) and near(bounds.zmax, case7.MATING_Z), 'Backplate Z limits differ')
    require(near(bare.BoundingBox().zlen, design.BOARD_THICKNESS), 'PCB finished thickness differs')
    holes = check_pcb(board_path, bare)
    check_seats(upper, base, holes)
    deck = contains(base)
    floor = case7.MATING_Z - case7.BASE_POCKET_DEPTH
    centres = list(case7.pocket_centres())
    for x, y in centres:
        require(deck(x, y, floor - .01) and not deck(x, y, floor + .01),
                f'Backplate relief floor differs at {(x, y)}')
    return {'status': 'pass', 'record_type': '7 mm nominal STEP inspection; not physical approval',
            'pcb_sha256': sha256(board_path.read_bytes()).hexdigest(),
            'source_sha256': {p.name: sha256(p.read_bytes()).hexdigest() for p in paths},
            'shell_height_mm': round(limits.zlen, 6), 'pcb_thickness_mm': design.BOARD_THICKNESS,
            'pcb_back_to_base_deck_mm': round(design.PCB_SEAT_Z - case7.MATING_Z, 6),
            'backplate_relief_count': len(centres), 'backplate_relief_depth_mm': case7.BASE_POCKET_DEPTH,
            'fasteners': holes, 'm2_thread_and_physical_fit_verified': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stp', type=Path, default=HERE / 'STP')
    parser.add_argument('--bare-board', type=Path, default=HERE / 'review/Atelier65-Bare-PCB.step')
    parser.add_argument('--board', type=Path, default=PCB)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = inspect(args.stp, args.bare_board, args.board)
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(f"{len(result['fasteners'])} Ø2.20 mm PCB bores and {result['backplate_relief_count']} backplate pockets verified")


if __name__ == '__main__':
    main()
