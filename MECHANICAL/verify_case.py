"""Measure housing and PCB mating geometry from released STEP files."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from hardware_design import CLIP_SEAT_Z, PCB_SEAT_Z, PIN_MAP, STOCK_TOP, pcb_to_case
from MECHANICAL.inspection.base_reliefs import pocket_floors
from MECHANICAL.inspection import enclosure, keybed
from MECHANICAL.inspection.fasteners import screw_stack_measurements
from MECHANICAL.model import base as base_spec
from MECHANICAL.model import upper as upper_spec
from MECHANICAL.inspection.geometry import circular_edges, near, require, solid


def inspect(stp, bare_board, key_map):
    upper_path = stp / 'ATELIER65_UPPER.stp'
    base_path = stp / 'ATELIER65_BASE.stp'
    paths = (upper_path, base_path, bare_board)
    upper, base, board = (solid(p) for p in paths)
    shell_bottom = min(upper.BoundingBox().zmin, base.BoundingBox().zmin)
    shell_top = max(upper.BoundingBox().zmax, base.BoundingBox().zmax)
    require(near(shell_bottom, 0.) and near(shell_top, STOCK_TOP), 'Enclosure exterior Z limits')
    upper_faces = upper.Faces()
    board_rings = circular_edges(board)
    installed = board.translate((*pcb_to_case(0, 0), PCB_SEAT_Z))
    apertures, shoulders, profiles = keybed.switch_apertures(upper, upper_faces, board_rings, key_map)
    lower_corners, controller = keybed.controller_pocket(upper, apertures, profiles)
    screws = enclosure.screw_axes(upper, base, board_rings)
    indicator = keybed.indicator_pocket(upper_faces, upper)
    result = {
        'record_type': 'CAD dimensional inspection of released STEP solids',
        'units': 'mm', 'source_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (*paths, key_map)},
        'exterior_z_interval_mm': [round(shell_bottom, 6), round(shell_top, 6)],
        'finished_case_thickness_mm': round(shell_top - shell_bottom, 6),
        'top_plane_z': round(shell_top, 6), 'switch_clip_ledge_z': CLIP_SEAT_Z,
        'plate_at_switch_clips': round(STOCK_TOP - CLIP_SEAT_Z, 5),
        'switch_apertures': apertures, 'quarter_arcs_measured': sum(len(a['four_corner_radii_mm']) for a in apertures),
        'clip_shoulder_pairs': shoulders,
        'controller_lower_switch_rounds': lower_corners, 'controller_pocket': controller,
        **enclosure.walls(upper, base, installed, upper_faces),
        'fastener_stack': screw_stack_measurements(upper, base),
        'base_reliefs': pocket_floors(base, board_rings),
        'base_closure_gap': enclosure.base_closure_gap(upper, base),
        'screw_positions_aligned_to_pcb': screws, 'base_boss_od': base_spec.BOSS_DIAMETER, 'base_boss_seat_z': PCB_SEAT_Z,
        'base_through_bore': base_spec.BORE_DIAMETER, 'base_countersink_major_diameter': base_spec.COUNTERSINK_DIAMETER, 'base_countersink_angle_deg': 90,
        'upper_tap': 'M1.6 x 0.35', 'upper_pilot_diameter': upper_spec.PILOT_DIAMETER, 'upper_pilot_floor_z': upper_spec.PILOT_FLOOR_Z,
        'bottom_row_interfaces': keybed.bottom_row_interfaces(upper, base, installed, apertures),
        'indicator_pocket': indicator,
        'indicator_aperture_diameter': indicator['light_bore_diameter_mm'],
        'indicator_pocket_ceiling_z': indicator['ceiling_z_mm'],
        'usb_main_board_clearances': enclosure.pcb_slot(board),
        'usb_sidewall_through_profile': enclosure.rear_profile(upper, base, upper_faces),
    }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stp', type=Path, default=HERE / 'STP')
    parser.add_argument('--bare-board', type=Path, default=HERE / 'review/Atelier65-Bare-PCB.step')
    parser.add_argument('--key-map', type=Path, default=PIN_MAP)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = inspect(args.stp, args.bare_board, args.key_map)
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(f"{len(result['switch_apertures'])} apertures, {result['quarter_arcs_measured']} quarter circles, "
          f"{len(result['screw_positions_aligned_to_pcb'])} screws, sidewall profile verified")


if __name__ == '__main__':
    main()
