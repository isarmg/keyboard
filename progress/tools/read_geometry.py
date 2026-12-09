"""Export the actual board geometries for placement, routing and independent clearance measurements."""
import json
import hashlib
import sys
from pathlib import Path
import pcbnew as k

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from MECHANICAL.model.packages import envelope

board_path = Path(sys.argv[1]).resolve()
board_hash = hashlib.sha256(board_path.read_bytes()).hexdigest()
board = k.LoadBoard(str(board_path))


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
    dims = None if ref.startswith(('SW','H','TP')) or ref=='J1' else envelope(ref,fp)
    pads = []
    for p in f.Pads():
        drill = None
        if p.GetDrillSize().x:
            hole = p.GetEffectiveHoleShape()
            seg = hole.GetSeg()
            drill = [xy(seg.A),xy(seg.B),k.ToMM(hole.GetWidth())/2]
        copper, mask = [], []
        if p.GetAttribute() != k.PAD_ATTRIB_NPTH:
            face = k.F_Cu if p.IsOnLayer(k.F_Cu) else k.B_Cu
            opening = k.F_Mask if face == k.F_Cu else k.B_Mask
            copper = pad_poly(p, face)
            if p.IsOnLayer(opening):
                mask = pad_poly(p, face, p.GetSolderMaskExpansion(opening))
        pads.append(dict(num=p.GetNumber(),net=p.GetNetname(),at=xy(p.GetPosition()),drill=drill,
                         plated=p.GetAttribute()==k.PAD_ATTRIB_PTH,cu=copper,mask=mask,
                         size=xy(p.GetSize()),uuid=p.m_Uuid.AsString(),layers=[i for i,l in enumerate(layers) if p.IsOnLayer(l)]))
    if ref in parts:
        raise ValueError(f"Duplicate footprint reference {ref}")
    parts[ref]=dict(at=pos,angle=f.GetOrientationDegrees(),side=board.GetLayerName(f.GetLayer()),
                    fp=fp, fpid=f.GetFPID().GetUniStringLibId(), value=f.GetValue(),
                    uuid=f.m_Uuid.AsString(), body=dims, pads=pads)
tracks=[]
for t in board.GetTracks():
    via=isinstance(t,k.PCB_VIA)
    assert not isinstance(t,k.PCB_ARC)
    span = [i for i, layer in enumerate(layers) if t.IsOnLayer(layer)] if via else [layers.index(t.GetLayer())]
    tracks.append(dict(id=t.m_Uuid.AsString(),net=t.GetNetname(),layer=-1 if via else layers.index(t.GetLayer()),
                       a=xy(t.GetStart()),b=xy(t.GetEnd()),w=k.ToMM(t.GetWidth(k.F_Cu) if via else t.GetWidth()),
                       layers=span, drill=k.ToMM(t.GetDrillValue()) if via else None,
                       via_type=({k.VIATYPE_THROUGH: 'through', k.VIATYPE_MICROVIA: 'micro'}.get(
                           t.GetViaType(), 'blind_or_buried') if via else None)))
shape=k.SHAPE_POLY_SET()
assert board.GetBoardPolygonOutlines(shape,False)
zones=[]
for z in board.Zones():
    zones.append(dict(name=z.GetZoneName(),net=z.GetNetname(),rule=z.GetIsRuleArea(),outline=contours(z.Outline()),
                      layers=[i for i,l in enumerate(layers) if z.IsOnLayer(l)],
                      no_tracks=z.GetDoNotAllowTracks(),no_vias=z.GetDoNotAllowVias(),
                      fill={} if z.GetIsRuleArea() else {i:contours(z.GetFilledPolysList(l)) for i,l in enumerate(layers) if z.IsOnLayer(l)}))
if board_hash != hashlib.sha256(board_path.read_bytes()).hexdigest():
    raise RuntimeError("PCB changed during geometry export")
out=dict(hash=board_hash,parts=parts,tracks=tracks,zones=zones,edge=contours(shape))
Path(sys.argv[2]).write_text(json.dumps(out,separators=(',',':')),encoding='utf-8')
