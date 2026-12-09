"""Read back the USB13 mechanical parts; check mounting, connector and all 12 current 1U positions."""
import argparse
import json
from hashlib import sha256
from pathlib import Path

import cadquery as cq
import pcbnew
from shapely.geometry import Polygon, box as rectangle
from OCP.BRepAdaptor import BRepAdaptor_Surface

import case_parts as spec
from MECHANICAL.inspection.geometry import circular_edges, contains
from deck_fit import deck_and_pockets
from MECHANICAL.inspection.installation import (ANGLE_ERROR, SHELL_REGISTRATION, STATIONS,
                                               fixture_poses, shell_clearance, swept_box)
from MECHANICAL.model.step import model_leaves


def check(ok, message):
    if not ok:
        raise ValueError(message)


def vol(a,b):
    return sum(s.Volume() for s in a.intersect(b,tol=1e-7).Solids())


def row_gaps(moving, fixed):
    return {label:round(moving.distance(s),5) for label,s in fixed}


def verify(directory, connector, board_path):
    board = pcbnew.LoadBoard(str(board_path))
    def read(name):
        p=directory/f'{spec.PREFIX}{name}.stp'
        solid=cq.importers.importStep(str(p)).val()
        check(solid.isValid(),f'invalid {p.name}')
        return solid
    up,base,one=map(read,('Upper','Base','1U-Keycap'))
    check(all(len(s.Solids())==1 for s in (up,base,one)), 'body counts')
    h=up.BoundingBox()
    check(all(abs(x-y)<1e-5 for x,y in zip((h.xlen,h.ylen,h.zlen),(78.,59.,7.))), '1:1 cut of the full perimeter')
    check(vol(up,base)<1e-6,'case halves interfere')
    # Close the screws against the perimeter, not against the unsupported PCB.
    # Measure the common area of the actual planar STEP faces, not just the Z values.
    def rim_faces(s):
        return [f for f in s.Faces() if f.geomType()=='PLANE' and f.BoundingBox().zlen<2e-5
                and abs(f.Center().z-spec.MATING_Z)<2e-5 and f.Area()>100]
    check(len(rim_faces(base)) == 1, 'the backplate top must be a single coplanar face')
    land=sum(af.intersect(bf).Area() for af in rim_faces(up) for bf in rim_faces(base))
    check(land>200.,'case halves do not seat on a broad external shoulder at the mating plane')
    up_edge,base_edge=circular_edges(up),circular_edges(base)
    inside=contains(up)
    check(abs(base.BoundingBox().zmax-spec.BASE_FIELD_Z)<2e-6,
          'base must have a flat deck with no raised mounting bosses')
    for x,y in spec.SEATS:
        profile=((spec.THREAD_ENTRY,spec.PILOT_D/2),(spec.PILOT_FLOOR,spec.PILOT_D/2))
        for z,r in profile:
            check((x,y,z,r) in up_edge,f'bad screw column {x},{y},{z},{r}')
        for z,r in [(spec.CASE_BOTTOM,spec.BASE_SEAT_D/2),(spec.BASE_SEAT_TOP,spec.BASE_BORE_D/2),
                    (spec.BASE_FIELD_Z,spec.BASE_BORE_D/2)]:
            check((x,y,z,r) in base_edge,f'bad screw seat {x},{y},{z},{r}')
        check(inside(x,y,spec.PILOT_FLOOR+.05),'open screw roof')
    nominal_head_seat=spec.CASE_BOTTOM+(spec.BASE_SEAT_D-spec.SCREW_HEAD_D)/2
    nominal_tip=nominal_head_seat+spec.SCREW_LENGTH
    tip_clear=spec.PILOT_FLOOR-nominal_tip
    nominal_penetration=nominal_tip-spec.THREAD_ENTRY
    pcb_bores = [pcbnew.ToMM(next(iter(board.FindFootprintByReference(f'H{i}').Pads())).GetDrillSize().x)
                 for i in range(1,len(spec.SEATS)+1)]
    check(all(d == 2.2 for d in pcb_bores), 'M2 PCB clearance bores')
    pcb_radial=(min(pcb_bores)-spec.SCREW_D)/2
    base_radial=(spec.BASE_BORE_D-spec.SCREW_D)/2
    check(tip_clear>.0 and nominal_penetration>.0 and min(pcb_radial,base_radial)>.0,
          'nominal 4 mm reference screw rubs or bottoms')
    # Read the actual four cylindrical radii of the USB channel from the production solid.
    u=spec.main.USB; channels=[]
    for f in up.Faces():
        b=f.BoundingBox()
        if f.geomType()=='CYLINDER' and b.ymin>u.outer_y-spec.USB_WALL-.01 and b.ymax>u.outer_y-.01 and b.ylen>spec.USB_WALL-.01:
            surf=BRepAdaptor_Surface(f.wrapped).Cylinder()
            if abs(abs(surf.Axis().Direction().Y())-1)<1e-6 and abs(surf.Radius()-u.opening_radius)<1e-6:
                channels.append(b)
    check(len(channels)==4 and abs(max(b.xmax for b in channels)-min(b.xmin for b in channels)-u.opening_width)<2e-5 and
          abs(max(b.zmax for b in channels)-min(b.zmin for b in channels)-u.opening_height)<2e-5,'USB profile or complete guide length')
    case_usb=up.intersect(spec.components.box(127,144,85,99,-.1,7.4)); base_usb=base.intersect(spec.components.box(127,144,85,99,-.1,7.4));
    parts={label:s.translate((u.x,u.footprint_case_y,spec.main.BOARD_TOP_Z)) for label,s in model_leaves(cq.Assembly.importStep(str(connector)))}
    check(len(parts)==12 and abs(parts['J1_housing'].BoundingBox().ymax-u.tongue_y)<1e-4,'wrong connector or placement')
    socket=cq.Compound.makeCompound(list(parts.values())); contact = [vol(socket,c) for c in (case_usb,base_usb)]
    check(max(contact)<1e-6,f'USB connector overlaps housing: {contact}')
    usb_min=row_gaps(socket,[('upper',case_usb),('base',base_usb)])
    check(min(usb_min.values())>1e-4,'zero nominal USB clearance')
    sites=list(spec.main.key_sites(spec.SCHEDULE))
    switch_clearance={}
    for ref,x,y,_ in sites:
        if ref not in ('SW7','SW8'):
            continue
        fp=board.FindFootprintByReference(ref)
        legs=[(q.GetNumber(),px-x,py-y) for q in fp.Pads() if q.GetAttribute()==pcbnew.PAD_ATTRIB_PTH
              for px,py in [spec.main.pcb_to_case(pcbnew.ToMM(q.GetPosition().x),pcbnew.ToMM(q.GetPosition().y))]]
        switch=spec.components.switch(fp.GetOrientationDegrees(),legs).translate((x,y,spec.SWITCH_SEAT_Z))
        switch_clearance[ref]=round(socket.distance(switch),5)
    check(len(switch_clearance)==2 and min(switch_clearance.values())>=u.minimum_paired_switch_gap+.02,
          'J1-to-switch clearance below required tolerance')
    # Verify the rounded front edge, not a rectangle filling both routed corners.
    ps=pcbnew.SHAPE_POLY_SET()
    check(board.GetBoardPolygonOutlines(ps,False) and ps.OutlineCount()==1,'PCB outline')
    outline=ps.COutline(0)
    polygon=Polygon([spec.main.pcb_to_case(pcbnew.ToMM(outline.CPoint(i).x),
                     pcbnew.ToMM(outline.CPoint(i).y)) for i in range(outline.PointCount())]).buffer(.004)
    x0,y0,x1,_=polygon.bounds
    cuts=[y0+i*.15 for i in range(21)]+[y0+6]
    strips=[]
    for lo,hi in zip(cuts,cuts[1:]):
        x,y,X,Y=polygon.intersection(rectangle(x0-.2,lo,x1+.2,hi)).bounds
        strips.append(spec.components.box(x,X,y,Y,spec.main.PCB_SEAT_Z,spec.main.BOARD_TOP_Z))
    front_lip=up.intersect(spec.components.box(x0-.5,x1+.5,spec.OUTER_BOUNDS[2],
                                             spec.BOARD_BOUNDS[2]+1.6,-.1,spec.main.PCB_POCKET_Z-.002))
    # With a shorter board the socket-first insertion needs slightly more
    # temporary pitch, while board and receptacle are horizontal when seated.
    poses=fixture_poses(tuple((setback,angle*1.15) for setback,angle in STATIONS))
    gaps=[min(swept_box(strip,a,b,board=True).distance(front_lip) for strip in strips)
          for a,b in zip(poses,poses[1:])]
    check(min(gaps)>.10,'moving board reaches front ledge; cannot insert from below')
    dx,dy,dz=SHELL_REGISTRATION
    tol=u.machined_profile_tolerance
    y0=min(parts[n].BoundingBox().ymin for n in ('J1_shell','J1_outer_shell'))
    shell_gauge=(u.maximum_shell_width+2*(dx+tol),u.maximum_shell_height+2*(dz+tol),
                 u.minimum_gauge_radius+tol,y0-dy-tol,u.shroud_y+dy+tol)
    socket_path=shell_clearance(shell_gauge,case_usb,poses,angle_error=ANGLE_ERROR,
                                center_z=u.shell_gauge_center_z)
    check(socket_path['status']=='pass','registered USB shield reaches rear pocket during insertion')
    derived=deck_and_pockets(up,base,board,board_path,sites,parts,base_usb)
    lx,ly=spec.INDICATOR
    for z,r in [(spec.main.PCB_POCKET_Z,1.5),(5.90,1.50),(5.90,.75),(spec.EXTERIOR_TOP,.75)]:
        check((lx,ly,z,r) in up_edge,'independent Caps LED bores')
    aperture=spec.cyl(1.5,5.,18.,lx,ly)
    cap_level=spec.SWITCH_SEAT_Z+spec.components.KEYCAP_SKIRT_Z
    sight=min(one.translate((x,y,cap_level)).distance(aperture) for ref,x,y,_ in sites)
    check(sight>.5,'Caps indicator obscured by adjacent keycap')
    bounds=one.BoundingBox()
    check(abs(bounds.xlen-17.) < 1e-5 and abs(bounds.ylen-17.) < 1e-5, 'not a standard 1U cap')
    # Cap material always stays above the deck throughout switch travel.
    pressed = bounds.zmin + cap_level - 3.05 - spec.EXTERIOR_TOP
    check(pressed > 0, 'a fully pressed cap can reach the deck')
    pitches = [max(abs(ax-bx), abs(ay-by))
               for i,(_,ax,ay,_) in enumerate(sites) for _,bx,by,_ in sites[i+1:]]
    check(min(pitches) > bounds.xlen, 'adjacent caps interfere')
    return {'method':'Reopened STEP solids in case coordinates; nominal rigid parts, mm',
            'step_sha256':{p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(directory.glob(f'{spec.PREFIX}*.stp'))
                           if p.name.split(spec.PREFIX)[1] in ['Upper.stp','Base.stp','1U-Keycap.stp']},
            **derived,
            'caps_indicator_xy_mm':spec.INDICATOR,'caps_to_indicator_aperture_xy_clearance_mm':round(sight,5),
            'screw_centres':spec.SEATS,'lower_support_bosses':0,'base_deck_top_mm':round(base.BoundingBox().zmax,5),
            'perimeter_seat_z_mm':spec.MATING_Z,'perimeter_contact_area_mm2':round(land,3),
            'pcb_front_lip_insertion_clearance_lower_bound_mm':round(min(gaps),5),
            'usb_socket_insertion':socket_path,
            'pcb_z_mm':[spec.main.PCB_SEAT_Z,spec.main.BOARD_TOP_Z],
            'nominal_4mm_tip_to_blind_floor_mm':round(tip_clear,3),
            'nominal_axial_penetration_mm':round(nominal_penetration,3),
            'fastener_tolerance_and_thread_approval_pending':True,
            'nominal_M2_pcb_radial_clearance_mm':round((min(pcb_bores)-2.0)/2,3),
            'nominal_screw_pcb_radial_clearance_mm':round(pcb_radial,3),
            'nominal_screw_base_radial_clearance_mm':round(base_radial,3),
            'upper_roof_over_pilot_mm':round(spec.EXTERIOR_TOP-spec.PILOT_FLOOR,3),
            'usb_entry_x_centre_offset_mm':round(u.x-(up.BoundingBox().xmin+up.BoundingBox().xmax)/2,3),
            'usb_entry_z_centre_offset_mm':round(u.center_z-(spec.EXTERIOR_TOP+spec.CASE_BOTTOM)/2,3),
            'usb_tongue_setback_mm':round(u.outer_y-parts['J1_housing'].BoundingBox().ymax,5),'usb_to_case_clearance_mm':usb_min,'usb_to_switch_clearance_mm':switch_clearance,
            'keycap_dimensions_xy_mm':[round(bounds.xlen,3),round(bounds.ylen,3)],
            'keycap_positions':len(sites), 'minimum_adjacent_keycap_gap_mm':round(min(pitches)-bounds.xlen,3),
            'pending':'Verify soldered-switch board location and flex under load, screw threads and torque, key travel and return, plug insertion/load and acoustics on the first article.'}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--parts',type=Path,default=spec.HERE)
    parser.add_argument('--connector',type=Path,default=spec.HERE.parent/'PCB/3D'/spec.main.USB.step_filename)
    parser.add_argument('--board',type=Path,default=spec.BOARD)
    args=parser.parse_args();print(json.dumps(verify(args.parts,args.connector,args.board),indent=2))
