"""Bound SMT clearance when the local PCB rises and shifts relative to the upper and switches."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re

import cadquery as cq
import pcbnew

import hardware_design as design
from ..model.assembly import case_position
from ..model import components
from ..model.step import load_shape
from ..verify_assembly import Skin, intersection_volume, lower_bound

BOARD = design.ROOT / 'PCB/Atelier65-F446-1k.kicad_pcb'
UPPER = design.ROOT / 'MECHANICAL/STP/ATELIER65_UPPER.stp'
OUTPUT = design.ROOT / 'MECHANICAL/review/board-deflection.json'
# Total package displacement at the site. These are sensitivity scenarios,
# not fabrication tolerances or a prediction of the actual deformed board.
CASES = {'nominal': (0., 0.), 'rise_0_10': (0., .10), 'rise_0_20': (0., .20),
         'xy_0_10_and_rise_0_20': (.10, .20)}
REPORT_RANGE = .50


def footprint_solids(board):
    packages = {}
    switches = {}
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if fp.IsDNP():
            continue
        x, y = case_position(fp)
        angle = fp.GetOrientationDegrees()
        if re.fullmatch(r'SW\d+', ref):
            legs = []
            for pad in fp.Pads():
                if pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                    px, py = case_position(pad)
                    legs.append((pad.GetNumber(), px - x, py - y))
            switches[ref] = components.switch(angle, legs).translate((x, y, design.STOCK_TOP))
        elif re.fullmatch(r'(?:C|R|LED|U|FB|Y)\d+', ref):
            if fp.GetLayer() != pcbnew.F_Cu or abs(angle / 90 - round(angle / 90)) > 1e-8:
                raise ValueError(f'{ref}: displacement envelope requires a top-side orthogonal package')
            local = components.surface_mount(ref, str(fp.GetFPID().GetLibItemName()))
            placement = local.rotate((0,0,0), (0,0,1), angle).translate(
                (x, y, design.PCB_SEAT_Z + design.BOARD_THICKNESS))
            packages[ref] = placement
    return packages, switches


def displacement_envelope(bounds, xy, up):
    # For an axis-aligned rectangular package this is the exact swept volume
    # of every independent displacement dx,dy in [-xy,xy] and dz in [0,up].
    return cq.Solid.makeBox(bounds.xlen + 2 * xy, bounds.ylen + 2 * xy, bounds.zlen + up,
                            cq.Vector(bounds.xmin - xy, bounds.ymin - xy, bounds.zmin))


def nearest_switch(shape, bounds, switches, switch_bounds):
    ordered = sorted((lower_bound(bounds, box), ref) for ref, box in switch_bounds.items())
    distance = math.inf
    nearest = None
    for bound, ref in ordered:
        if bound > distance + 1e-7:
            break
        measured = shape.distance(switches[ref])
        if measured < distance:
            distance, nearest = measured, ref
    return distance, nearest


def evaluate(board_path, upper_path):
    board_bytes = board_path.read_bytes()
    upper_bytes = upper_path.read_bytes()
    board = pcbnew.LoadBoard(str(board_path))
    upper = load_shape(upper_path)
    skin = Skin(upper)
    packages, switches = footprint_solids(board)
    switch_bounds = {r: shape.BoundingBox() for r, shape in switches.items()}
    report = {name: {'xy_each_axis_mm': xy, 'upward_mm': up, 'close_packages': []}
              for name, (xy, up) in CASES.items()}
    for ref, shape in sorted(packages.items()):
        bounds = shape.BoundingBox()
        nominal_shell = skin.distance(shape, bounds)
        nominal_switch, nearest = nearest_switch(shape, bounds, switches, switch_bounds)
        for name, (xy, up) in CASES.items():
            maximum_motion = math.sqrt(2 * xy * xy + up * up)
            # A displacement cannot close the gap by more than its magnitude.
            if min(nominal_shell, nominal_switch) - maximum_motion > REPORT_RANGE + 1e-6:
                continue
            swept = displacement_envelope(bounds, xy, up) if maximum_motion else shape
            swept_bounds = swept.BoundingBox()
            information = {'ref': ref}
            if nominal_shell - maximum_motion <= REPORT_RANGE + 1e-6:
                gap = skin.distance(swept, swept_bounds) if maximum_motion else nominal_shell
                if gap <= REPORT_RANGE + 1e-6:
                    information['upper_mm'] = round(gap, 6)
                    if gap <= 1e-6:
                        information['upper_overlap_mm3'] = round(intersection_volume(swept, upper), 7)
            if nominal_switch - maximum_motion <= REPORT_RANGE + 1e-6:
                gap, sw = nearest_switch(swept, swept_bounds, switches, switch_bounds) if maximum_motion else (nominal_switch, nearest)
                if gap <= REPORT_RANGE + 1e-6:
                    information.update(switch=sw, switch_mm=round(gap, 6))
                    if gap <= 1e-6:
                        information['switch_overlap_mm3'] = round(intersection_volume(swept, switches[sw]), 7)
            if len(information) > 1:
                report[name]['close_packages'].append(information)
    for scenario in report.values():
        for group in ('upper', 'switch'):
            key = group + '_mm'
            rows = [r for r in scenario['close_packages'] if key in r]
            if rows:
                minimum = min(r[key] for r in rows)
                scenario['minimum_' + key] = minimum
                scenario['limiting_' + group + '_packages'] = [r['ref'] for r in rows if r[key] == minimum]
            scenario[group + '_contact_or_overlap'] = [r['ref'] for r in rows if r[key] <= 1e-6]
    if board_bytes != board_path.read_bytes() or upper_bytes != upper_path.read_bytes():
        raise RuntimeError('An input changed during measurement')
    source_paths = [Path(design.__file__), Path(components.__file__), Path(components.__file__).with_name('packages.py')]
    return {'pcb_sha256': sha256(board_bytes).hexdigest(), 'upper_sha256': sha256(upper_bytes).hexdigest(),
            'purchasing_sha256': sha256((design.ROOT / 'FAB/sources/purchasing.csv').read_bytes()).hexdigest(),
            'native_model_sha256': {str(path.relative_to(design.ROOT)): sha256(path.read_bytes()).hexdigest()
                                    for path in source_paths},
            'units': 'mm', 'packages_examined_per_case': len(packages), 'switches': len(switches),
            'reported_distance_limit_mm': REPORT_RANGE,
            'basis': ('Native board coordinates and rotations, purchased maximum SMT dimensions with the assembly '
                      'model allowance, native switch solids, and the published upper STEP. Coordinates at the '
                      'package site are relative to the shell. Rows omitted from each close-package list exceed '
                      'the reporting limit for both the upper and the switches.'),
            'interpretation': ('Independent local rigid translations. Board bending, plated pad protrusions, '
                               'solder fillets and fastener clamping loads are not physically simulated. '
                               'Nonzero overlap identifies a potentially colliding displacement in this envelope.'),
            'scenarios': report}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--board', type=Path, default=BOARD)
    parser.add_argument('--upper', type=Path, default=UPPER)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    result = evaluate(args.board, args.upper)
    args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf8')
    print('Examined', result['packages_examined_per_case'], 'SMT per displacement scenario')
