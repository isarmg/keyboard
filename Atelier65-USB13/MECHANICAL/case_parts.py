"""USB13 CNC blanks, 12 switch cuts and the 3×4 assembly. Dimensions are millimetres.

Generate into a new directory and inspect the reopened solids before publication.
The 70-key mechanical model supplies the switch, cap and Type-C interface datums;
the small enclosure has its own four case screws and 12 local backplate pockets.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
import sys

import cadquery as cq
import pcbnew

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import hardware_design as main
from MECHANICAL.model import base_corner, case7, components, upper_corners
from MECHANICAL.model.base import BORE_DIAMETER, COUNTERSINK_DIAMETER, COUNTERSINK_DEPTH
from MECHANICAL.model.perimeter import corner_wire
from MECHANICAL.model.upper import BOARD_CAVITY_RADIUS, PILOT_DIAMETER, PILOT_FLOOR_Z, rounded_block, snap_relief

PREFIX = 'Atelier65-USB13-'
# 1:1 profiles: the same end-key setbacks and the same section as the 70-key case7.
SEATS = ((116.50,84.50),(154.50,84.00),(111.50,59.50),(162.00,59.50))
SPACE = (107.0,50.0)
INDICATOR = (116.50,59.50)
OUTER_BOUNDS = (96.50,174.50,39.50,98.50)
SEAT_BOUNDS = (98.50,172.50,41.50,96.50)
BOARD_BOUNDS = (99.90,171.10,42.90,95.10)
FIELD_BOUNDS = (98.60,172.40,41.60,96.40)
SWITCH_SEAT_Z = EXTERIOR_TOP = main.STOCK_TOP
CASE_BOTTOM = case7.BOTTOM_Z
BASE_FIELD_Z = MATING_Z = case7.MATING_Z
USB_WALL = case7.USB_WALL
RELIEF_DEPTH = case7.BASE_POCKET_DEPTH
SQUARE_FLOOR = round(BASE_FIELD_Z - RELIEF_DEPTH, 2)
SCREW_D = 1.60
# Nominal 4 mm review model, not a tapped-thread or supplier tolerance approval.
SCREW_LENGTH = 4.00
SCREW_HEAD_D = 3.00
BASE_BORE_D = BORE_DIAMETER
BASE_SEAT_D = COUNTERSINK_DIAMETER
BASE_SEAT_TOP = round(CASE_BOTTOM + COUNTERSINK_DEPTH, 3)
PILOT_D = PILOT_DIAMETER
THREAD_ENTRY = main.PCB_POCKET_Z
PILOT_FLOOR = PILOT_FLOOR_Z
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
    clip = snap_relief()
    y_cut = square.fuse(clip, clip.rotate((0,0,0),(0,0,1),180)).clean()
    x_cut = y_cut.rotate((0,0,0),(0,0,1),90)
    return [(x_cut if axis=='X' else y_cut).translate((x,y,0)) for _,x,y,axis in sites]


def upper_case(sites):
    case = extrude(perimeter(OUTER_BOUNDS,'EXTERIOR'),CASE_BOTTOM,EXTERIOR_TOP)
    recess = extrude(perimeter(SEAT_BOUNDS,'PLATE_SEAT'),CASE_BOTTOM,MATING_Z)
    board = rounded_block(BOARD_BOUNDS, BOARD_CAVITY_RADIUS, main.BASE_RECESS_Z, main.PCB_POCKET_Z)
    controller = rounded_block(main.CONTROLLER.bounds(SCHEDULE), main.CONTROLLER.radius,
                               main.PCB_POCKET_Z, main.CONTROLLER.ceiling_z)
    pilots = [cyl(PILOT_D, THREAD_ENTRY, PILOT_FLOOR, x,y) for x,y in SEATS]
    u = main.USB
    port = cq.Solid.makeBox(u.opening_width, u.outer_y+1-u.guide_end_y, u.opening_height,
                            (u.x-u.opening_width/2,u.guide_end_y,u.center_z-u.opening_height/2))
    port = cq.Workplane(obj=port).edges('|Y').fillet(u.opening_radius).val()
    lamp=main.INDICATOR
    light=(cyl(lamp.counterbore_diameter,main.PCB_POCKET_Z,lamp.ceiling_z,*INDICATOR),
           cyl(lamp.bore_diameter,lamp.ceiling_z,EXTERIOR_TOP+.05,*INDICATOR))
    stock = case.cut(recess,board,controller,*pilots,port,*case7.usb_relief_tools(),*light).clean()
    # The side clip of each rotated corner transitions through a wall exactly
    # coplanar with the board cavity. Cut the keyed apertures individually to
    # keep the tangent edges valid, without merging the resulting faces.
    for tool in apertures(sites):
        stock = stock.cut(tool, tol=1e-7)
    return stock


def full_pocket_sites(sites):
    # Transfer each published 70-key pocket by the physical center, not by the
    # sample's retained electrical switch reference.
    at_xy = {(x,y):ref for ref,x,y,_ in main.key_sites()}
    model = ROOT / 'MECHANICAL/model/base-pockets-7mm.csv'
    with model.open(encoding='utf-8-sig',newline='') as f:
        centers = {r['switch']: (float(r['x_mm']),float(r['y_mm'])) for r in csv.DictReader(f)}
    result = {ref:centers[at_xy[x,y]] for ref,x,y,_ in sites}
    # Two sample corner switches rotate -90° in the case plane. Carry their
    # original pocket offsets with the switch; the standard cutter is unchanged.
    for ref,x,y,_ in sites:
        if ref in ('SW5','SW18'):
            px,py = result[ref]
            result[ref] = (x+(py-y), y-(px-x))
    return result


def screw_model():
    seat = CASE_BOTTOM + (BASE_SEAT_D - SCREW_HEAD_D)/2
    head_height = (SCREW_HEAD_D - SCREW_D)/2
    head = cq.Solid.makeCone(SCREW_HEAD_D/2,SCREW_D/2,head_height,cq.Vector(0,0,seat))
    shank = cyl(SCREW_D,seat+head_height-.001,seat+SCREW_LENGTH,0,0)
    return head.fuse(shank).clean()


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


def base_outline():
    return perimeter(FIELD_BOUNDS,'base')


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
    pockets=[cutter.translate((x,y,0)) for x,y in full_pocket_sites(sites).values()]
    return shape.cut(*pockets,*holes).clean()


def parts(board_path):
    sites = list(main.key_sites(SCHEDULE))
    if len(sites) != 12 or ('SW18', *SPACE, 'X') not in sites:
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
