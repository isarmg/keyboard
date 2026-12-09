"""Inspect the native half-shield USB assembly, solder attachments and insertion fixture."""
from itertools import pairwise
import re

import cadquery as cq
import hardware_design as design
from .inspection.files import AssemblyFiles, inspect_cli
from .inspection.geometry import near, require, rounded_rectangle, volume
from .inspection.installation import (ANGLE_ERROR, BOARD_REGISTRATION, BOARD_THICKNESS_TOLERANCE,
                                     LEVEL_APPROACH, PIVOT, SHELL_REGISTRATION,
                                     board_boxes, fixture_poses, obround, shell_clearance, swept_box)
from .inspection.usb_mount import mating_lip, shield_stakes, rear_wall_sections
from .inspection.usb_tails import solder_lands
from .inspection.usb_low_board import low_board_fit
from .inspection.film_motion import assess as film_motion
from .model.components import box
from .verify_assembly import INTERFERENCE_LIMIT, compound, digest, intersection_volume, step_parts


def check_plug(parts, wall, base, entry, stop):
    """USB-IF R2.5 Fig 3-12. Separate the plug OD gauge from its open tongue socket."""
    u = design.USB
    x,z = u.x,u.center_z
    # The selected R1.00 physical gauge profile is part of this product's fit
    # test. USB-IF defines the limiting width and height on p66.
    probe = obround(8.28,2.43,1.00,stop,entry+8.)
    # Minimum widths and heights and the shorter deep section from Fig. 3-12,
    # sections A/C and detail G. Omit compliant contacts from the rigid gauge.
    front = box(x-6.805/2,x+6.805/2,stop-.01,stop+1.545,z-1.275/2,z+1.275/2)
    main = box(x-6.805/2,x+6.805/2,stop+1.545,entry+8.01,z-.775/2,z+.775/2)
    # Detail G specifies 2× C0.13±0.05 at 45° on the internal shoulder.
    # At the minimum chamfer a .08 mm ramp lies on the narrow-hole side.
    ramp = cq.Solid.makeLoft([cq.Workplane('XZ',origin=(x,stop+depth,z)).rect(6.805,h).val()
                              for depth,h in ((1.545,.935),(1.625,.775))],ruled=True)
    rigid = probe.cut(front,main,ramp)
    molded = box(x-6.425,x+6.425,stop+6.51,entry+14.,z-3.50,z+3.50)
    result = {}
    innards = compound(parts[n] for n in ('J1_housing','J1_midplate','J1_contacts'))
    for angle in (0,180):
        exterior = probe.rotate((x,0,z),(x,1,z),angle)
        tongue_gauge = rigid.rotate((x,0,z),(x,1,z),angle)
        row = {'plug_to_upper_mm3':volume(exterior.intersect(wall)),
               'plug_to_base_mm3':volume(exterior.intersect(base)),
               'plug_to_shield_mm3':volume(exterior.intersect(parts['J1_shell'])),
               'tongue_to_rigid_socket_gauge_mm3':volume(tongue_gauge.intersect(innards))}
        result[str(angle)]={k:round(v,8) for k,v in row.items()}
    return {'effective_depth_mm':round(entry-stop,5),'nominal_overmold_standoff_mm':round(molded.distance(wall),5),
            'minimum_exposed_plug_shell_mm':6.51,'minimum_standoff_at_6_40_depth_mm':.11,
            'plug_maximum_width_height_mm':[8.28,2.43],'project_corner_radius_mm':1.,
            'minimum_plug_socket_width_mm':6.805,'nose_and_tongue_slot_heights_mm':[1.275,.775],
            'wide_nose_depth_mm':1.545,'minimum_internal_lead_chamfer_mm':.08,'intersections_by_orientation':result,
            'scope':'Rigid dimensional gauges. Verify the spring contact zone, side latches, force, tolerance and actual cable shells on first articles.'}


def read_slot(pcb, shell, housing):
    """Use only the socket material between the PCB surfaces to measure its cutout."""
    u = design.USB
    y = (u.board_edge_y + u.slot_root_y) / 2
    wires = cq.Workplane('XZ', origin=(0, y, 0)).newObject([pcb]).section().val().Wires()
    bounds = [wire.BoundingBox() for wire in wires]
    left = max(b.xmax for b in bounds if b.xmax < u.x)
    right = min(b.xmin for b in bounds if b.xmin > u.x)
    laminate = pcb.BoundingBox()
    slab = box(left-1, right+1, y-12, u.outer_y+1, laminate.zmin, laminate.zmax)
    submerged = compound([shell, housing]).intersect(slab).BoundingBox()
    gaps = [submerged.xmin-left, right-submerged.xmax]
    require(all(near(gap, u.side_clearance) for gap in gaps), 'USB shell-to-slot lateral gaps')

    # The central flat is deeper than the two shoulders below the rear stakes.
    # Read the real routed planes on the central and lateral spans independently.
    flats = [f.BoundingBox() for f in pcb.Faces() if f.geomType() == 'PLANE']
    roots = []
    for x in (u.x, u.x-4.35, u.x+4.35):
        roots.append(max(b.ymax for b in flats if b.ylen < 2e-6 and b.xmin < x < b.xmax
                         and b.ymax < y and b.zlen > design.BOARD_THICKNESS-.01))
    root_gaps = [submerged.ymin-root for root in roots]
    require(near(roots[0], u.slot_root_y) and near(root_gaps[0], u.root_clearance)
            and all(near(gap, u.root_shoulder_clearance) for gap in root_gaps[1:]),
            f'USB shell-to-slot rear gaps {root_gaps}')
    return {'section_y_mm': round(y,5), 'walls_x_mm': [round(left,5), round(right,5)],
            'slot_width_mm': round(right-left,5), 'closed_shield_to_slot_sides_mm': [round(g,5) for g in gaps],
            'root_y_mm': round(roots[0],5), 'root_gap_mm': round(root_gaps[0],5),
            'shoulder_y_mm': [round(v,5) for v in roots[1:]],
            'shoulder_clearance_mm': [round(v,5) for v in root_gaps[1:]]}


def verify_source_part(path, parts):
    """Check the entire purchased STEP, including orientation, against the assembly."""
    u = design.USB
    local = step_parts(path)
    installed = {key: value for key, value in parts.items() if key.startswith('J1_')}
    require(local.keys() == installed.keys(), 'Assembly and source differ in connector subparts')
    for name, product in local.items():
        a = installed[name]
        b = product.translate((u.x, u.outer_y, design.BOARD_TOP_Z + u.mount_standoff))
        # Cut only the small socket subpart. Check both directions so no metal
        # can be silently added or removed when nesting the supplier reconstruction.
        require(abs(a.Volume() - b.Volume()) < 1e-5 and volume(a.cut(b)) < 1e-6,
                f'{name} not in its source STEP orientation and position')
    return sorted(local)


def measure(files=AssemblyFiles()):
    """Check both plug orientations, native PCB registration and fixture travel."""
    u=design.USB
    source=files.review/'Atelier65-Assembly.step'
    parts=step_parts(source)
    upper,base,pcb=[parts[n] for n in ('Upper','Base','PCB')]
    x,z=u.x,u.center_z
    case=upper.intersect(box(x-13,x+13,82,u.outer_y+1,-1,design.STOCK_TOP+1))
    rear_base=base.intersect(box(x-13,x+13,82,u.outer_y+1,-1,design.STOCK_TOP+1))
    socket=compound(v for n,v in parts.items() if n.startswith('J1_'))
    shell=parts['J1_shell']
    jacket=parts['J1_outer_shell']
    hood_y,rim=mating_lip(shell)
    entry=upper.BoundingBox().ymax
    tip=parts['J1_housing'].BoundingBox().ymax
    require(near(entry,u.outer_y) and near(tip,u.tongue_y) and near(hood_y,u.shroud_y)
            and near(rim.center.z,z),'Wrong tongue, mating axis or half-shield registration')
    profiles=[]
    for y in (u.guide_end_y+.05,(entry+u.guide_end_y)/2,entry-.02):
        sec=cq.Workplane('XZ',origin=(0,y,0)).newObject([case]).section().val()
        wire,=[w for w in sec.Wires() if near(w.BoundingBox().xlen,u.opening_width)]
        extent,radii=rounded_rectangle(wire,u.opening_width,u.opening_height,u.opening_radius,'plug guide',('x','z'))
        profiles.append({'y_mm':round(y,5),'width_height_mm':extent,'radii_mm':radii})
    # First-article depth limits apply to the complete built system, measured
    # from the as-machined outside guide. The shoulder given in A-A establishes
    # the model's stop; the production stop must be measured while fully mated.
    candidate=[]
    for face in parts['J1_housing'].Faces():
        b=face.BoundingBox()
        if (face.geomType()=='PLANE' and b.ylen<2e-5 and abs((tip-b.ymax)-u.tongue_to_stop)<.30
                and b.xlen>5 and b.zlen>1 and face.normalAt().y>.999):
            candidate.append(b.ymax)
    require(bool(candidate),'No transverse physical mating shoulder in released connector')
    stop=max(candidate)
    require(6.00 <= entry-stop <= 6.40 and entry-tip>=1.50,
            'The reconstructed mating shoulder or tongue does not meet the system design limits')
    plug=check_plug(parts,case,rear_base,entry,stop)
    volumes={}
    def record(name,a,b):
        volumes[name]=round(intersection_volume(a,b),8)
        if volumes[name]>INTERFERENCE_LIMIT:
            print(name,volumes[name],flush=True)
    record('socket_to_upper',socket,case)
    record('socket_to_base',socket,rear_base)
    record('socket_to_laminate',socket,pcb)
    for angle,row in plug['intersections_by_orientation'].items():
        volumes.update({k+'_'+angle:v for k,v in row.items()})
    poses=fixture_poses()
    dx,dy,dz=SHELL_REGISTRATION
    roof=u.shell_gauge_center_z
    body=compound([shell,jacket])
    bounds=body.BoundingBox()
    body_gauge=(u.maximum_shell_width,u.maximum_shell_height,u.minimum_gauge_radius,bounds.ymin,hood_y)
    # Shield free-fit check excludes the lateral solder ears, which are checked
    # separately against the board, every SMT and switch, and the case.
    maximum=obround(*body_gauge,center_z=roof)
    band=box(x-u.maximum_shell_width/2,x+u.maximum_shell_width/2,bounds.ymin,hood_y,z-4,z+4)
    closed_body=shell.intersect(band)
    require(volume(closed_body.cut(maximum))<1e-6,'Closed inner shell exceeds incoming GO tool')
    registered=(u.maximum_shell_width+2*dx,u.maximum_shell_height+2*dz,u.minimum_gauge_radius,
                bounds.ymin-dy,hood_y+dy)
    # Dilate the registered incoming shell by the allowed inward profile error
    # on the case. A radius increase gives the exact normal offset on the four
    # corner arcs; extending both axial ends also bounds their edge blends.
    tolerance = u.machined_profile_tolerance
    w, h, r, y0, y1 = registered
    machined = (w+2*tolerance, h+2*tolerance, r+tolerance, y0-tolerance, y1+tolerance)
    arc=shell_clearance(machined,case,poses,angle_error=ANGLE_ERROR,center_z=roof)
    print('registered shell',arc,flush=True)
    groups={'PCB':board_boxes(pcb), 'SMT':[s for n,s in parts.items() if re.fullmatch(r'(?:R|C|LED|FB|Y|U)\d+',n)],
            'shield_stakes':[s for n,s in parts.items() if n.startswith(('J1_front_','J1_fork_'))],
            'unshielded_rear_corners':[]}
    # The thin projecting tongue extends in front of the larger shell gauge.
    lip_tip=box(x-3.4,x+3.4,hood_y,tip,z-.49,z+.49)
    groups['tongue']=[lip_tip]
    # Partition the actual solids rather than sweeping a signal contact's
    # complete bounding box (which would fill a fictitious volume from its
    # central tongue trace to its higher, laterally displaced rear bend).
    for name in ('J1_shell','J1_outer_shell','J1_housing','J1_midplate','J1_contacts'):
        for component in parts[name].Solids():
            outside=component.cut(maximum,lip_tip)
            groups['unshielded_rear_corners'].extend(s for s in outside.Solids() if s.Volume()>1e-8)
    refinements={}
    def sweep(label,solids,a,b,depth=0):
        envelope=compound(swept_box(s,a,b,connector=label not in ('PCB','SMT'),board=label=='PCB')
                          for s in solids)
        hit=intersection_volume(envelope,upper)
        if hit<=INTERFERENCE_LIMIT or depth==8:
            return hit, 1
        # The hull combines a rotating object and translating carriage. Split
        # tight intervals to avoid assigning the largest Z translation to
        # the smallest pitch when those two never occur together.
        mid=a.midpoint(b)
        lo,k=sweep(label,solids,a,mid,depth+1)
        hi,l=sweep(label,solids,mid,b,depth+1)
        return max(lo,hi), k+l
    for i,(a,b) in enumerate(pairwise(poses)):
        for label,solids in groups.items():
            if not solids: continue
            key=f'phase_{i}_{label}'
            measured,n=sweep(label,solids,a,b)
            volumes[key]=round(measured,8)
            if n>1: refinements[key]=n
            if measured>INTERFERENCE_LIMIT: print(key,measured,flush=True)
    stakes=shield_stakes(files.board,pcb,parts)
    path=design.ROOT/'PCB/3D'/u.step_filename
    source_parts=verify_source_part(path,parts)
    gauge_to_base=obround(*registered,center_z=roof).distance(rear_base)
    require(gauge_to_base>1e-5, 'The installed base touches the registered maximum shell')
    return {'status':'pass' if max(volumes.values())<=INTERFERENCE_LIMIT and arc['status']=='pass' else 'interference',
            'socket_mpn':u.mpn,'manufacturer_source':u.manufacturer_source,'received_part_modified':False,
            'source_socket_sha256':digest(path),'matched_purchased_parts':source_parts,'source_assembly_sha256':digest(source),'pcb_sha256':digest(files.board),
            'housing_sha256':{p.name:digest(p) for p in (files.housing/'ATELIER65_UPPER.stp',files.housing/'ATELIER65_BASE.stp')},
            'system_entry_xyz_mm':[x,round(entry,5),z],'tongue_tip_y_mm':round(tip,5),'shroud_front_y_mm':round(hood_y,5),
            'entry_to_tongue_mm':round(entry-tip,5),'entry_to_shroud_mm':round(entry-hood_y,5),'measured_model_stop_y_mm':round(stop,5),
            'model_stop_basis':'KRCONN Rev. B section A-A dimensions 4.45 mm from tongue to internal stop. Verify fully mated effective depth from the housing entrance on first articles.',
            'enclosure_capture_mm':round(hood_y-u.inner_y,5),'guide_sections':profiles,'wall_sections':rear_wall_sections(case),
            'plug':plug,'soldered_shield_stakes':stakes,'contact_to_smt_lands':solder_lands(files.board,parts['J1_contacts'],parts['J1_housing']),
            'PCB_notch':read_slot(pcb,shell,parts['J1_housing']), 'low_board_and_switch_fit':low_board_fit(parts, files.board, body_gauge),'shell_to_flat_base_mm':round(shell.distance(rear_base),5),
            'registered_gauge_to_installed_base_mm':round(gauge_to_base,6),
            'machined_wall_profile_tolerance_mm':tolerance,
            'incoming_barrel_GO_width_height_radius_mm':list(body_gauge[:3]),
            'profile_gauge_center_z_mm':roof,
            'socket_closest_nominal_to_upper_mm':round(socket.distance(case),6),
            'socket_closest_nominal_to_base_mm':round(socket.distance(rear_base),6),
            'installation_motion':{'registered_shield_sweep':arc,
             'insulation_film_travel':film_motion(upper,pcb,parts,poses),
             'setpoints_pitch_deg_y_z_mm':[[round(p.angle,5),round(p.y,6),round(p.z,6)] for p in poses],
             'pivot_case_xyz_mm':list(PIVOT),'terminal_force_limited_rise_mm':LEVEL_APPROACH,
             'minimum_actual_pitch_deg':0.,'pitch_error_deg':ANGLE_ERROR,
             'shell_registration_plus_minus_xyz_mm':list(SHELL_REGISTRATION),
             'fixture_registration_plus_minus_xyz_mm':list(BOARD_REGISTRATION),
             'finished_board_thickness_plus_minus_mm':BOARD_THICKNESS_TOLERANCE,
             'refined_intervals':refinements,'method':'Open bottom. Register on front copper; lock pitch and XY before the last vertical rise. Stop against all nine upper clamping surfaces. Convex endpoint hulls bound interpolation and rotation of PCB, shield stakes, SMT and leads.'},
            'interference_mm3':volumes,'intersection_limit_mm3':INTERFERENCE_LIMIT,
            'release_checks':'Measure incoming stock and completed stepped opening. Record tongue lead-in >=1.50, effective shell depth 6.00..6.40, both orientations, plug/cable shoulder clearance, solder joint strength and insertion/withdrawal forces.'}


if __name__=='__main__':
    raise SystemExit(inspect_cli(measure,'USB-port-check.json'))
