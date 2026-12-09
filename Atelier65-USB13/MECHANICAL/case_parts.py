"""USB13 CNC blanks, 12 switch cuts and the 3×4 assembly. Dimensions are millimetres.

Generate into a new directory and inspect the reopened solids before publication.
The 70-key mechanical model supplies the switch, cap and Type-C interface datums;
the small enclosure has its own four case screws and 12 local backplate pockets.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path
import sys

import cadquery as cq
import pcbnew

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import hardware_design as main
from MECHANICAL.model import base_corner, components, upper_corners
from MECHANICAL.model.perimeter import corner_wire
from MECHANICAL.model.upper import rounded_block, snap_relief

PREFIX = 'Atelier65-USB13-'
SEATS = ((116.50,84.50),(154.50,84.00),(116.50,40.00),(154.50,40.00))
SPACE = (107.0,50.0)
INDICATOR = (116.50, 59.50)
# Keep the proven receptacle and PCB datum. Lower the exterior and switch
# stack only as far as their required socket clearance permits.
SHELL_SHIFT = -.25
SWITCH_SEAT_Z = round(main.STOCK_TOP+SHELL_SHIFT,2)
EXTERIOR_TOP = SWITCH_SEAT_Z
CASE_BOTTOM = round(EXTERIOR_TOP-7.,2)
BASE_FIELD_Z = round(main.PCB_SEAT_Z-.30,2)
MATING_Z = BASE_FIELD_Z
USB_WALL = 2.00
USB_BLEND_RADIUS = .50
FIELD_BOUNDS = (97.30,173.70,34.80,95.00)
RELIEF_DEPTH = .50
SQUARE_FLOOR = round(BASE_FIELD_Z - RELIEF_DEPTH, 2)
SCREW_D = 1.60
SCREW_LENGTH = 6.00
BASE_BORE_D = 1.90
BASE_SEAT_D = 3.15
BASE_SEAT_TOP = round(CASE_BOTTOM+(BASE_SEAT_D-BASE_BORE_D)/2,3)
UPPER_GUIDE_D = 2.05
PILOT_D = 1.25
THREAD_MOUTH_D = 1.80
POCKET = 3.80
CONTROLLER_ROOF = 5.75
THREAD_ENTRY = round(3.80+SHELL_SHIFT,2)
THREAD_CHAMFER_TOP = round(THREAD_ENTRY+(THREAD_MOUTH_D-PILOT_D)/2,3)
PILOT_FLOOR = round(6.68+SHELL_SHIFT,2)
BOARD = HERE.parent/'PCB'/'Atelier65-USB13.kicad_pcb'
SCHEDULE = HERE.parent/'PCB'/'key-pin-map.csv'


def cyl(diameter, low, high, x, y):
    return cq.Solid.makeCylinder(diameter/2, high-low, (x, y, low))


def perimeter(bounds, layer):
    if layer == 'base':
        return corner_wire(*bounds, base_corner.POLES, base_corner.KNOTS)
    poles, knots, degree, mult = (getattr(upper_corners, layer+'_'+n) for n in ('POLES','KNOTS','DEGREE','MULTIPLICITIES'))
    return corner_wire(*bounds, poles, knots, degree, mult)


def extrude(wire, low, high):
    return cq.Solid.extrudeLinear(wire, [], (0,0,high-low)).translate((0,0,low))


def apertures(sites):
    half, start = main.SWITCH.opening/2, main.BASE_RECESS_Z
    square = rounded_block((-half, half, -half, half), main.SWITCH.corner_radius, start, SWITCH_SEAT_Z+.05)
    clip = snap_relief().translate((0,0,SHELL_SHIFT))
    y_cut = square.fuse(clip, clip.rotate((0,0,0),(0,0,1),180)).clean()
    x_cut = y_cut.rotate((0,0,0),(0,0,1),90)
    return [(x_cut if axis=='X' else y_cut).translate((x,y,0)) for _,x,y,axis in sites]


def usb_relief_tools(sites):
    u = main.USB
    r = USB_BLEND_RADIUS
    left, right = u.x - u.opening_width / 2, u.x + u.opening_width / 2
    wall, end = u.board_wall_y, u.outer_y - USB_WALL
    ceiling = round(u.center_z + u.opening_height / 2, 3)
    h = ceiling - MATING_Z
    slot = rounded_block((left-r, right+r, wall-.60, end), r, MATING_Z, ceiling)
    q = r / math.sqrt(2)
    x = left - r
    first = (cq.Workplane("XY", origin=(0, 0, MATING_Z)).moveTo(x-r, wall)
             .lineTo(x, wall).lineTo(x, wall+r)
             .threePointArc((x-r+q, wall+r-q), (x-r, wall)).close().extrude(h).val())
    shallow = wall + main.SWITCH.clip_relief
    cy, mid_y = shallow + r, end - r
    cx = right + math.sqrt((2*r)**2 - (cy-mid_y)**2)
    joint = ((right+cx)/2, (mid_y+cy)/2)
    a = math.atan2(joint[1]-mid_y, joint[0]-right)

    def at(cx, cy, theta):
        return cx+r*math.cos(theta), cy+r*math.sin(theta)

    sx, = (sx for ref,sx,_,_ in sites if ref == "SW8")
    stop = sx-main.SWITCH.plateau_half_length+.01
    last = (cq.Workplane("XY", origin=(0, 0, MATING_Z)).moveTo(right,wall-.10)
            .lineTo(right,end).threePointArc(at(right,mid_y,(math.pi/2+a)/2),joint)
            .threePointArc(at(cx,cy,(a-1.5*math.pi)/2),(cx,shallow))
            .lineTo(stop,shallow).lineTo(stop,wall-.10).close().extrude(h).val())
    return slot, first, last


def upper_case(sites):
    case = extrude(perimeter((94.5,176.5,28.5,98.5),'EXTERIOR'),CASE_BOTTOM,EXTERIOR_TOP)
    recess = extrude(perimeter((96.20,174.80,30.20,96.50),'PLATE_SEAT'),CASE_BOTTOM,MATING_Z)
    # The short board is still tipped while its leading edge crosses the front
    # ledge. The opening needs 1.2 mm extra toward the front for insertion.
    board = rounded_block((97.20,173.80,33.50,95.10),1.,main.BASE_RECESS_Z,POCKET)
    controller = rounded_block(main.CONTROLLER.bounds(SCHEDULE),5.,POCKET,CONTROLLER_ROOF)
    case = case.cut(recess,board,controller).clean()
    # H2 meets the right edge of the controller pocket: keep a continuous column
    # from the upper board stop to the thread roof, even at that pocket edge.
    columns = [cyl(3.60,main.BOARD_TOP_Z,CONTROLLER_ROOF+.01,x,y) for x,y in SEATS]
    clear = [cyl(UPPER_GUIDE_D,main.BOARD_TOP_Z-.05,THREAD_ENTRY,x,y) for x,y in SEATS]
    pilots = [cq.Solid.makeCone(THREAD_MOUTH_D/2,PILOT_D/2,THREAD_CHAMFER_TOP-THREAD_ENTRY,
                                (x,y,THREAD_ENTRY)).fuse(cyl(PILOT_D,THREAD_CHAMFER_TOP,PILOT_FLOOR,x,y))
              for x,y in SEATS]
    u = main.USB
    port = cq.Solid.makeBox(u.opening_width, u.outer_y+1-u.guide_end_y, u.opening_height,
                            (u.x-u.opening_width/2,u.guide_end_y,u.center_z-u.opening_height/2))
    port = cq.Workplane(obj=port).edges('|Y').fillet(u.opening_radius).val()
    lamp=main.INDICATOR
    # Machine the LED1 counterbore and clear through-hole on the same native XY.
    light=[cyl(lamp.counterbore_diameter,POCKET,lamp.ceiling_z,*INDICATOR),
           cyl(lamp.bore_diameter,lamp.ceiling_z,EXTERIOR_TOP+.05,*INDICATOR)]
    return case.fuse(*columns).cut(*clear,*pilots,port,*usb_relief_tools(sites),*light,*apertures(sites)).clean()


def switch_groups(board, sites):
    for ref,x,y,_ in sites:
        fp=board.FindFootprintByReference(ref)
        pads=[p for p in fp.Pads() if p.GetAttribute()==pcbnew.PAD_ATTRIB_PTH]
        if sorted(p.GetNumber() for p in pads)!=['1','2']:
            raise ValueError(f'{ref}: electrical pin pair missing')
        group=[(x,y,main.BASE_RELIEFS.post_diameter/2)]
        for pad in pads:
            pt=pad.GetPosition()
            group.append((*main.pcb_to_case(pcbnew.ToMM(pt.x),pcbnew.ToMM(pt.y)),
                          main.BASE_RELIEFS.solder_diameter/2))
        yield ref,group


def square_center(group):
    # The two solder legs are not symmetrical about the post. Keep all three
    # native envelopes inside one pocket without breaking the back edge.
    half=main.SWITCH.opening/2
    center=[]
    for axis,(low,high) in enumerate((FIELD_BOUNDS[:2],FIELD_BOUNDS[2:])):
        lo=max(low+.25+half,max(p[axis]+p[2]+.05-half for p in group))
        hi=min(high-.25-half,min(p[axis]-p[2]-.05+half for p in group))
        if lo>hi: raise ValueError('No square pocket fits the native switch and deck')
        center.append(round(min(max(group[0][axis],lo),hi),5))
    return tuple(center)


def base_outline():
    return perimeter((96.30,174.70,30.30,96.40),'base')


def base_case(board_path, sites):
    board = pcbnew.LoadBoard(str(board_path))
    read_seats = tuple(main.pcb_to_case(pcbnew.ToMM(p.x),pcbnew.ToMM(p.y)) for p in
                       (board.FindFootprintByReference(f'H{n}').GetPosition() for n in range(1,5)))
    if read_seats != SEATS:
        raise ValueError(f'Native mounting centres moved: {read_seats}')
    shape = extrude(base_outline(),CASE_BOTTOM,BASE_FIELD_Z)
    holes=[cq.Solid.makeCone(BASE_SEAT_D/2,BASE_BORE_D/2,BASE_SEAT_TOP-CASE_BOTTOM,(x,y,CASE_BOTTOM))
           .fuse(cyl(BASE_BORE_D,BASE_SEAT_TOP,BASE_FIELD_Z+.05,x,y)) for x,y in SEATS]
    half=main.SWITCH.opening/2
    cutter=rounded_block((-half,half,-half,half),main.SWITCH.corner_radius,SQUARE_FLOOR,BASE_FIELD_Z+.05)
    pockets=[cutter.translate((*square_center(group),0)) for _,group in switch_groups(board,sites)]
    return shape.cut(*pockets,*holes).clean()


def parts(board_path):
    sites = list(main.key_sites(SCHEDULE))
    if len(sites) != 12 or ('SW18', *SPACE, 'Y') not in sites:
        raise ValueError('Expected the twelve 1U positions including SW18')
    yield 'Upper', upper_case(sites)
    yield 'Base', base_case(board_path, sites)
    yield '1U-Keycap', components.keycap(1).translate((0,0,-components.KEYCAP_SKIRT_Z))


def main_cli():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--board',type=Path,default=BOARD)
    args=p.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    for name,shape in parts(args.board):
        path=args.output/f'{PREFIX}{name}.stp'; cq.exporters.export(shape,str(path),exportType='STEP')
        other=cq.importers.importStep(str(path)).val()
        if len(other.Solids())!=1 or not other.isValid() or abs(other.Volume()-shape.Volume())>1e-4:
            raise ValueError(f'{name}: STEP topology or volume changed on readback')
        print(name, len(other.Solids()), f'{other.Volume():.3f} mm³', flush=True)

if __name__=='__main__':
    main_cli()
