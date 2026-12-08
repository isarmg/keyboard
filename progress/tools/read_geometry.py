"""Export the actual board geometries for placement, routing and independent clearance measurements."""
import json
import hashlib
import sys
from pathlib import Path
import pcbnew as k

board_path = Path(sys.argv[1]).resolve()
board = k.LoadBoard(str(board_path))
sys.path.insert(0, str(board_path.parent.parent / "MECHANICAL/.step-work"))
from pcb_components import component_dimensions

layers = [k.F_Cu, k.In1_Cu, k.In2_Cu, k.B_Cu]
def xy(v):
    return [round(k.ToMM(a), 6) for a in (v.x, v.y)]

def contours(shape):
    def ring(c):
        return [xy(c.CPoint(j)) for j in range(c.PointCount())]
    return [[ring(shape.COutline(i)), *[ring(shape.CHole(i,j)) for j in range(shape.HoleCount(i))]]
            for i in range(shape.OutlineCount())]

def pad_poly(p, layer, margin=0):
    result = k.SHAPE_POLY_SET()
    p.TransformShapeToPolygon(result, layer, margin, k.FromMM(.001), k.ERROR_OUTSIDE)
    return contours(result)

parts = {}
for f in board.GetFootprints():
    ref = f.GetReference()
    fp = str(f.GetFPID().GetLibItemName())
    pos = xy(f.GetPosition())
    dims = None if ref.startswith(('SW','H')) or ref=='J1' else component_dimensions(ref,fp)
    pads = []
    for p in f.Pads():
        drill = None
        if p.GetDrillSize().x:
            hole = p.GetEffectiveHoleShape()
            seg = hole.GetSeg()
            drill = [xy(seg.A),xy(seg.B),k.ToMM(hole.GetWidth())/2]
        mask = pad_poly(p,k.F_Cu,p.GetSolderMaskExpansion(k.F_Mask)) if p.IsOnLayer(k.F_Mask) and p.GetAttribute()!=k.PAD_ATTRIB_NPTH else []
        pads.append(dict(num=p.GetNumber(),net=p.GetNetname(),at=xy(p.GetPosition()),drill=drill,
                         plated=p.GetAttribute()==k.PAD_ATTRIB_PTH,cu=pad_poly(p,k.F_Cu) if p.GetAttribute()!=k.PAD_ATTRIB_NPTH else [],mask=mask,
                         size=xy(p.GetSize()),uuid=p.m_Uuid.AsString(),layers=[i for i,l in enumerate(layers) if p.IsOnLayer(l)]))
    parts[ref]=dict(at=pos,angle=f.GetOrientationDegrees(),side=board.GetLayerName(f.GetLayer()),fp=fp,body=dims,pads=pads)
tracks=[]
for t in board.GetTracks():
    via=isinstance(t,k.PCB_VIA)
    assert not isinstance(t,k.PCB_ARC)
    tracks.append(dict(id=t.m_Uuid.AsString(),net=t.GetNetname(),layer=-1 if via else layers.index(t.GetLayer()),
                       a=xy(t.GetStart()),b=xy(t.GetEnd()),w=k.ToMM(t.GetWidth(k.F_Cu) if via else t.GetWidth()),
                       drill=k.ToMM(t.GetDrillValue()) if via else None))
shape=k.SHAPE_POLY_SET()
assert board.GetBoardPolygonOutlines(shape,False)
zones=[]
for z in board.Zones():
    zones.append(dict(name=z.GetZoneName(),net=z.GetNetname(),rule=z.GetIsRuleArea(),outline=contours(z.Outline()),
                      layers=[i for i,l in enumerate(layers) if z.IsOnLayer(l)],
                      no_tracks=z.GetDoNotAllowTracks(),no_vias=z.GetDoNotAllowVias(),
                      fill={} if z.GetIsRuleArea() else {i:contours(z.GetFilledPolysList(l)) for i,l in enumerate(layers) if z.IsOnLayer(l)}))
out=dict(hash=hashlib.sha256(board_path.read_bytes()).hexdigest(),parts=parts,tracks=tracks,zones=zones,edge=contours(shape))
Path(sys.argv[2]).write_text(json.dumps(out,separators=(',',':')),encoding='utf-8')
