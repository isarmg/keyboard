"""Machine the Atelier65 bottom housing from its plate outline and mounting datums."""
import cadquery as cq
import pcbnew

import hardware_design as design
from .base_corner import KNOTS, POLES
from .perimeter import corner_wire


PLATE_LEFT = 3.60
PLATE_RIGHT = 267.40
PLATE_FRONT = 3.60
DECK_BOUNDS = (5.00, 266.00, 5.00, 95.00)
DECK_RADIUS = 0.90
BOSS_DIAMETER = 3.70
BORE_DIAMETER = 2.20
COUNTERSINK_DIAMETER = 4.00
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
    # Step down the outer perimeter rim by 0.60 mm (to BASE_RIM_TOP = 0.90 mm)
    # to mate beneath the upper shell's thickened Z=1.00 mm perimeter ledge.
    xmin, xmax, ymin, ymax = DECK_BOUNDS
    deck_box = cq.Solid.makeBox(xmax - xmin, ymax - ymin,
                                design.BASE_TOP - design.BASE_RIM_TOP + 0.02,
                                (xmin, ymin, design.BASE_RIM_TOP))
    deck_keep = cq.Workplane(obj=deck_box).edges('|Z').fillet(DECK_RADIUS).val()
    rim_allowance = cq.Solid.extrudeLinear(
        outline, [], cq.Vector(0, 0, design.BASE_TOP - design.BASE_RIM_TOP + 0.02)
    ).translate((0, 0, design.BASE_RIM_TOP))
    rim_step = rim_allowance.cut(deck_keep)
    relief = design.BASE_RELIEFS
    templates = {}
    for diameter in (relief.post_diameter, relief.solder_diameter):
        blank = cq.Solid.makeCylinder(diameter / 2, relief.depth + .10, (0, 0, relief.floor_z))
        templates[diameter] = (cq.Workplane(obj=blank).edges('<Z').fillet(relief.floor_radius).val()
                               if relief.floor_radius else blank)
    pockets = [templates[diameter].translate((x,y,0))
               for _, _, x, y, diameter in relief_sites(board_path)]
    # The H22A-132 sits above the flat deck. Its six plated features have a
    # separate back-solder gauge, so the rear edge needs no additional recess.
    return stock.cut(facing, rim_step, *holes).cut(*pockets).clean().Solids()[0]
