"""Read back the USB13 mechanical parts; check mounting, connector and moving 3U hardware."""
import argparse
import json
from hashlib import sha256
from math import asin, degrees, radians, sin
from pathlib import Path

import cadquery as cq
import pcbnew
from OCP.BRepAdaptor import BRepAdaptor_Surface

import case_parts as spec
from MECHANICAL.inspection.geometry import circular_edges, contains
from MECHANICAL.inspection.installation import fixture_poses, swept_box
from MECHANICAL.model.step import model_leaves


def check(ok, message):
    if not ok:
        raise ValueError(message)


def vol(a,b):
    return sum(s.Volume() for s in a.intersect(b,tol=1e-7).Solids())


def row_gaps(moving, fixed):
    return {label:round(moving.distance(s),5) for label,s in fixed}


def verify(directory, connector, board_path):
    def read(name):
        p=directory/f'{spec.PREFIX}{name}.stp'
        solid=cq.importers.importStep(str(p)).val()
        check(solid.isValid(),f'invalid {p.name}')
        return solid
    up,base,one,bar,stab=map(read,('Upper','Base','1U-Keycap','3U-Spacebar','Stabilizer-Fit-Reference'))
    check(len(up.Solids())==len(base.Solids())==len(one.Solids())==len(bar.Solids())==1 and len(stab.Solids())==5, 'body counts')
    check(vol(up,base)<1e-6,'case halves interfere')
    # Close the screws against the perimeter, not against the unsupported PCB.
    # Measure the common area of the actual planar STEP faces, not just the Z values.
    def rim_faces(s):
        return [f for f in s.Faces() if f.geomType()=='PLANE' and f.BoundingBox().zlen<2e-5
                and abs(f.Center().z-1.)<2e-5 and f.Area()>100]
    land=sum(af.intersect(bf).Area() for af in rim_faces(up) for bf in rim_faces(base))
    check(land>400.,'case halves do not seat on a broad external shoulder at Z1.00')
    up_edge,base_edge=circular_edges(up),circular_edges(base)
    inside=contains(up)
    check(abs(base.BoundingBox().zmax-spec.main.BASE_TOP)<2e-6,
          'base must have a flat deck with no raised mounting bosses')
    for x,y in spec.SEATS:
        for z,r in [(2.90,1.00),(2.90,1.80),(3.80,.625),(6.65,.625)]:
            check((x,y,z,r) in up_edge,f'bad screw column {x},{y},{z},{r}')
        for z,r in [(0,1.575),(.625,.95),(1.50,.95)]:
            check((x,y,z,r) in base_edge,f'bad screw seat {x},{y},{z},{r}')
        # A blind pilot must retain both its roof and its material across the thread depth.
        for z in (3.90,5.00,6.10,6.45):
            check(not inside(x,y,z) and all(inside(x+dx,y+dy,z) for dx,dy in [(0,.88),(.88,0),(0,-.88),(-.88,0)]), f'unsupported M1.6 at {x,y,z}')
        check(inside(x,y,6.70),'open screw roof')
    # Read the actual four cylindrical radii of the USB channel from the production solid.
    u=spec.main.USB; channels=[]
    for f in up.Faces():
        b=f.BoundingBox()
        if f.geomType()=='CYLINDER' and b.ymin>u.guide_end_y-.01 and b.ymax>u.outer_y-.01 and b.ylen>3.39:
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
    # A full circular edge at the one common floor, of the full cutter radius,
    # distinguishes a sharp floor from a fillet without a mesh or drawing lookup.
    board=pcbnew.LoadBoard(str(board_path)); sites=list(spec.main.key_sites(spec.SCHEDULE)); reliefs=[]
    # A featureless rectangular strip is conservative at the rounded board corners.
    # Six mm of board includes every part of the leading edge that can reach this lip
    # during the 4.10 mm plug-first insertion from below. The base is not installed.
    bb=board.GetBoardEdgesBoundingBox()
    x0,x1=map(pcbnew.ToMM,(bb.GetLeft(),bb.GetRight()))
    y0=spec.main.CASE_Y_DATUM-pcbnew.ToMM(bb.GetBottom())
    strip=spec.components.box(x0,x1,y0,y0+6,spec.main.PCB_SEAT_Z,spec.main.BOARD_TOP_Z)
    front_lip=up.intersect(spec.components.box(x0-.5,x1+.5,28.5,35.1,-.1,4.))
    poses=fixture_poses()
    gaps=[swept_box(strip,p,q,board=True).distance(front_lip) for p,q in zip(poses,poses[1:])]
    check(min(gaps)>.10,'moving board reaches front ledge; cannot insert from below')
    for ref,x,y,_ in sites:
        pads=[p for p in board.FindFootprintByReference(ref).Pads() if p.GetAttribute()==pcbnew.PAD_ATTRIB_PTH]
        reliefs.append((x,y,3.25))
        for pad in pads:
            pt=pad.GetPosition(); px,py=spec.main.pcb_to_case(pcbnew.ToMM(pt.x),pcbnew.ToMM(pt.y))
            reliefs.append((px,py,1.70))
    for x,y,r in reliefs:
        check((round(x,4),round(y,4),1.00,r) in base_edge, f'flat 0.50 mm deep relief missing at {x,y}')
    check(len(reliefs)==39,'13 post and 26 solder pockets')
    lx,ly=spec.INDICATOR
    for z,r in [(3.8,1.5),(5.90,1.50),(5.90,.75),(7.30,.75)]:
        check((lx,ly,z,r) in up_edge,'independent Caps LED bores')
    aperture=spec.cyl(1.5,5.,18.,lx,ly)
    cap_level=spec.main.STOCK_TOP+spec.components.KEYCAP_SKIRT_Z
    sight=min((one if ref!='SW33' else bar).translate((x,y,cap_level)).distance(aperture) for ref,x,y,_ in sites)
    check(sight>.5,'Caps indicator obscured by adjacent keycap')
    # Three independent stem sockets; their undistorted cross must travel with each driver.
    installed=bar.translate((*spec.SPACE,spec.main.STOCK_TOP+spec.components.KEYCAP_SKIRT_Z)); b=installed.BoundingBox()
    check(abs(b.xlen-55.)<1e-5 and abs(b.ylen-17.)<1e-5 and abs(b.zmax-15.6)<1e-5 and abs(one.BoundingBox().xlen-17.)<1e-5,'keycap size or placement')
    wire,=[s for s in stab.Solids() if s.BoundingBox().xlen>37]; carriers=[s for s in stab.Solids() if 5<s.BoundingBox().zlen<5.2]; sliders=[s for s in stab.Solids() if 8.9<s.BoundingBox().zlen<9.1];
    check(len(carriers)==len(sliders)==2,'expected two guide carriers and two sliders')
    ax=spec.SPACE[0]; by=44.725; bz=1.30
    take_box=spec.components.box(64,112,39,61,-1,8)
    case_stab,base_stab=(c.intersect(take_box) for c in (up,base)); fixed=cq.Compound.makeCompound(carriers)
    check(vol(fixed,case_stab)<1e-6 and vol(fixed,base_stab)<1e-6,'fixed guide interferes')
    rows=[]
    for press in (0.,.5,1.,1.5,2.,2.5,3.05):
        # Follow centreline endpoints: 6.4 mm from pivot, arm at 60 degrees at rest.
        angle=degrees(asin(sin(radians(60))-press/6.4))-60
        w=wire.rotate((ax,by,bz),(ax+1.,by,bz),angle)
        slides=cq.Compound.makeCompound([s.translate((0,0,-press)) for s in sliders]); moving_bar=installed.translate((0,0,-press));
        objs={'wire/base':(w,base_stab), 'wire/upper':(w,case_stab), 'wire/guide':(w,fixed),
              'slider/guide':(slides,fixed), 'slider/upper':(slides,case_stab), 'slider/base':(slides,base_stab),
              'slider/keycap':(slides,moving_bar), 'keycap/upper':(moving_bar,up), 'keycap/guide':(moving_bar,fixed)}
        overlapping={k:round(value,8) for k,(a,b) in objs.items() if (value:=vol(a,b))>1e-6}
        check(not overlapping,f'3U collision at {press} mm: {overlapping}')
        gap=round(w.distance(base_stab),5);check(gap>=.18,f'wire-groove margin {gap} at {press} mm');rows.append([press,gap])
    return {'method':'Reopened STEP solids in case coordinates; nominal rigid parts, mm',
            'step_sha256':{p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(directory.glob(f'{spec.PREFIX}*.stp'))
                           if p.name.split(spec.PREFIX)[1] in ['Upper.stp','Base.stp','3U-Spacebar.stp','1U-Keycap.stp','Stabilizer-Fit-Reference.stp']},
            'switch_reliefs':{'flat_floor_z_mm':1.0, 'depth_mm':.50, 'floor_radius_mm':0, 'centre':13,'solder':26},
            'caps_indicator_xy_mm':spec.INDICATOR,'caps_to_indicator_aperture_xy_clearance_mm':round(sight,5),
            'screw_centres':spec.SEATS,'lower_support_bosses':0,'base_deck_top_mm':round(base.BoundingBox().zmax,5),
            'perimeter_seat_z_mm':1.,'perimeter_contact_area_mm2':round(land,3),
            'pcb_front_lip_insertion_clearance_lower_bound_mm':round(min(gaps),5),
            'pcb_z_mm':[spec.main.PCB_SEAT_Z,spec.main.BOARD_TOP_Z], 'screw_tip_to_blind_floor_mm':.575,'upper_roof_over_pilot_mm':.65,
            'usb_tongue_setback_mm':round(u.outer_y-parts['J1_housing'].BoundingBox().ymax,5),'usb_to_case_clearance_mm':usb_min,
            'spacebar_centres_x_mm':[spec.SPACE[0]+v for v in (-spec.GUIDE_DX,0,spec.GUIDE_DX)],'travel_and_wire_to_base_mm':rows,
            'pending':'Verify soldered-switch board location and flex under load, screw threads and torque, 3U supplier fit and off-centre return, plug insertion/load and acoustics on the first article.'}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--parts',type=Path,default=spec.HERE)
    parser.add_argument('--connector',type=Path,default=spec.ROOT/'PCB/3D'/spec.main.USB.step_filename)
    parser.add_argument('--board',type=Path,default=spec.BOARD)
    args=parser.parse_args();print(json.dumps(verify(args.parts,args.connector,args.board),indent=2))
