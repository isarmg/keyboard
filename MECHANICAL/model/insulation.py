"""Cut the two board-face insulating films in assembly XY, viewed from above.

The permanent laminate, including adhesive, is 0.10 mm per face. The drawing
uses one common installed frame, so the back adhesive faces the viewer and the
front adhesive faces away. DXF paths are closed millimetre contours.
"""
import argparse
from functools import lru_cache
from hashlib import sha256
from math import atan2, cos, hypot, pi, sin, tan
import json
from pathlib import Path

import cadquery as cq
import ezdxf
from ezdxf.path import make_path
import pcbnew as k
from shapely import union_all
from shapely.geometry import Point, Polygon
from shapely.geometry.polygon import orient

import hardware_design as design
from .base import FASTENER_KEEP_OUT_DIAMETER
from .upper import CLAMP_DIAMETER


THICKNESS = .10
CUT_CLEARANCE = .55
EDGE_INSET = .55
WEB = 1.00
PROFILE_TOLERANCE = .10
PLACEMENT_TOLERANCE = .20
ADHESIVE_FLOW = .05
CHORD = .008
ARC_TOLERANCE = .012
SIDES = {'Top': (k.F_Cu, k.F_Mask), 'Bottom': (k.B_Cu, k.B_Mask)}


def _point(p):
    return design.pcb_to_case(k.ToMM(p.x), k.ToMM(p.y))


def _polygon(polyset):
    def ring(chain):
        return [_point(chain.CPoint(i)) for i in range(chain.PointCount())]
    return union_all([Polygon(ring(polyset.COutline(i)),
                              [ring(polyset.CHole(i,j)) for j in range(polyset.HoleCount(i))])
                      for i in range(polyset.OutlineCount())])


def _drill(pad):
    cut = k.SHAPE_POLY_SET()
    pad.GetEffectiveHoleShape().TransformToPolygon(cut, k.FromMM(.002), k.ERROR_OUTSIDE)
    return _polygon(cut)


def _profile(board, perimeter, side):
    layer, mask = SIDES[side]
    obstacles = []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if ref.startswith('H') and ref[1:].isdigit():
            seat = CLAMP_DIAMETER if side == 'Top' else FASTENER_KEEP_OUT_DIAMETER
            obstacles.append(Point(_point(fp.GetPosition())).buffer((seat+.03)/2,quad_segs=24))
        elif (fp.GetLayer() == layer or ref == 'J1') and not fp.IsDNP() and not ref.startswith(('SW','TP')):
            # The mid-mount shell crosses both copper faces. Its courtyard is
            # drawn on the component side only in the native footprint.
            yard = _polygon(fp.GetCourtyard(fp.GetLayer()))
            if yard.is_empty:
                raise ValueError(f'{ref}: missing mounted body courtyard')
            obstacles.append(yard)
        for pad in fp.Pads():
            if pad.GetDrillSize().x > 0:
                obstacles.append(_drill(pad))
            if pad.IsOnLayer(layer) and pad.IsOnLayer(mask):
                edges=k.SHAPE_POLY_SET()
                pad.TransformShapeToPolygon(edges,layer,max(0,pad.GetSolderMaskExpansion(mask)),
                                            k.FromMM(.002),k.ERROR_OUTSIDE)
                obstacles.append(_polygon(edges))
    # Apply the films after all soldering, cleaning and electrical tests.
    # Routing vias can be covered. Designated fixture contacts are opened above.
    occupied = union_all(obstacles)
    # The small extra allowance pays for chordal approximation during export.
    allowed = perimeter.buffer(-EDGE_INSET-2*CHORD).difference(occupied.buffer(CUT_CLEARANCE+2*CHORD))
    core = allowed.buffer(-WEB/2-CHORD)
    if core.is_empty:
        raise ValueError(f'{side}: no connected handling web')
    cores = [core] if core.geom_type=='Polygon' else list(core.geoms)
    principal = max(cores,key=lambda region:region.area)
    profile = orient(principal.buffer(WEB/2+CHORD).simplify(CHORD,preserve_topology=True),1)
    if profile.geom_type!='Polygon' or not profile.is_valid:
        raise ValueError(f'{side}: film must be a single valid sheet')
    keepout_distance = profile.distance(occupied)
    edge_distance = profile.distance(perimeter.boundary)
    if keepout_distance < CUT_CLEARANCE-.003 or edge_distance < EDGE_INSET-.003:
        raise ValueError(f'{side}: produced clearance {keepout_distance}, edge {edge_distance}')
    report = {'area_mm2':profile.area, 'holes':len(profile.interiors),
              'minimum_clearance_to_reserved_geometry_mm':keepout_distance,
              'minimum_board_edge_setback_mm':edge_distance,
              'minimum_design_web_mm':WEB, 'discarded_eroded_cores':len(cores)-1,
              'coverage_of_board_outline_percent':100*profile.area/perimeter.area}
    return profile,report


@lru_cache(maxsize=2)
def _profiles(path, identity):
    board=k.LoadBoard(path)
    outline=k.SHAPE_POLY_SET()
    if not board.GetBoardPolygonOutlines(outline,False):
        raise ValueError('Invalid native board outline')
    perimeter=_polygon(outline)
    return {side:_profile(board,perimeter,side) for side in SIDES}


def _load(board_path):
    path=Path(board_path).resolve()
    digest=sha256(path.read_bytes()).hexdigest()
    return digest,_profiles(str(path),digest)


def _rings(profile):
    return [profile.exterior,*profile.interiors]


def film_stem(side):
    return 'Atelier65-insulation-' + {'Top': 'front', 'Bottom': 'back'}[side]


def _arc(points):
    """Fit a minor arc from start to end. Check the whole polyline within 0.012 mm."""
    ax, ay = points[0]
    bx, by = points[len(points)//2][0] - ax, points[len(points)//2][1] - ay
    cx, cy = points[-1][0] - ax, points[-1][1] - ay
    denom = 2 * (bx*cy - by*cx)
    if abs(denom) < 1e-7:
        return
    a2, b2 = bx*bx+by*by, cx*cx+cy*cy
    x, y = ax+(cy*a2-by*b2)/denom, ay+(bx*b2-cx*a2)/denom
    radius = hypot(ax-x, ay-y)
    if radius > 10 or radius < .1:
        return
    start = angle = atan2(ay-y, ax-x)
    sweep = 0.
    for (u,v), (w,h) in zip(points, points[1:]):
        if (abs(hypot(w-x,h-y)-radius) > .004 or
                abs(hypot((u+w)/2-x,(v+h)/2-y)-radius) > ARC_TOLERANCE):
            return
        next_angle = atan2(h-y, w-x)
        turn = (next_angle-angle+pi) % (2*pi) - pi
        if turn * denom <= 0 or abs(turn) > .8:
            return
        sweep += turn
        angle = next_angle
    if not .08 <= abs(sweep) <= pi+.001:
        return
    mid = (x+radius*cos(start+sweep/2), y+radius*sin(start+sweep/2))
    return tan(sweep/4), mid


def _segments(ring):
    points=list(ring.coords)
    idx=0
    while idx < len(points)-1:
        last=idx+1
        bulge, mid=0., None
        # The first three points always define a circle. Require at least four
        # consecutive points before replacing the original cutter segments.
        for end in range(idx+3,min(idx+65,len(points))):
            arc=_arc(points[idx:end+1])
            if arc is None:
                break
            last=end
            bulge,mid=arc
        yield points[idx],points[last],bulge,mid
        idx=last


def _wire(ring, z):
    edges=[]
    for start,end,_,mid in _segments(ring):
        a,b=cq.Vector(*start,z),cq.Vector(*end,z)
        edge=(cq.Edge.makeThreePointArc(a,cq.Vector(*mid,z),b) if mid else cq.Edge.makeLine(a,b))
        edges.append(edge)
    return cq.Wire.assembleEdges(edges)


def _solid(profile, z):
    outer,*holes=[_wire(ring,z) for ring in _rings(profile)]
    return cq.Solid.extrudeLinear(outer,holes,(0,0,THICKNESS))


def build_films(board_path):
    """Return the two fitted, adhesive-inclusive films in the common assembly frame."""
    _,profiles=_load(board_path)
    return {f'{side} insulation film':_solid(profile,design.BOARD_TOP_Z if side=='Top'
                                             else design.PCB_SEAT_Z-THICKNESS)
            for side,(profile,_) in profiles.items()}


def _read_cut_file(path):
    doc = ezdxf.readfile(path)
    if doc.units != ezdxf.units.MM:
        raise ValueError(f'{path.name}: expected millimetres')
    rings = []
    for entity in doc.modelspace():
        if entity.dxftype() != 'LWPOLYLINE' or not entity.closed or entity.dxf.layer != 'CUT':
            raise ValueError(f'{path.name}: unexpected cutter entity')
        rings.append([(p.x, p.y) for p in make_path(entity).flattening(.001, segments=4)])
    if not rings:
        raise ValueError(f'{path.name}: no closed cutting paths')
    shell, *holes = sorted(rings, key=lambda ring: Polygon(ring).area, reverse=True)
    return Polygon(shell, holes)


def _inspect_exports(profile, dxf, step, z_min):
    cut = _read_cut_file(dxf)
    if not cut.is_valid or len(cut.interiors) != len(profile.interiors):
        raise ValueError(f'{dxf.name}: split, missing or overlapping contours')
    deviation = cut.boundary.hausdorff_distance(profile.boundary)
    if deviation > ARC_TOLERANCE + .002:
        raise ValueError(f'{dxf.name}: cut profile deviates by {deviation:.4f} mm')
    reopened = cq.importers.importStep(str(step)).val()
    bounds = reopened.BoundingBox()
    if len(reopened.Solids()) != 1 or max(abs(bounds.zmin - z_min),
            abs(bounds.zmax - z_min - THICKNESS)) > .0001:
        raise ValueError(f'{step.name}: incorrect number of sheets, height or thickness')
    # The volume is evaluated against the cut paths after the STEP and DXF
    # have both been reopened. DXF flattening is within 0.001 mm per edge.
    volume = reopened.Volume()
    if abs(volume / THICKNESS - cut.area) > cut.length * .0015:
        raise ValueError(f'{step.name}: the cutting drawing and solid disagree')
    return {'maximum_cut_to_design_deviation_mm': deviation,
            'reopened_cut_area_mm2': cut.area, 'reopened_step_volume_mm3': volume,
            'reopened_step_z_mm': [bounds.zmin, bounds.zmax]}


def export_films(board_path, output_dir):
    output=Path(output_dir)
    output.mkdir(exist_ok=True,parents=True)
    digest,profiles=_load(board_path)
    films=build_films(board_path)
    report={'status':'pass','board_sha256':digest,'units':'mm','permanent_thickness_with_adhesive_mm':THICKNESS,
            'cut_profile_tolerance_mm':PROFILE_TOLERANCE,'radial_placement_tolerance_mm':PLACEMENT_TOLERANCE,
            'maximum_adhesive_flow_mm':ADHESIVE_FLOW,'frame':'assembly XY, top view for both sheets',
            'sides':{}}
    for side,(profile,metrics) in profiles.items():
        doc=ezdxf.new('R2010',units=ezdxf.units.MM)
        doc.layers.new('CUT')
        for ring in _rings(profile):
            doc.modelspace().add_lwpolyline([(*start, bulge) for start,_,bulge,_ in _segments(ring)],
                                            format='xyb', close=True, dxfattribs={'layer':'CUT'})
        stem=output/film_stem(side)
        dxf,step=stem.with_suffix('.dxf'),stem.with_suffix('.step')
        doc.saveas(dxf)
        cq.exporters.export(films[f'{side} insulation film'],str(step))
        z_min = design.BOARD_TOP_Z if side == 'Top' else design.PCB_SEAT_Z - THICKNESS
        inspection = _inspect_exports(profile, dxf, step, z_min)
        min_gap = (min(metrics['minimum_clearance_to_reserved_geometry_mm'],
                       metrics['minimum_board_edge_setback_mm'])
                   - inspection['maximum_cut_to_design_deviation_mm'] - .001
                   - PROFILE_TOLERANCE - PLACEMENT_TOLERANCE - ADHESIVE_FLOW)
        if min_gap <= 0:
            raise ValueError(f'{side}: tolerances consume the film clearance')
        report['sides'][side]={**metrics, **inspection, 'minimum_toleranced_gap_mm': min_gap,'dxf_sha256':sha256(dxf.read_bytes()).hexdigest(),
                               'step_sha256':sha256(step.read_bytes()).hexdigest(),
                               'adhesive_normal_in_assembly_z':-1 if side=='Top' else 1}
    (output/'insulation-check.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--board',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    export_films(args.board,args.output)
