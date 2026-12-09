"""Measure USB-C insertion and gauge fit from the released STEP. Run as python -m MECHANICAL.verify_usb."""
import json
import re

import cadquery as cq
import hardware_design as design
from .inspection.installation import (PITCH, PIVOT, SETBACK, board_envelopes, enclosing_box, lift,
                                      obround, rotation_bound, slide_box, swing_box, tilt)
from .inspection.geometry import rounded_rectangle
from .model.components import box
from .verify_assembly import (BOARD, HOUSING, INTERFERENCE_LIMIT, REVIEW, compound, digest,
                              intersection_volume, lower_bound, step_parts)


def measure():
    source = REVIEW / 'Atelier65-Assembly.step'
    parts = step_parts(source)
    upper, base, pcb = (parts[k] for k in ('Upper','Base','PCB'))
    shell = parts['J1_shell']
    socket = compound(v for k,v in parts.items() if k.startswith('J1_'))
    sockets = [parts[k] for k in ('J1_fork_left','J1_fork_right','J1_contacts')]
    smt = {k:v for k,v in parts.items() if re.fullmatch(r'(?:C|R|LED|U|FB|Y)\d+',k)}
    x, _, z = PIVOT
    wall = upper.BoundingBox().ymax
    size = shell.BoundingBox()
    face_y = size.ymax
    # Isolate the unbroken machined side wall near the opening. The crop
    # boundaries lie outside every checked shell and therefore cannot hide a hit.
    case = upper.intersect(box(x-8,x+8,82,wall+1,-1,design.STOCK_TOP+1))
    max_shell = obround(9.01,3.21,1.40,face_y-8.65,face_y)
    insertion = tilt(obround(9.01,3.21,1.40,face_y-8.65-SETBACK,face_y))
    nominal = tilt(obround(size.xlen,size.zlen,1.46,size.ymin-SETBACK,face_y))
    local_checks = {'upper_to_base': (case,base), 'seated_socket_to_upper': (socket,case),
                    'seated_socket_to_base': (socket,base), 'seated_max_shell_to_upper': (max_shell,case),
                    'seated_max_shell_to_base': (max_shell,base),
                    'maximum_shell_pitched_raise': (lift(tilt(enclosing_box(max_shell).translate((0,-SETBACK,0)))),case),
                    'maximum_shell_pitched_insertion': (insertion,case)}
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
    rotation = rotation_bound(max_shell,case,resolution=.0005)
    print('Gauge rotation',rotation,flush=True)
    measured = {'width': size.xlen,'height':size.zlen, 'y':face_y}
    plane = cq.Workplane('XZ',origin=(0,97,0)).newObject([case]).section().val()
    openings = [w for w in plane.Wires() if abs(w.BoundingBox().xlen - design.USB.opening_width)<.1]
    opening, = openings
    extent, radii = rounded_rectangle(opening,design.USB.opening_width,design.USB.opening_height,
                                      design.USB.opening_radius,'USB at Y97',('x','z'))
    for name, sweep in board_envelopes(pcb).items():
        record(name,(upper,sweep))
    smt_rotation = {}
    for label,objects in [('usb_tails',sockets),('smt',smt.values())]:
        sweeps = {'pitched_raise': (lift(tilt(enclosing_box(o).translate((0,-SETBACK,0)))) for o in objects),
                  'pitched_insertion': (slide_box(o) for o in objects),
                  }
        for phase, shapes in sweeps.items():
            record(f'{label}_{phase}',(upper,compound(shapes)))
        if label == 'usb_tails':
            record('usb_tails_final_swing', (upper,compound(swing_box(o) for o in objects)))
        else:
            # A tilted part is low when it moves back in Y. Bounding Y and Z
            # independently can touch the wall at a position the part never reaches.
            # Certify those broad-phase candidates by the true rotating solid.
            boxes = {ref:swing_box(obj) for ref,obj in smt.items()}
            hits = upper.intersect(compound(boxes.values()),tol=1e-7).Solids()
            candidates = [k for k,b in boxes.items() if any(
                lower_bound(b.BoundingBox(),hit.BoundingBox()) < 1e-6 for hit in hits)]
            for ref in candidates:
                b = boxes[ref].BoundingBox()
                crop = box(b.xmin-1,b.xmax+1,b.ymin-1,b.ymax+1,b.zmin-1,b.zmax+1)
                smt_rotation[ref] = rotation_bound(smt[ref],upper.intersect(crop))
                print('SMT rotation', ref, smt_rotation[ref], flush=True)
            if all(item['status'] == 'pass' for item in smt_rotation.values()):
                volumes['smt_final_swing'] = 0.0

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
    centered_clearance = insertion.distance(case)
    # Quantify permitted axial flush offsets separately; transverse axis and fixture
    # position tolerances have no manufacturer guarantee in this mechanical model.
    flush_sensitivity = {}
    for dy in (-.10, .10):
        shifted = insertion.translate((0,dy,0))
        flush_sensitivity[str(dy)] = {'clearance_mm': round(shifted.distance(case),6),
                                      'interference_mm3': round(intersection_volume(shifted,case),9)}
    return {
        'units': 'mm', 'pcb_sha256': digest(BOARD), 'source_assembly_sha256': digest(source),
        'housing_sha256': {p.name: digest(p) for p in (HOUSING/'ATELIER65_UPPER.stp',HOUSING/'ATELIER65_BASE.stp')},
        'socket_mpn': design.USB.mpn, 'gauge_source': 'Hongkang drawing A0-06-002-A/0; drawing envelope plus modeled shell corner radii.',
        'mouth_center_case_xyz': [round((size.xmin+size.xmax)/2,6),round(face_y,6),round((size.zmin+size.zmax)/2,6)],
        'rear_wall_y': round(wall,6), 'metal_mouth_to_wall_nominal': round(measured['y']-wall,6),
        'assembled_flush_acceptance': [-.10,.10], 'nominal_shell_w_h': [round(measured[k],6) for k in ('width','height')],
        'rear_sidewall_through_opening_width_height': extent, 'four_profile_radii': radii,
        'minimum_nominal_shell_to_upper_mm': round(shell.distance(case),6),
        'flat_base_rear_edge_y': round(base.BoundingBox().ymax,6), 'socket_shell_to_flat_base_minimum': round(shell.distance(base),6),
        'max_socket_envelope_to_nominal_flat_base_minimum': round(max_shell.distance(base),6),
        'pcb_slot_width': round(right-left,6), 'pcb_slot_wall_x_mm':[round(left,6),round(right,6)],
        'pcb_root_y_mm': round(root_y,6), 'pcb_to_body_root_gap': round(insert_gap,6),
        'left_right_pcb_to_shell_mm':[round(size.xmin-left,6),round(right-size.xmax,6)],
        'centered_each_side_at_min_slot_and_max_shell_width_mm':round((right-left-.05-9.01)/2,6),
        'max_socket_envelope_w_h_l':[9.01,3.21,8.65], 'max_gauge_corner_radius_assumption_mm':1.40,
        'check_plug_shell_w_h_insertion':[8.28,2.43,6.40], 'minimum_modeled_overmold_gap':round(min(plug_gap),6),
        'installation_motion':{'pitch_deg':PITCH,'initial_axial_setback_mm':SETBACK,'axis_yz_mm':list(PIVOT[1:]),
            'vertical_lift_mm':10.0, 'smt_placements':len(smt), 'socket_rotation':rotation,
            'smt_rotation_refined_from_bounding_boxes': smt_rotation,
            'pitched_insertion_maximum_shell_to_minimum_opening_mm':round(centered_clearance,6),
            'pitched_insertion_nominal_shell_to_minimum_opening_mm':round(nominal.distance(case),6),
            'maximum_shell_pitched_insertion_at_axial_offsets_mm':flush_sensitivity},
        'interference_mm3':volumes, 'intersection_limit_mm3': INTERFERENCE_LIMIT,
        'status': 'pass' if max(volumes.values()) <= INTERFERENCE_LIMIT and rotation['status']=='pass'
                  and all(r['status']=='pass' for r in smt_rotation.values())
                  and centered_clearance>0 and abs(face_y-wall)<=.10 else 'interference',
        'scope':'Finished minimum hole, centered 3.2 degree fixture path. Complete PCB and fitted SMT checked against the upper with the base removed. Gauges bound shell width, height and length; supplier does not tolerance the assumed corner radius. Positive clearance under the stated conditions does not certify an unspecified assembly-position, angle or burr tolerance. Plug shell checks the housing and metal shield. Internal contact mating, real cable overmolds, loaded shell retention and actual flushness require physical measurements.'
    }


if __name__ == '__main__':
    result = measure()
    (REVIEW/'USB-port-check.json').write_text(json.dumps(result,indent=2)+'\n')
    raise SystemExit(0 if result['status']=='pass' else 1)
