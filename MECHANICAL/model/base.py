"""Machine the Atelier65 bottom housing from its plate outline and mounting datums."""
import cadquery as cq
import pcbnew

import hardware_design as design
from .base_corner import KNOTS, POLES
from .perimeter import corner_wire


PLATE_LEFT = 3.60
PLATE_RIGHT = 267.40
PLATE_FRONT = 3.60
BOSS_DIAMETER = 3.70
BORE_DIAMETER = 1.90
COUNTERSINK_DIAMETER = 3.15
# A 90-degree countersink gains one radius per mm of depth.
COUNTERSINK_DEPTH = (COUNTERSINK_DIAMETER - BORE_DIAMETER) / 2


DEFAULT_BOARD = design.ROOT / 'PCB/Atelier65-F446-1k.kicad_pcb'


def relief_sites(board_path=DEFAULT_BOARD):
    """Use each footprint's placed native holes, including its actual rotation."""
    board = pcbnew.LoadBoard(str(board_path))
    rows = []
    for ref, x, y, _axis in design.key_sites():
        fp = board.FindFootprintByReference(ref)
        if fp is None:
            raise ValueError(f'Missing switch {ref} on {board_path}')
        pads = {p.GetNumber(): p for p in fp.Pads() if p.GetAttribute()==pcbnew.PAD_ATTRIB_PTH}
        if set(pads) != {'1', '2'}:
            raise ValueError(f'{ref} requires two direct-solder leads')
        rows.append((ref, 'post', x, y, design.BASE_RELIEFS.post_diameter))
        for number, pad in sorted(pads.items()):
            pos = pad.GetPosition()
            px, py = design.pcb_to_case(pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y))
            rows.append((ref+'.'+number, 'solder', px, py, design.BASE_RELIEFS.solder_diameter))
    return rows


def build_base(board_path=DEFAULT_BOARD):
    """Return the finished single solid in the common case coordinate system."""
    outline = corner_wire(PLATE_LEFT, PLATE_RIGHT, PLATE_FRONT, design.USB.base_edge_y,
                          POLES, KNOTS)
    stock = cq.Solid.extrudeLinear(outline, [], cq.Vector(0, 0, design.PCB_SEAT_Z))
    bosses = []
    holes = []
    for x, y in design.screw_sites():
        bosses.append(cq.Solid.makeCylinder(BOSS_DIAMETER / 2, design.PCB_SEAT_Z - design.BASE_TOP,
                                            cq.Vector(x, y, design.BASE_TOP)))
        seat = cq.Solid.makeCone(COUNTERSINK_DIAMETER / 2, BORE_DIAMETER / 2, COUNTERSINK_DEPTH,
                                 cq.Vector(x, y, 0))
        bore = cq.Solid.makeCylinder(BORE_DIAMETER / 2, design.PCB_SEAT_Z - COUNTERSINK_DEPTH,
                                     cq.Vector(x, y, COUNTERSINK_DEPTH))
        holes.append(seat.fuse(bore))
    # Face the inside down to the plate datum, leaving the nine integral boss islands.
    face_allowance = cq.Solid.extrudeLinear(
        outline, [], cq.Vector(0, 0, design.PCB_SEAT_Z - design.BASE_TOP)
    ).translate((0, 0, design.BASE_TOP))
    facing = face_allowance.cut(*bosses)
    relief = design.BASE_RELIEFS
    templates = {}
    for diameter in (relief.post_diameter, relief.solder_diameter):
        blank = cq.Solid.makeCylinder(diameter / 2, relief.depth + .10, (0, 0, relief.floor_z))
        templates[diameter] = cq.Workplane(obj=blank).edges('<Z').fillet(relief.floor_radius).val()
    pockets = [templates[diameter].translate((x,y,0))
               for _, _, x, y, diameter in relief_sites(board_path)]
    usb = design.USB
    port_relief = (cq.Workplane('XY', origin=(0,0,usb.bottom_pocket_floor_z))
                   .polyline(usb.bottom_pocket).close().extrude(design.BASE_TOP-usb.bottom_pocket_floor_z+.10)
                   .edges('|Z').fillet(usb.bottom_pocket_plan_radius)
                   .edges('<Z').fillet(usb.bottom_pocket_floor_radius).val())
    plate = stock.cut(facing, *holes).cut(port_relief, *pockets).clean().Solids()[0]
    # Where the blind cut opens onto the straight rear edge it leaves two
    # exposed vertical ends. Blend the finished material there as well.
    rear_corners = [edge for edge in plate.Edges() if edge.geomType()=='LINE'
                    and abs(edge.Center().y-usb.base_edge_y)<1e-5
                    and abs(abs(edge.Center().x-usb.x)-7.30)<1e-5
                    and edge.BoundingBox().zlen>.20]
    if len(rear_corners)!=2:
        raise ValueError('The USB pocket must have two corners at its open rear edge')
    return plate.fillet(.30, rear_corners).clean()
