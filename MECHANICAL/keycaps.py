"""Export the two custom cap solids and measure nominal motion against the PG1353 housing."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import cadquery as cq

from .model import components
from hardware_design import FRONT_LAYOUT, STABILIZER
from .inspection.geometry import near, require, solid, volume
from .inspection.keycap_fit import socket_fit
from .inspection.keycap_outline import measure_exterior, read_outlines, skirt_thickness

REVIEW = Path(__file__).resolve().parent / 'review'
TRAVEL = 3.05  # CPG1353S01D01-07 full travel 2.80 ± 0.25 mm.
LOWERED = .15  # Assembly-height sensitivity relative to the nominal fixed shell.
UNITS = (1, 3)


def cap_path(output, units):
    return output / f'Atelier65-keycap-{units}u.step'


def export_keycaps(output):
    """One STEP solid per cap size, with Z0 at the lower edge of its skirt."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    products = []
    for units in UNITS:
        path = cap_path(output, units)
        cap = components.keycap(units).translate((0, 0, -components.KEYCAP_SKIRT_Z))
        cq.exporters.export(cap, str(path))
        products.append(path)
    return products


def motion_against_fixed_housing(mover, housing):
    # For a pure translation, distance to a fixed body changes by at most the
    # translation length. Every intermediate pose is within half a step of one
    # sample, yielding a conservative lower bound for the entire stroke.
    step = .05
    increments = round(TRAVEL / step)
    offset_steps = round(LOWERED / step)
    # All three sampled stroke windows include the nominal bottomed pose.
    # Its exact distance supplies an upper bound on each window's minimum.
    # A larger bounding-box gap therefore cannot change the reported minimum.
    end_distances = {increments + shift: mover.translate((0, 0, -(increments + shift) * step)).distance(housing)
                     for shift in (0, offset_steps, 2 * offset_steps)}
    cutoff = end_distances[increments] + .001
    fixed = [(f, f.BoundingBox()) for f in housing.Faces()]
    moving = [(f, f.BoundingBox()) for f in mover.Faces()]
    nearby = [(i, j, a.zmin - b.zmax, b.zmin - a.zmax)
              for i, (_, a) in enumerate(moving) for j, (_, b) in enumerate(fixed)
              if max(a.xmin - b.xmax, b.xmin - a.xmax, a.ymin - b.ymax, b.ymin - a.ymax) < cutoff]
    samples = []
    for i in range(increments + 2 * offset_steps + 1):
        displacement = i * step
        pairs = [(m, f) for m, f, above, below in nearby if max(above - displacement, below + displacement) < cutoff]
        clearance = cutoff
        if i in end_distances:
            clearance = end_distances[i]
        elif pairs:
            parts, shell = (set(indices) for indices in zip(*pairs))
            mobile_faces = cq.Compound.makeCompound([moving[j][0] for j in parts]).translate((0, 0, -displacement))
            fixed_faces = cq.Compound.makeCompound([fixed[j][0] for j in shell])
            clearance = min(cutoff, mobile_faces.distance(fixed_faces))
        samples.append(clearance)
    require(near(volume(mover.intersect(housing)), 0), 'Solids overlap at the beginning of the stroke')
    def summarize(start):
        stroke = samples[start:start + increments + 1]
        minimum = min((gap, i) for i, gap in enumerate(stroke))
        return {'minimum_sampled_clearance_mm': round(minimum[0], 6),
                'minimum_sample_travel_mm': round(minimum[1] * step, 6),
                'continuous_clearance_lower_bound_mm': round(max(0., minimum[0] - step / 2), 6),
                'number_of_intervals': increments, 'sample_spacing_mm': step,
                'bottomed_exact_clearance_mm': round(stroke[-1], 6),
                'broadphase_limit_mm': cutoff, 'minimum_is_exact_at_samples': minimum[0] < cutoff}
    return summarize(0), summarize(offset_steps), summarize(2 * offset_steps)


def measure_keycaps(output):
    housing = components.switch_housing()
    slider = components.stem()
    references = read_outlines(FRONT_LAYOUT)
    slider_result, slider_lowered, _ = motion_against_fixed_housing(slider, housing)
    # Find the upper edge of the actual PG1353 15 mm mounting flange.
    flange_planes = [b.zmin for f in housing.Faces() if f.geomType() == 'PLANE'
                     and near((b := f.BoundingBox()).zlen, 0) and near(b.xlen, 15.) and near(b.ylen, 15.)]
    flange_top = max(flange_planes)
    results = {}
    for units in UNITS:
        path = cap_path(output, units)
        local = solid(path)
        size = local.BoundingBox()
        surface = measure_exterior(local, references[units])
        wall = skirt_thickness(local, surface)
        cap = local.translate((0, 0, components.KEYCAP_SKIRT_Z))
        central = socket_fit(cap, slider)
        motion, lowered, combined = motion_against_fixed_housing(cap, housing)
        bottomed_lip = surface['skirt_lip_z_mm'] + components.KEYCAP_SKIRT_Z - TRAVEL
        results[f'{units}u'] = {'step_sha256': sha256(path.read_bytes()).hexdigest(),
                                'xyz_size_mm': [round(v, 6) for v in (size.xlen, size.ylen, size.zlen)],
                                'lowest_solid_z_from_skirt_datum_mm': round(size.zmin, 6),
                                'outside_geometry': surface, 'cup_wall_and_crown': wall, 'central_socket_fit': central,
                                'cap_to_fixed_switch_housing': motion, 'cap_to_housing_lowered_0_15_mm': lowered,
                                'cap_to_housing_combined_0_30_mm': combined,
                                'bottomed_skirt_above_plate_mm': round(bottomed_lip, 6),
                                'bottomed_skirt_above_switch_flange_mm': round(bottomed_lip - flange_top, 6)}
        if units == 3:
            half_span = (STABILIZER.centers_x[1] - STABILIZER.centers_x[0]) / 2
            results['3u']['satellite_socket_geometry'] = [socket_fit(cap, slider, x) for x in (-half_span, half_span)]
    positive = all(r['cap_to_fixed_switch_housing']['continuous_clearance_lower_bound_mm'] > 0 and
                   r['cap_to_housing_lowered_0_15_mm']['continuous_clearance_lower_bound_mm'] > 0 and
                   r['outside_geometry']['pass'] and r['bottomed_skirt_above_switch_flange_mm'] > LOWERED for r in results.values())
    return {'units': 'mm', 'tested_travel_mm': [0.0, TRAVEL], 'layout_svg': str(FRONT_LAYOUT.relative_to(REVIEW.parents[1])),
            'layout_svg_sha256': sha256(FRONT_LAYOUT.read_bytes()).hexdigest(), 'caps': results,
            'slider_to_fixed_housing': slider_result,
            'height_sensitivity': {'lowered_by_mm': LOWERED,
                                   'combined_relative_offset_mm': 2 * LOWERED,
                                   'slider_vs_nominal_internal_housing_reference_only': slider_lowered,
                                   'scope': 'Translate moving parts 0.15 mm lower, or combine this with a 0.15 mm higher fixed shell. These are assembly-height sensitivity cases. Evaluate cap clearance over full travel. Unsectioned switch interiors are nominal.'},
            'basis': 'Reopened custom keycap STEP and nominal native switch geometry. Rigid vertical translation. The switched slider and cap translate together.',
            'scope': 'The four central retention fingers are measured before elastic deflection. Physical samples are required for insertion and pull force, molding variation, stabilizer sliders and wire, and tilted presses.',
            'status': 'pass' if positive and slider_result['continuous_clearance_lower_bound_mm'] > 0 else 'interference'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=REVIEW)
    choices = parser.add_mutually_exclusive_group()
    choices.add_argument('--measure-only', action='store_true', help='Measure previously exported caps')
    choices.add_argument('--export-only', action='store_true', help='Only write the STEP files')
    args = parser.parse_args()
    if not args.measure_only:
        export_keycaps(args.output)
    if not args.export_only:
        results = measure_keycaps(args.output)
        (args.output / 'keycap-motion.json').write_text(json.dumps(results, indent=2) + '\n')
        return 0 if results['status'] == 'pass' else 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
