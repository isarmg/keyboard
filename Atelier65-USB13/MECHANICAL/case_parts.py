"""USB13 CNC blanks, 13 switch cuts and the left 3U assembly. Dimensions are millimetres.

Generate into a new directory and inspect the reopened solids before publication.
The 70-key mechanical model supplies the switch, cap and Type-C interface datums;
the small enclosure has its own four case screws, guide windows and wire channel.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import cadquery as cq
import pcbnew

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import hardware_design as main
from MECHANICAL.model import base_corner, components, upper_corners
from MECHANICAL.model.key_outline import profile
from MECHANICAL.model.perimeter import corner_wire
from MECHANICAL.model.upper import rounded_block, snap_relief

PREFIX = 'Atelier65-USB13-'
SEATS = ((62.10, 78.50), (151.90, 78.50), (62.10, 38.10), (151.90, 38.10))
SPACE = (88.0, 50.0)
GUIDE_DX = 19.05
INDICATOR = (116.50, 59.50)
RELIEF_DEPTH = .50
POCKET = 3.80
CONTROLLER_ROOF = 5.75
THREAD_ENTRY = 3.80
PILOT_FLOOR = 6.65
WIRE_FLOOR = .45
BOARD = HERE.parent/'PCB'/'Atelier65-USB13.kicad_pcb'
SCHEDULE = HERE.parent/'PCB'/'key-pin-map.csv'
STAB = HERE/'reference'/'stabilizer-38p10-local.step'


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
    square = rounded_block((-half, half, -half, half), main.SWITCH.corner_radius, start, main.STOCK_TOP+.05)
    clip = snap_relief()
    y_cut = square.fuse(clip, clip.rotate((0,0,0),(0,0,1),180)).clean()
    x_cut = y_cut.rotate((0,0,0),(0,0,1),90)
    return [(x_cut if axis=='X' else y_cut).translate((x,y,0)) for _,x,y,axis in sites]


def stabilizer_cuts():
    # Fixed guide registration follows the top of the plate, not the PCB copper.
    z_mid0, z_mid1 = main.STOCK_TOP - 2.55, main.STOCK_TOP - 1.35
    pts = [(-3,-6.25),(3,-6.25),(3,6.25),(.85,6.25),(.85,7.35),(-.85,7.35),(-.85,6.25),(-3,6.25)]
    center = (cq.Workplane('XY',origin=(0, 0,z_mid0)).polyline(pts).close().extrude(z_mid1-z_mid0).edges('|Z').fillet(.20).val())
    lower = rounded_block((-3.75,3.75,-7.10,7.80),.50,main.BASE_RECESS_Z,z_mid0)
    upper = rounded_block((-3.35,3.35,-7.85,7.85),.40,z_mid1,main.STOCK_TOP+.05)
    window = lower.fuse(center,upper).clean()
    return [window.translate((SPACE[0]+dx,SPACE[1],0)) for dx in (-GUIDE_DX,GUIDE_DX)]


def upper_case(sites):
    case = extrude(perimeter((56.5,157.5,28.5,98.5),'EXTERIOR'),0,main.STOCK_TOP)
    recess = extrude(perimeter((58.20,155.80,30.20,96.50),'PLATE_SEAT'),0,main.BASE_RECESS_Z)
    # The short board is still tipped while its leading edge crosses the front
    # ledge. The opening needs 1.2 mm extra toward the front for insertion.
    board = rounded_block((59.20,154.80,33.50,95.10),1.,main.BASE_RECESS_Z,POCKET)
    controller = rounded_block(main.CONTROLLER.bounds(SCHEDULE),5.,POCKET,CONTROLLER_ROOF)
    case = case.cut(recess,board,controller).clean()
    # H2 meets the right edge of the controller pocket: keep a continuous column
    # from the upper board stop to the thread roof, even at that pocket edge.
    columns = [cyl(3.60,main.BOARD_TOP_Z,CONTROLLER_ROOF+.01,x,y) for x,y in SEATS]
    clear = [cyl(2.00,main.BOARD_TOP_Z-.05,THREAD_ENTRY,x,y) for x,y in SEATS]
    pilots = [cyl(1.25,THREAD_ENTRY,PILOT_FLOOR,x,y) for x,y in SEATS]
    u = main.USB
    port = cq.Solid.makeBox(u.opening_width, u.outer_y+1-u.guide_end_y, u.opening_height,
                            (u.x-u.opening_width/2,u.guide_end_y,u.center_z-u.opening_height/2))
    port = cq.Workplane(obj=port).edges('|Y').fillet(u.opening_radius).val()
    lamp=main.INDICATOR
    # Machine the LED1 counterbore and clear through-hole on the same native XY.
    light=[cyl(lamp.counterbore_diameter,POCKET,lamp.ceiling_z,*INDICATOR),
           cyl(lamp.bore_diameter,lamp.ceiling_z,main.STOCK_TOP+.05,*INDICATOR)]
    return case.fuse(*columns).cut(*clear,*pilots,port,*light,*stabilizer_cuts(),*apertures(sites)).clean()


def base_case(board_path, sites):
    board = pcbnew.LoadBoard(str(board_path))
    read_seats = tuple(main.pcb_to_case(pcbnew.ToMM(p.x),pcbnew.ToMM(p.y)) for p in
                       (board.FindFootprintByReference(f'H{n}').GetPosition() for n in range(1,5)))
    if read_seats != SEATS:
        raise ValueError(f'Native mounting centres moved: {read_seats}')
    shape = extrude(perimeter((58.30,155.70,30.30,96.40),'base'),0,main.BASE_RIM_TOP)
    deck = rounded_block((59.30,154.70,34.80,95.00),.90,main.BASE_RIM_TOP-.01,main.BASE_TOP)
    # 6 mm DIN 965 screw, nominal 3.00 head: (3.15-3.00)/2 + 6.0 = Z6.075.
    depth=(3.15-1.90)/2
    holes=[cq.Solid.makeCone(3.15/2,1.90/2,depth,(x,y,0)).fuse(cyl(1.90,depth,main.BASE_TOP+.05,x,y)) for x,y in SEATS]
    # Both switch-hole diameters use a cylindrical flat end mill, 0.50 mm deep;
    # unlike the steel wire groove, these pockets have no floor fillet.
    casts={d:cyl(d,main.BASE_TOP-RELIEF_DEPTH,main.BASE_TOP+.05,0,0)
           for d in (main.BASE_RELIEFS.post_diameter,main.BASE_RELIEFS.solder_diameter)}
    pockets=[]
    for ref,x,y,_ in sites:
        fp=board.FindFootprintByReference(ref)
        pads=[p for p in fp.Pads() if p.GetAttribute()==pcbnew.PAD_ATTRIB_PTH]
        if sorted(p.GetNumber() for p in pads)!=['1','2']:
            raise ValueError(f'{ref}: electrical pin pair missing')
        pockets.append(casts[main.BASE_RELIEFS.post_diameter].translate((x,y,0)))
        for p in pads:
            pt=p.GetPosition(); px,py=main.pcb_to_case(pcbnew.ToMM(pt.x),pcbnew.ToMM(pt.y))
            pockets.append(casts[main.BASE_RELIEFS.solder_diameter].translate((px,py,0)))
    # At the reduced plate height the stationary wire axis is Z1.30. Ø1.20
    # wire has a 0.70 low point; the 0.45 floor leaves 0.25 nominal clearance.
    groove=rounded_block((67.50,108.50,43.125,46.325),.80,WIRE_FLOOR,main.BASE_TOP+.05)
    # Each rotating end approaches the deck aft of the transverse shaft at full press.
    # Extend just these two ends rather than thin the full 41 mm of deck.
    arms=[rounded_block((x-1.60,x+1.60,43.125,47.625),.80,WIRE_FLOOR,main.BASE_TOP+.05)
          for x in (SPACE[0]-GUIDE_DX,SPACE[0]+GUIDE_DX)]
    groove=groove.fuse(*arms).clean()
    return shape.fuse(deck).cut(groove,*pockets,*holes).clean()


def three_unit_cap():
    """Reuse the exact 1u G4 ends and socket; extend only the straight centre span."""
    z0=components.KEYCAP_SKIRT_Z; z1=components.KEYCAP_TOP_Z
    original=extrude(profile(),z0,z1)
    xmin=components.box(-10.,0.,-10.,10.,z0-.1,z1+.1)
    xmax=components.box(0.,10.,-10.,10.,z0-.1,z1+.1)
    shell=original.intersect(xmin).translate((-19.,0,0)).fuse(
        components.box(-19.,19.,-8.5,8.5,z0,z1),original.intersect(xmax).translate((19.,0,0))).clean()
    def ring(inset,r,z):
        w=cq.Workplane('XY',origin=(0,0,z)).rect(55-2*inset,17-2*inset).val()
        return w.fillet2D(r,w.Vertices())
    shelf=ring(1.,3.40,components.KEYCAP_INNER_SHOULDER_Z)
    mouth=cq.Solid.makeLoft([ring(.90,3.05,z0),shelf],ruled=True)
    inside=cq.Solid.extrudeLinear(shelf,[],(0,0,components.KEYCAP_INNER_ROOF_Z-components.KEYCAP_INNER_SHOULDER_Z))
    shell=shell.cut(mouth,inside).clean()
    boss=components.cylinder(2.65,components.KEYCAP_SOCKET_Z,components.KEYCAP_INNER_ROOF_Z+.02)
    teeth,slots=components.retention_features()
    center=boss.cut(components.socket_opening(6.40),*slots).fuse(*teeth).clean()
    passive=boss.cut(components.socket_opening(6.56)); return shell.fuse(center,*[
        passive.translate((dx,0,0)) for dx in (-GUIDE_DX,GUIDE_DX)]).clean()


def parts(board_path, stab_path):
    sites=list(main.key_sites(SCHEDULE))
    if len(sites)!=13 or ('SW33',*SPACE,'Y') not in sites:
        raise ValueError('Expected the 13-key USB13 schedule with left SW33 space bar')
    yield 'Upper',upper_case(sites)
    yield 'Base',base_case(board_path,sites)
    for name, cap in [('1U-Keycap',components.keycap(1)),('3U-Spacebar',three_unit_cap())]:
        yield name,cap.translate((0,0,-components.KEYCAP_SKIRT_Z))
    nominal=cq.importers.importStep(str(stab_path)).val()
    yield 'Stabilizer-Fit-Reference',nominal.translate((*SPACE,main.STOCK_TOP))


def main_cli():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--board',type=Path,default=BOARD);p.add_argument('--stabilizer',type=Path,default=STAB)
    args=p.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    for name,shape in parts(args.board,args.stabilizer):
        path=args.output/f'{PREFIX}{name}.stp'; cq.exporters.export(shape,str(path),exportType='STEP')
        other=cq.importers.importStep(str(path)).val(); expected=5 if name.startswith('Stabilizer') else 1
        if len(other.Solids())!=expected or not other.isValid() or abs(other.Volume()-shape.Volume())>1e-4:
            raise ValueError(f'{name}: STEP topology or volume changed on readback')
        print(name, len(other.Solids()), f'{other.Volume():.3f} mm³', flush=True)

if __name__=='__main__':
    main_cli()
