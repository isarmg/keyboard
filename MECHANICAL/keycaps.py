"""Export the two custom cap solids and measure nominal motion against the PG1353 housing."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import cadquery as cq

from .model import components

REVIEW = Path(__file__).resolve().parent / 'review'
TRAVEL = 3.05  # CPG1353S01D01-07 full travel 2.80 ± 0.25 mm.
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
    increments = 32
    step = TRAVEL / increments
    minimum = min((housing.distance(mover.translate((0, 0, -i * step))), i)
                  for i in range(increments + 1))
    return {'minimum_sampled_clearance_mm': round(minimum[0], 6),
            'minimum_sample_travel_mm': round(minimum[1] * step, 6),
            'continuous_clearance_lower_bound_mm': round(minimum[0] - step / 2, 6),
            'number_of_intervals': increments, 'sample_spacing_mm': round(step, 8)}


def measure_keycaps(output):
    housing = components.switch_housing()
    slider = components.stem()
    slider_result = motion_against_fixed_housing(slider, housing)
    results = {}
    for units in UNITS:
        path = cap_path(output, units)
        shape = cq.importers.importStep(str(path)).val()
        solid, = shape.Solids()
        size = solid.BoundingBox()
        cap = solid.translate((0, 0, components.KEYCAP_SKIRT_Z))
        center_gap = cap.distance(slider)
        motion = motion_against_fixed_housing(cap, housing)
        results[f'{units}u'] = {'step_sha256': sha256(path.read_bytes()).hexdigest(),
                                'xyz_size_mm': [round(v, 6) for v in (size.xlen, size.ylen, size.zlen)],
                                'central_socket_to_slider_clearance_mm': round(center_gap, 6),
                                'cap_to_fixed_switch_housing': motion,
                                'bottomed_skirt_above_plate_mm': round(size.zmin + components.KEYCAP_SKIRT_Z - TRAVEL, 6)}
    positive = all(r['cap_to_fixed_switch_housing']['continuous_clearance_lower_bound_mm'] > 0 and
                   r['central_socket_to_slider_clearance_mm'] > 0 and
                   r['bottomed_skirt_above_plate_mm'] > 0 for r in results.values())
    return {'units': 'mm', 'tested_travel_mm': [0.0, TRAVEL], 'caps': results,
            'slider_to_fixed_housing': slider_result,
            'basis': 'Reopened custom keycap STEP and nominal native switch geometry. Rigid vertical translation. The switched slider and cap translate together.',
            'scope': 'Includes the central switch and skirt. Supplier latch ribs, pull force, molding variation, stabilizer sliders/wire and tilted presses require physical samples.',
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
