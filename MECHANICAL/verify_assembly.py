"""Measure the released keyboard STEP assembly. Run as python -m MECHANICAL.verify_assembly."""
from hashlib import sha256
from itertools import combinations
import json
from math import inf, sqrt
from pathlib import Path
import re

import cadquery as cq
import pcbnew

import hardware_design as design
from .inspection import caps as keycaps, courtyards
from .keycaps import TRAVEL
from .model.step import load_shape, model_leaves

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / 'MECHANICAL/review'
BOARD = ROOT / 'PCB/Atelier65-F446-1k.kicad_pcb'
HOUSING = ROOT / 'MECHANICAL/STP'
INTERFERENCE_LIMIT = 1e-6


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def compound(items):
    return cq.Compound.makeCompound(list(items))


def intersection_volume(left, right):
    return sum(s.Volume() for s in left.intersect(right, tol=1e-7).Solids())


def step_parts(path):
    return dict(model_leaves(cq.Assembly.importStep(str(path))))


def lower_bound(a, b):
    gaps = [max(0., getattr(a, axis+'min') - getattr(b, axis+'max'),
                    getattr(b, axis+'min') - getattr(a, axis+'max')) for axis in 'xyz']
    return sqrt(sum(gap * gap for gap in gaps))


def nearest_pairs(pairs, shapes, bounds):
    ranked = sorted((lower_bound(bounds[a], bounds[b]), a, b) for a, b in pairs)
    nearest = (inf, '', '')
    for bound, a, b in ranked:
        if bound > nearest[0] + 1e-7:
            break
        nearest = min(nearest, (shapes[a].distance(shapes[b]), a, b))
    return {'mm': round(nearest[0], 6), 'components': list(nearest[1:])}


class Skin:
    """Rank faces by the AABB lower bound before measuring the exact B-rep distance."""
    def __init__(self, shape):
        self.faces = [(face.BoundingBox(), face) for face in shape.Faces()]

    def distance(self, item, bounds):
        nearest = inf
        for bound, face in sorted(((lower_bound(bounds, b), f) for b, f in self.faces),
                                  key=lambda pair: pair[0]):
            if bound > nearest + 1e-7:
                break
            nearest = min(nearest, face.distance(item))
        return round(nearest, 6)


def cap_stroke(assembly, bounds, caps, upper):
    """Use vertical separation where possible. Socket projections can travel into an empty switch hole."""
    closest = inf
    overlapping_z_ranges = []
    for name in caps:
        gap_z = bounds[name].zmin - TRAVEL - bounds['Upper'].zmax
        if gap_z > 0:
            closest = min(closest, gap_z)
            continue
        overlapping_z_ranges.append(name)
        intervals = [(0., TRAVEL)]
        while intervals:
            lo, hi = intervals.pop()
            mid = (lo + hi) / 2
            moved = assembly[name].moved(cq.Location((0, 0, -mid)))
            measured = upper.distance(moved, moved.BoundingBox())
            # Distance to the stationary solid changes by at most half the
            # interval on either side of its midpoint. Allow for rounding in Skin.
            lower = measured - (hi - lo)/2 - 1e-6
            if lower > 0:
                closest = min(closest, lower)
            elif measured <= 1e-6 or hi - lo < 1e-5:
                overlap = intersection_volume(moved, assembly['Upper'])
                if overlap > INTERFERENCE_LIMIT:
                    raise ValueError(f'{name} intersects the upper by {overlap:.6f} mm³ at {mid:.6f} mm travel')
                raise ValueError(f'{name} upper-shell clearance unresolved at travel {lo:.6f}–{hi:.6f} mm')
            else:
                intervals.extend(((lo, mid), (mid, hi)))
    return {'travel_mm': TRAVEL, 'minimum_clearance_lower_bound_mm': round(closest, 6),
            'caps_requiring_surface_distances': overlapping_z_ranges}


def summarize_step(path, shape):
    bounds = shape.BoundingBox()
    return {'sha256': digest(path), 'solids': len(shape.Solids()),
            'extents_mm': [round(getattr(bounds, a+'len'), 6) for a in 'xyz']}


def registration(assembly, bounds, smt, switches):
    """Compare the released STEP placements and switch blades to native PCB coordinates."""
    board = pcbnew.LoadBoard(str(BOARD))
    footprints = {fp.GetReference(): fp for fp in board.GetFootprints()}
    populated = {ref for ref,fp in footprints.items()
                 if not fp.IsDNP() and not re.fullmatch(r'(?:H|TP)\d+',ref)}
    if populated != set([*smt,*switches,'J1']):
        raise ValueError(f'PCB and assembly designators differ: {sorted(populated ^ set([*smt,*switches,"J1"]))}')
    center_error = 0.
    blade_error = 0.
    for ref in [*smt, *switches, 'J1']:
        fp = footprints[ref]
        if fp.IsDNP():
            raise ValueError(f'{ref} is not fitted on the PCB')
        position = fp.GetPosition()
        x,y = design.pcb_to_case(pcbnew.ToMM(position.x),pcbnew.ToMM(position.y))
        b = bounds['J1_shell' if ref == 'J1' else ref]
        step_y = b.ymax if ref == 'J1' else b.center.y
        center_error = max(center_error, abs(b.center.x-x), abs(step_y-y))
        if ref in switches:
            boxes = [s.BoundingBox() for s in assembly[ref].Solids()]
            blades = [b.center for b in boxes if b.zmin < design.PCB_SEAT_Z and max(b.xlen,b.ylen)<1.]
            for pad in fp.Pads():
                if pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                    p = pad.GetPosition()
                    px,py = design.pcb_to_case(pcbnew.ToMM(p.x),pcbnew.ToMM(p.y))
                    blade_error = max(blade_error,min(max(abs(px-c.x),abs(py-c.y)) for c in blades))
    if max(center_error,blade_error) > 2e-5:
        raise ValueError(f'PCB/STEP position mismatch: packages {center_error}, switch blades {blade_error}')
    return {'smt_centers':len(smt),'switch_centers':len(switches),'J1_datum':'center of shell mouth',
            'maximum_axis_center_error_mm':round(center_error,7),
            'maximum_switch_blade_to_plated_pad_axis_error_mm':round(blade_error,7)}


def measure():
    path = REVIEW / 'Atelier65-Assembly.step'
    a = step_parts(path)
    smt = sorted(ref for ref in a if re.fullmatch(r'(?:C|R|LED|U|FB|Y)\d+', ref))
    switches = sorted(ref for ref in a if re.fullmatch(r'SW\d+', ref))
    screws = [k for k in a if k.startswith('Case screw H')]
    caps = [k for k in a if k.startswith('Keycap SW')]
    port = [k for k in a if k.startswith('J1_')]
    if set(a) != set(['Upper', 'Base', 'PCB', *smt, *switches, *screws, *caps, *port]):
        raise ValueError('Assembly contains an unclassified leaf')
    if len(caps) != len(switches) or len(screws) != len(design.screw_sites()):
        raise ValueError('Incomplete assembly')
    bounds = {k: v.BoundingBox() for k, v in a.items()}
    placement = registration(a, bounds, smt, switches)
    keycap_registration = keycaps.check(a, bounds, REVIEW)
    pcb = a['PCB']
    case = {k: Skin(a[k]) for k in ('Upper', 'Base')}
    print('Measuring package distances to the upper, base and switches', flush=True)
    each = {}
    for ref in smt:
        active = a[ref]
        gaps = {k: v.distance(active, bounds[ref]) for k, v in case.items()}
        near = nearest_pairs(((ref, s) for s in switches), a, bounds)
        each[ref] = {**gaps, 'switch': near['components'][1], 'switch_gap_mm': near['mm']}
    smt_set = compound(a[n] for n in smt)
    switch_set = compound(a[n] for n in switches)
    port_set = compound(a[n] for n in port)
    bolts = compound(a[n] for n in screws)
    seated = {}
    cases = [(f'{group}_to_{name}', shape, a[name])
             for group, shape in [('switches', switch_set), ('smt', smt_set), ('usb', port_set)]
             for name in ('Upper', 'Base', 'PCB')]
    cases.extend([('case_to_base', a['Upper'], a['Base']), ('pcb_to_upper', pcb, a['Upper']),
                  ('pcb_to_base', pcb, a['Base']), ('fasteners_to_pcb', bolts, pcb),
                  ('fasteners_to_base', bolts, a['Base'])])
    # The shanks overlap the pilot bores' thread stock intentionally. Their contact
    # with the tapped upper is outside a nominal smooth-shank intersection check.
    for name, left, right in cases:
        seated[name] = round(intersection_volume(left, right), 9)
        print(name, seated[name], flush=True)
    spacings = nearest_pairs(combinations(smt, 2), a, bounds)
    key_gap = min(bounds[n].zmin for n in caps) - TRAVEL - bounds['Upper'].zmax
    lowest_skirt = min(level['minimum_installed_skirt_z_mm'] for level in keycap_registration['measured_heights'].values())
    skirt_gap = lowest_skirt - TRAVEL - bounds['Upper'].zmax
    cap_motion = cap_stroke(a, bounds, caps, case['Upper'])
    bare_path = REVIEW / 'Atelier65-Bare-PCB.step'
    bare = load_shape(bare_path)
    aligned = bare.translate((0, design.CASE_Y_DATUM, design.PCB_SEAT_Z))
    populated_path = REVIEW / 'Atelier65-Populated-PCB.step'
    populated = step_parts(populated_path)
    if set(populated) != set(['PCB', *port, *smt]):
        raise ValueError('Populated-board content differs from full assembly')
    for ref, standalone in populated.items():
        installed = a[ref]
        size = standalone.BoundingBox()
        if any(abs(getattr(size, key) - getattr(bounds[ref], key)) > 2e-5
               for key in ('xmin','xmax','ymin','ymax','zmin','zmax')):
            raise ValueError(f'{ref} position differs between populated board and assembly')
        if abs(standalone.Volume() - installed.Volume()) > INTERFERENCE_LIMIT:
            raise ValueError(f'{ref} volume differs between populated board and assembly')
    # Both B-reps are exported from the same body. STEP round trips can perturb
    # the integral by a few nanolitres; compare the solids in their installed frame.
    mismatch = max(sum(s.Volume() for s in x.cut(y).Solids()) for x, y in
                   [(aligned, pcb), (pcb, aligned)])
    warnings = courtyards.check(a, BOARD, BOARD.with_name('drc.json'))
    smt_intersections = {f'{ref}/{name}': round(intersection_volume(a[ref], a[name]), 9)
                         for ref, gaps in each.items() for name in case if gaps[name] == 0.0}
    return {'pcb_sha256': digest(BOARD), 'upper_sha256': digest(HOUSING / 'ATELIER65_UPPER.stp'),
            'base_sha256': digest(HOUSING / 'ATELIER65_BASE.stp'), 'units': 'mm',
            'models': 'Released STEP boundary representations. Switches and keycaps are nominal external models; SMT uses package envelopes with 0.05 mm allowance. No physical sample or solder meniscus measured.',
            'smt_placements': len(smt), 'switch_count': len(switches), 'keycap_count': len(caps),
            'native_pcb_to_step_registration': placement,
            'screw_count': len(screws), 'connector_model_leaves': port,
            'reopened_step_files': {'Bare-PCB': summarize_step(bare_path, bare),
                                    'Populated-PCB': summarize_step(populated_path, compound(populated.values())),
                                    'Assembly': summarize_step(path, compound(a.values()))},
            'bare_to_installed_pcb_max_directional_volume_difference_mm3': round(mismatch, 8),
            'pcb_nominal_thickness_mm': round(bare.BoundingBox().zlen, 6),
            'intersection_limit_mm3': INTERFERENCE_LIMIT, 'intersections_mm3': seated,
            'touching_or_interfering_smt_to_case_mm3': smt_intersections,
            'projected_courtyard_review': warnings,
            'keycap_registration': keycap_registration,
            'minimum_SMT_package_to_package_mm': spacings,
            'minimum_smt_or_port_envelope_to_switch_model': nearest_pairs(
                ((ref, s) for ref in [*smt, *port] for s in switches), a, bounds),
            'minimum_smt_to_case_mm': {k: min((v[k], ref) for ref, v in each.items()) for k in case},
            'each_smt_to_case_and_nearest_switch_mm': each,
            'c2_to_SW21_minimum_mm': round(a['C2'].distance(a['SW21']), 6),
            'minimum_keycap_to_upper_z_gap_at_3_05_mm_travel': round(key_gap, 6),
            'minimum_skirt_to_upper_z_gap_at_3_05_mm_travel': round(skirt_gap, 6),
            'keycap_stroke_to_upper': cap_motion,
            'keycap_to_switch_motion': 'keycap-motion.json',
            'unmodeled_hardware': 'Stabilizer sliders and wire have no released supplier assembly dimensions. Solder fillets and formed screw threads are not modeled.',
            'status': 'pass' if max([mismatch, *seated.values()]) <= INTERFERENCE_LIMIT
                      and spacings['mm'] > 0 and cap_motion['minimum_clearance_lower_bound_mm'] > 0 and
                      (warnings['minimum_mm'] is None or warnings['minimum_mm'] > 0) and
                      min(min(v['Upper'], v['Base'], v['switch_gap_mm']) for v in each.values()) > 0 else 'interference',
            'motion_and_socket_tolerances': 'USB-port-check.json'}


if __name__ == '__main__':
    result = measure()
    (REVIEW / 'assembly-check.json').write_text(json.dumps(result, indent=2) + '\n')
    raise SystemExit(0 if result['status'] == 'pass' else 1)
