"""Measure housing and PCB mating geometry from released STEP files."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from hardware_design import CLIP_SEAT_Z, PCB_SEAT_Z, PIN_MAP, STOCK_TOP, pcb_to_case
from MECHANICAL.inspection import enclosure, keybed
from MECHANICAL.model import base as base_spec
from MECHANICAL.model import upper as upper_spec
from MECHANICAL.inspection.geometry import circular_edges, contains, require, solid


def inspect(stp, bare_board, key_map, previous_upper=None):
    upper_path = stp / 'ATELIER65_UPPER.stp'
    base_path = stp / 'ATELIER65_BASE.stp'
    paths = (upper_path, base_path, bare_board)
    upper, base, board = (solid(p) for p in paths)
    upper_faces = upper.Faces()
    board_rings = circular_edges(board)
    installed = board.translate((*pcb_to_case(0, 0), PCB_SEAT_Z))
    apertures, shoulders, profiles = keybed.switch_apertures(upper, upper_faces, board_rings, key_map)
    lower_corners, controller = keybed.controller_pocket(upper, apertures, profiles)
    screws = enclosure.screw_axes(upper, base, board_rings)
    guides = keybed.stabilizer_guides(upper)
    indicator = keybed.indicator_pocket(upper_faces, upper)
    base_material = contains(base)
    wire_x, wire_y = base_spec.WIRE_SLOT_CENTER
    wire_floor = base_spec.WIRE_SLOT_FLOOR
    require(base_material(wire_x, wire_y, wire_floor - .01) and not base_material(wire_x, wire_y, wire_floor + .01),
            f'Space-bar wire channel floor must be at Z={wire_floor}')
    result = {
        'record_type': 'CAD dimensional inspection of released STEP solids',
        'units': 'mm', 'source_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (*paths, key_map)},
        'top_plane_z': STOCK_TOP, 'switch_clip_ledge_z': CLIP_SEAT_Z,
        'plate_at_switch_clips': round(STOCK_TOP - CLIP_SEAT_Z, 5),
        'switch_apertures': apertures, 'quarter_arcs_measured': sum(len(a['four_corner_radii_mm']) for a in apertures),
        'clip_shoulder_pairs': shoulders,
        'controller_lower_switch_rounds': lower_corners, 'controller_pocket': controller,
        **enclosure.walls(upper, base, installed, upper_faces),
        'screw_positions_aligned_to_pcb': screws, 'base_boss_od': base_spec.BOSS_DIAMETER, 'base_boss_seat_z': PCB_SEAT_Z,
        'base_through_bore': base_spec.BORE_DIAMETER, 'base_countersink_major_diameter': base_spec.COUNTERSINK_DIAMETER, 'base_countersink_angle_deg': 90,
        'upper_tap': 'M1.6 x 0.35', 'upper_pilot_diameter': upper_spec.PILOT_DIAMETER, 'upper_pilot_floor_z': upper_spec.PILOT_FLOOR_Z,
        'spacebar_wire_channels': 1, 'spacebar_wire_channel_floor_z': wire_floor, 'stabilizer_apertures': len(guides),
        'stabilizer_guides': guides, 'indicator_pocket': indicator,
        'indicator_aperture_diameter': indicator['light_bore_diameter_mm'],
        'indicator_pocket_ceiling_z': indicator['ceiling_z_mm'],
        'usb_main_board_clearances': enclosure.pcb_slot(board),
        'usb_sidewall_through_profile': enclosure.rear_profile(upper, base, upper_faces),
    }
    if previous_upper:
        result['stabilizer_material_comparison'] = {
            'reference_upper_sha256': hashlib.sha256(previous_upper.read_bytes()).hexdigest(),
            'revised_upper_sha256': result['source_sha256'][upper_path.name],
            'stabilizer_guides': keybed.stabilizer_comparison(solid(previous_upper), upper),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stp', type=Path, default=HERE / 'STP')
    parser.add_argument('--bare-board', type=Path, default=HERE / 'review/Atelier65-Bare-PCB.step')
    parser.add_argument('--key-map', type=Path, default=PIN_MAP)
    parser.add_argument('--previous-upper', type=Path, help='Previous upper STEP for the stabilizer material comparison')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = inspect(args.stp, args.bare_board, args.key_map, args.previous_upper)
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(f"{len(result['switch_apertures'])} apertures, {result['quarter_arcs_measured']} quarter circles, "
          f"{len(result['screw_positions_aligned_to_pcb'])} screws, sidewall profile verified")


if __name__ == '__main__':
    main()
