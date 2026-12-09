"""Measure USB-C insertion and gauge fit from the released STEP. Run as python -m MECHANICAL.verify_usb."""
import re

import cadquery as cq
import hardware_design as design
from .inspection.installation import (ANGLE_ERROR, BOARD_REGISTRATION, BOARD_THICKNESS_TOLERANCE,
                                      PIVOT, SHELL_REGISTRATION,
                                      STATIONS, board_boxes, fixture_poses, obround,
                                      shell_clearance, swept_box)
from .inspection.geometry import rounded_rectangle
from .inspection.usb_mount import mounting_ears, rear_wall_sections
from .model.components import box
from .inspection.files import AssemblyFiles, inspect_cli
from .verify_assembly import (INTERFERENCE_LIMIT, compound, digest,
                              intersection_volume, step_parts)


def measure(files=AssemblyFiles()):
    """Check insertion and USB mating against this assembly and housing."""
    source = files.review / 'Atelier65-Assembly.step'
    parts = step_parts(source)
    upper, base, pcb = (parts[k] for k in ('Upper','Base','PCB'))
    shell = parts['J1_shell']
    socket = compound(v for k,v in parts.items() if k.startswith('J1_'))
    tails = [parts[k] for k in ('J1_fork_left','J1_fork_right','J1_contacts')]
    smt = {k:v for k,v in parts.items() if re.fullmatch(r'(?:C|R|LED|U|FB|Y)\d+',k)}
    x, _, z = PIVOT
    wall = upper.BoundingBox().ymax
    size = shell.BoundingBox()
    face_y = size.ymax
    # Isolate the unbroken machined side wall near the opening. The crop
    # boundaries lie outside every checked shell and therefore cannot hide a hit.
    case = upper.intersect(box(x-8,x+8,82,wall+1,-1,design.STOCK_TOP+1))
    max_shell = obround(9.01,3.21,1.40,face_y-8.65,face_y)
    local_checks = {'upper_to_base': (case,base), 'seated_socket_to_upper': (socket,case),
                    'seated_socket_to_base': (socket,base), 'seated_max_shell_to_upper': (max_shell,case),
                    'seated_max_shell_to_base': (max_shell,base)}
    plug_gap = []
    for angle in (0,180):
        plug = obround(8.28,2.43,1.15,face_y-6.40,face_y+8.).rotate((x,0,z),(x,1,z),angle)
        mold = box(x-6.425,x+6.425,face_y+.11,face_y+14.,z-3.50,z+3.50)
        for k,s in [('upper',case),('base',base),('shield',shell)]:
            local_checks[f'plug_{angle}_{k}'] = plug,s
        for k,s in [('upper',case),('base',base)]:
            local_checks[f'overmold_{angle}_{k}'] = mold,s
            plug_gap.append(mold.distance(s))
    volumes = {}
    def record(name, pair):
        volumes[name] = round(intersection_volume(*pair),9)
        print(name, volumes[name], flush=True)
    for name,pair in local_checks.items():
        record(name,pair)
    measured = {'width': size.xlen,'height':size.zlen, 'y':face_y}
    inspected_profiles = []
    for y in (design.USB.inner_y+.01, (design.USB.inner_y+wall)/2, wall-.01):
        cut = cq.Workplane('XZ',origin=(0,y,0)).newObject([case]).section().val()
        opening, = [w for w in cut.Wires() if abs(w.BoundingBox().xlen-design.USB.opening_width)<.1]
        extent, radii = rounded_rectangle(opening,design.USB.opening_width,design.USB.opening_height,
                                          design.USB.opening_radius,f'USB at Y{y:.3f}',('x','z'))
        inspected_profiles.append({'y_mm':round(y,6),'width_height_mm':extent,'corner_radii_mm':radii})
    # The shell gauge must enclose the installed metal and both moulded inserts.
    housed = compound(parts[k] for k in ('J1_shell','J1_insert','J1_tongue'))
    volumes['J1_outside_maximum_gauge'] = round(sum(
        s.Volume() for s in housed.cut(max_shell,tol=1e-7).Solids()),9)
    poses = fixture_poses()
    schedule = [[round(p.angle,4),round(p.y,6),round(p.z,6)] for p in poses]
    checks = {}
    mx, my, mz = SHELL_REGISTRATION
    for label, dimensions, error in (
        ('nominal', (size.xlen,size.zlen,1.46,size.ymin,face_y),0.),
        ('purchasing_maximum', (9.01,3.21,1.40,face_y-8.65,face_y),0.),
        ('purchasing_maximum_at_020_transverse',
         (9.01+.040,3.21+.040,1.40,face_y-8.65-my,face_y+my),ANGLE_ERROR),
        ('purchasing_maximum_with_registration',
         (9.01+2*mx,3.21+2*mz,1.40,face_y-8.65-my,face_y+my),ANGLE_ERROR)):
        checks[label] = shell_clearance(dimensions,case,poses,angle_error=error)
        print(label, checks[label],flush=True)
    # Continuous swept hulls retain Y-Z correlation. Split the PCB edge at rounded corners.
    groups = {'PCB':board_boxes(pcb), 'SMT':list(smt.values()), 'J1_tails':tails}
    for i,(a,b) in enumerate(zip(poses,poses[1:])):
        for label, solids in groups.items():
            swept = compound(swept_box(s,a,b,connector=(label=="J1_tails")) for s in solids)
            record(f'phase_{i}_{label}',(swept,upper))

    # The board notch is open at +Y. Find its two walls by intersecting the
    # released PCB with a line crossing a straight segment, just behind the sockets.
    y_cut = 93.
    board_section = cq.Workplane('XZ',origin=(0,y_cut,0)).newObject([pcb]).section().val()
    left, right = max(w.BoundingBox().xmax for w in board_section.Wires() if w.BoundingBox().xmax < x), min(
        w.BoundingBox().xmin for w in board_section.Wires() if w.BoundingBox().xmin > x)
    root_faces = [f.BoundingBox().ymax for f in pcb.Faces()
                  if f.BoundingBox().ylen < 2e-6 and f.BoundingBox().xmin < x < f.BoundingBox().xmax
                  and f.BoundingBox().ymax < y_cut]
    root_y = max(root_faces)
    insert_gap = parts['J1_insert'].BoundingBox().ymin - root_y
    ears = mounting_ears(files.board,pcb,parts)
    covered = all(face['fork_section_on_land_at_050_mm2']>0
                  for ear in ears.values() for face in ear.values())
    return {
        'finished_bore_sections':inspected_profiles,
        'rear_wall_centerline_sections':rear_wall_sections(case,face_y),
        'shield_mounting_ears':ears, 'units': 'mm', 'pcb_sha256': digest(files.board), 'source_assembly_sha256': digest(source),
        'housing_sha256': {p.name: digest(p) for p in (files.housing/'ATELIER65_UPPER.stp',files.housing/'ATELIER65_BASE.stp')},
        'socket_mpn': design.USB.mpn, 'gauge_source': 'Hongkang drawing A0-06-002-A/0; drawing envelope plus modeled shell corner radii.',
        'mouth_center_case_xyz': [round((size.xmin+size.xmax)/2,6),round(face_y,6),round((size.zmin+size.zmax)/2,6)],
        'rear_wall_y': round(wall,6), 'metal_mouth_to_wall_nominal': round(measured['y']-wall,6),
        'assembled_flush_acceptance': [-.10,.10], 'nominal_shell_w_h': [round(measured[k],6) for k in ('width','height')],
        'rear_sidewall_through_opening_width_height': inspected_profiles[1]['width_height_mm'],
        'four_profile_radii': inspected_profiles[1]['corner_radii_mm'],
        'minimum_nominal_shell_to_upper_mm': round(shell.distance(case),6),
        'flat_base_rear_edge_y': round(base.BoundingBox().ymax,6), 'socket_shell_to_flat_base_minimum': round(shell.distance(base),6),
        'max_socket_envelope_to_nominal_flat_base_minimum': round(max_shell.distance(base),6),
        'pcb_slot_width': round(right-left,6), 'pcb_slot_wall_x_mm':[round(left,6),round(right,6)],
        'pcb_root_y_mm': round(root_y,6), 'pcb_to_body_root_gap': round(insert_gap,6),
        'left_right_pcb_to_shell_mm':[round(size.xmin-left,6),round(right-size.xmax,6)],
        'centered_each_side_at_min_slot_and_max_shell_width_mm':round((right-left-.05-9.01)/2,6),
        'max_socket_envelope_w_h_l':[9.01,3.21,8.65], 'max_gauge_corner_radius_assumption_mm':1.40,
        'check_plug_shell_w_h_insertion':[8.28,2.43,6.40], 'minimum_modeled_overmold_gap':round(min(plug_gap),6),
        'installation_motion':{
            'fixture':'Linear interpolation in all three axes: rotate about fixed case X-axis, then translate in case Y,Z.',
            'fixed_pivot_xyz_mm':list(PIVOT), 'setpoints_pitch_deg_y_mm_z_mm':schedule,
            'axial_setbacks_mm_after_raise':[step[0] for step in STATIONS],
            'residual_pitch_tolerance_deg':ANGLE_ERROR, 'fixture_minimum_actual_pitch_deg':0.,
            'shell_registration_xyz_local_plus_minus_mm':list(SHELL_REGISTRATION),
            'board_and_SMT_registration_xyz_case_plus_minus_mm':list(BOARD_REGISTRATION),
            'independent_finished_board_thickness_plus_minus_mm':BOARD_THICKNESS_TOLERANCE,
            'smt_placements':len(smt), 'shell_continuous_clearance':checks,
            'method':'Shell: enclosing midpoint-frame translations plus arc displacement. Board: outer contour bands. Board/SMT/tails: convex hull of endpoint bounds plus arc sagitta, pitch error and registration. The base is fitted later.'},
        'interference_mm3':volumes, 'intersection_limit_mm3': INTERFERENCE_LIMIT,
        'status': 'pass' if covered and max(volumes.values()) <= INTERFERENCE_LIMIT
                  and all(item['status']=='pass' for item in checks.values())
                  and abs(face_y-wall)<=.10 else 'interference',
        'scope':'Case nominal STEP is the smallest permitted finished bore; incoming shell must fit maximum silhouette, including untoleranced corners. Fixture offsets combine all dynamic errors including solder placement, flatness, part variant and setup; accepted longitudinal shell displacement includes assembled flush tolerance. Proof excludes burrs and loads. Actual cable overmolds, contact performance, fixture capability, load retention and flushness require first-article measurements.'
    }


if __name__ == '__main__':
    raise SystemExit(inspect_cli(measure, 'USB-port-check.json'))
