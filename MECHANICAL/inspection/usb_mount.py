"""Measure the half-shield Type-C socket and its two kinds of solder attachment."""
import cadquery as cq
import pcbnew

import hardware_design as design
from .geometry import near, require, section_at, volume


def mating_lip(shell):
    """Read the short closed collar at its front edge, independently of the ears."""
    front_y = shell.BoundingBox().ymax
    section = cq.Workplane('XZ', origin=(0, front_y-.03, 0)).newObject([shell]).section().val()
    require(bool(section.Faces()), 'Missing metal at the front of the shield')
    rim = cq.Compound.makeCompound([f.outerWire() for f in section.Faces()])
    return front_y, rim.BoundingBox()


def rear_wall_sections(case):
    u = design.USB
    result = []
    stations = sorted({u.shroud_y-.02, u.guide_end_y-.02, u.guide_end_y+.02,
                       u.inner_y-.02, u.inner_y+.02, u.outer_y-.02})
    for y in stations:
        line = cq.Edge.makeLine((u.x,y,-1),(u.x,y,design.STOCK_TOP+1))
        spans = sorted((e.BoundingBox() for e in case.intersect(line).Edges()),key=lambda b:b.zmin)
        upper = spans[-1]
        require(near(upper.zmax,design.STOCK_TOP), f'Interrupted upper rear wall at Y={y}')
        if y < u.guide_end_y:
            require(len(spans)==1 and near(upper.zmin,design.CONTROLLER.ceiling_z),
                    f'Blocked access to the receptacle at Y={y}')
        else:
            # The plug guide begins in front of the rear edge of the base
            # recess. Its lower wall first starts at the Z1 perimeter stop,
            # then extends to the outside bottom beyond the recess.
            floor = design.BASE_RECESS_Z if y < u.inner_y else 0.
            half = u.opening_height / 2
            require(len(spans)==2 and near(spans[0].zmin,floor)
                    and near(spans[0].zmax,u.center_z-half) and near(upper.zmin,u.center_z+half),
                    f'Interrupted plug guide at Y={y}')
        result.append({'y_mm':round(y,5),'lower_ligament_mm':round(spans[0].zlen if len(spans)==2 else 0,5),
                       'upper_ligament_mm':round(upper.zlen,5)})
    return result


def shield_stakes(board_path, pcb, parts):
    """Match the four as-supplied steel stakes to plated holes in the actual STEP."""
    u = design.USB
    board = pcbnew.LoadBoard(str(board_path))
    fp = board.FindFootprintByReference('J1')
    pads = [p for p in fp.Pads() if p.GetAttribute()==pcbnew.PAD_ATTRIB_PTH]
    stakes = {n:s for n,s in parts.items() if n.startswith(('J1_front_','J1_fork_','J1_locator_'))}
    require(len(stakes)==len(pads)==6 and sum(p.GetNetname()=='GND' for p in pads)==4,
            'Four grounded anchors plus two unconnected metal locators are required')
    bounds = pcb.BoundingBox()
    layer = bounds.zmax-.18
    core, = section_at(pcb,layer).Faces()
    candidates = [w for w in core.innerWires()
                  if abs(w.BoundingBox().center.x-u.x)<6.5
                  and u.outer_y-10<w.BoundingBox().center.y<u.outer_y-2]
    results = {}
    for name,stake in stakes.items():
        section = section_at(stake,layer)
        require(bool(section.Faces()),f'{name} stops above the inspection plane')
        loc=section.BoundingBox().center
        def order(point):
            return (point.x-loc.x)**2+(point.y-loc.y)**2
        wire=min(candidates,key=lambda w:order(w.BoundingBox().center))
        candidates.remove(wire)
        opening=cq.Face.makeFromWires(wire)
        require(sum(max(0.,f.cut(opening).Area()) for f in section.Faces())<1e-6,
                f'{name} exits the actual plated slot')
        # Match a single plated pad to each of the four straight vendor stakes.
        matched=[]
        for pad in pads:
            pos=pad.GetPosition()
            x,y=design.pcb_to_case(pcbnew.ToMM(pos.x),pcbnew.ToMM(pos.y))
            if opening.distance(cq.Vertex.makeVertex(x,y,layer))<1e-5:
                matched.append(pad)
        require(len(matched)==1,f'{name} hole must be one distinct J1 plated drill')
        gap=wire.distance(section)
        overlap=volume(stake.intersect(pcb))
        require(gap>1e-5 and overlap<1e-6,f'{name} contacts laminate or misses the plated hole')
        b=wire.BoundingBox()
        pad, = matched
        locator = name.startswith('J1_locator_')
        require((not pad.GetNetname()) if locator else pad.GetNetname()=='GND', f'Incorrect net on {name}')
        require(near(pcbnew.ToMM(pad.GetDrillSize().x), b.xlen) and near(pcbnew.ToMM(pad.GetDrillSize().y), b.ylen), f'{name} STEP differs from the KiCad plated slot')
        expected = (.52,.52) if locator else ((.50,1.55) if name.startswith('J1_front_') else (.55,1.90))
        require(near(b.xlen, expected[0]) and near(b.ylen, expected[1]), f'{name} is not the released project slot {expected}')
        results[name]={'pad':[pad.GetNumber()],'net':pad.GetNetname(),'actual_slot_width_length_mm':[round(b.xlen,5),round(b.ylen,5)],'metal_center_xy_mm':[round(loc.x,5),round(loc.y,5)],
                       'hole_bounds_xy_mm':[round(b.xmin,5),round(b.xmax,5),round(b.ymin,5),round(b.ymax,5)],
                       'section_to_plated_wall_mm':round(gap,6),
                       'insertion_from_front_copper_mm':round(bounds.zmax-stake.BoundingBox().zmin,5),
                       'toe_from_back_copper_mm':round(stake.BoundingBox().zmin-bounds.zmin,5),
                       'metal_in_fr4_mm3':round(overlap,8)}
    require(len({tuple(r['hole_bounds_xy_mm']) for r in results.values()}) == 6, 'The six metal features must land in distinct holes')
    return results
