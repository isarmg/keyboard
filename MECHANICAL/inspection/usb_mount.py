"""Measure the case section and the two straddle-mount shield terminations."""
import cadquery as cq
import pcbnew

import hardware_design as design


def rear_wall_sections(case, face_y):
    """Measure the metal above and below the hole in both rear-wall sections."""
    x, z = design.USB.x, design.USB.center_z
    stations = ((design.USB.inner_y+design.USB.base_edge_y)/2,
                (design.USB.base_edge_y+face_y)/2)
    sections = []
    for y in stations:
        probe = cq.Edge.makeLine((x,y,-1),(x,y,design.STOCK_TOP+1))
        bottom, top = sorted((edge.BoundingBox() for edge in case.intersect(probe).Edges()),
                             key=lambda b: b.zmin)
        if not bottom.zmax < z < top.zmin:
            raise ValueError(f'USB opening is not between the two wall sections at Y={y}')
        sections.append({'y_mm':round(y,6), 'lower_ligament_mm':round(bottom.zlen,6),
                         'upper_ligament_mm':round(top.zlen,6)})
    return sections


def mounting_ears(board_path, pcb, parts):
    """Check each fork against the finished copper faces, without assuming solder strength."""
    board = pcbnew.LoadBoard(str(board_path))
    j1 = board.FindFootprintByReference('J1')
    bounds = pcb.BoundingBox()
    result = {}
    for name, node in (('SH1','J1_fork_left'), ('SH2','J1_fork_right')):
        pad, = [pad for pad in j1.Pads() if pad.GetNumber()==name]
        if pad.GetNetname() != 'GND':
            raise ValueError(f'J1 {name} has no ground connection')
        fork = parts[node]
        result[name] = {}
        for layer, z, direction in ((pcbnew.F_Cu,bounds.zmax,1), (pcbnew.B_Cu,bounds.zmin,-1)):
            # These two actual KiCad lands are continuous rectangles with filled/capped vias.
            poly = pad.GetEffectivePolygon(layer)
            if poly.OutlineCount()!=1 or poly.HoleCount(0):
                raise ValueError(f'Unexpected copper shape for J1 {name}')
            chain = poly.COutline(0)
            xy = [design.pcb_to_case(pcbnew.ToMM(p.x),pcbnew.ToMM(p.y))
                  for p in (chain.CPoint(i) for i in range(chain.PointCount()))]
            wire = cq.Workplane('XY',origin=(0,0,z)).polyline(xy).close().val()
            copper = cq.Face.makeFromWires(wire)
            # Cross-section 50 micrometres above/below the copper: measured overlap
            # is a land-coverage witness, not a prediction of the solder fillet area.
            plane = copper.translate((0,0,direction*.05))
            common = fork.intersect(plane)
            result[name][board.GetLayerName(layer)] = {
                'minimum_fork_to_land_mm': round(fork.distance(copper),6),
                'fork_section_on_land_at_050_mm2': round(sum(f.Area() for f in common.Faces()),6)}
    return result
