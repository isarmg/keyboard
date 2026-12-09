"""Export the actual board geometries for placement, routing and independent clearance measurements."""
import json
import hashlib
import sys
from pathlib import Path
import pcbnew as k

board_path = Path(sys.argv[1]).resolve()
board_hash = hashlib.sha256(board_path.read_bytes()).hexdigest()
board = k.LoadBoard(str(board_path))


def component_dimensions(reference, footprint):
    """Return nominal package envelopes in millimeters for the fit audit."""
    if "0402" in footprint:
        return 1.10, 0.60, 0.55
    if "0603" in footprint:
        return 1.70, 0.95, 0.95 if reference.startswith("LED") or reference == "C2" else 0.90
    if "0805" in footprint:
        return 2.10, 1.40, 1.45
    if "UFBGA" in footprint:
        return 10.10, 10.10, 1.20
    if "3225" in footprint:
        return 3.30, 2.60, 0.85
    if "SOT-23-5" in footprint:
        return 2.95, 1.75, 1.45
    if "SOT-363" in footprint:
        return 2.20, 1.35, 1.10
    if "SOT-666" in footprint:
        return 1.70, 1.35, 0.65
    if "TestPoint" in footprint:
        return None
    raise ValueError(f"No package envelope for {reference} ({footprint})")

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
    parts[ref]=dict(at=pos,angle=f.GetOrientationDegrees(),side=board.GetLayerName(f.GetLayer()),fp=fp,body=dims,pads=pads)
tracks=[]
for t in board.GetTracks():
    via=isinstance(t,k.PCB_VIA)
    assert not isinstance(t,k.PCB_ARC)
    span = [i for i, layer in enumerate(layers) if t.IsOnLayer(layer)] if via else [layers.index(t.GetLayer())]
    tracks.append(dict(id=t.m_Uuid.AsString(),net=t.GetNetname(),layer=-1 if via else layers.index(t.GetLayer()),
                       a=xy(t.GetStart()),b=xy(t.GetEnd()),w=k.ToMM(t.GetWidth(k.F_Cu) if via else t.GetWidth()),
                       layers=span, drill=k.ToMM(t.GetDrillValue()) if via else None))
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
