"""Write one coloured AP214 product; verify every located solid and face colour on reread."""
from collections import Counter
from hashlib import sha256
import re

import cadquery as cq
from OCP.IFSelect import IFSelect_RetDone
from OCP.Interface import Interface_Static
from OCP.Quantity import Quantity_ColorRGBA, Quantity_TOC_sRGB
from OCP.STEPCAFControl import STEPCAFControl_Reader, STEPCAFControl_Writer
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Controller
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDF import TDF_LabelSequence
from OCP.TDocStd import TDocStd_Document
from OCP.XCAFDoc import XCAFDoc_ColorSurf, XCAFDoc_DocumentTool

from export_assembly import bounds


def document():
    return TDocStd_Document(TCollection_ExtendedString('BinXCAF'))


def signature(solid):
    return tuple(round(n, 4) for n in (*bounds(solid),solid.Volume()))


def rgb8(colour):
    return tuple(round(x*255) for x in colour.GetRGB().Values(Quantity_TOC_sRGB))


def export_flat(parts, output):
    solids = [(s,cq.Color(*col).wrapped) for _,shape,col in parts for s in shape.Solids()]
    doc=document()
    shapes=XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    colours=XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    root=shapes.AddShape(cq.Compound.makeCompound([s for s,_ in solids]).wrapped,False)
    TDataStd_Name.Set_s(root,TCollection_ExtendedString('Atelier65-USB13'))
    expected=Counter()
    for solid,colour in solids:
        faces=solid.Faces()
        expected[(signature(solid),rgb8(colour),len(faces))]+=1
        for face in faces:
            label=shapes.AddSubShape(root,face.wrapped)
            if label.IsNull():
                raise ValueError('Flat product does not contain source face')
            colours.SetColor(label,colour,XCAFDoc_ColorSurf)
    STEPControl_Controller.Init_s()
    Interface_Static.SetCVal_s('write.step.schema','AP214IS')
    previous=Interface_Static.IVal_s('write.step.assembly')
    Interface_Static.SetIVal_s('write.step.assembly',0)
    try:
        writer=STEPCAFControl_Writer()
        writer.SetColorMode(True)
        if not writer.Transfer(doc,STEPControl_AsIs) or writer.Write(str(output))!=IFSelect_RetDone:
            raise ValueError('Flat STEP export failed')
    finally:
        Interface_Static.SetIVal_s('write.step.assembly',previous)
    reader=STEPCAFControl_Reader()
    reread=document()
    if reader.ReadFile(str(output))!=IFSelect_RetDone or not reader.Transfer(reread):
        raise ValueError('Flat STEP reread failed')
    shapes=XCAFDoc_DocumentTool.ShapeTool_s(reread.Main())
    colours=XCAFDoc_DocumentTool.ColorTool_s(reread.Main())
    roots=TDF_LabelSequence()
    shapes.GetFreeShapes(roots)
    if roots.Length()!=1 or re.search(rb'\bNEXT_ASSEMBLY_USAGE_OCCURRENCE\s*\(',output.read_bytes()):
        raise ValueError('Flat document must be one product without component references')
    loaded=cq.Shape.cast(shapes.GetShape_s(roots.Value(1)))
    actual=Counter()
    for solid in loaded.Solids():
        palette=set()
        faces=solid.Faces()
        for face in faces:
            colour=Quantity_ColorRGBA()
            if not colours.GetColor(face.wrapped,XCAFDoc_ColorSurf,colour):
                raise ValueError('Missing surface colour')
            palette.add(rgb8(colour))
        if len(palette)!=1:
            raise ValueError('Inconsistent solid colour')
        actual[(signature(solid),palette.pop(),len(faces))]+=1
    if actual!=expected:
        raise ValueError('A solid changed colour, surface count, size or placement')
    return {'free_products':1,'component_occurrences':0,'solids':len(solids),
            'coloured_faces':sum(n*count for (_,_,n),count in actual.items()),
            'colours':len({c for _,c,_ in actual}),
            'bounds_mm':[round(v,6) for v in bounds(loaded)],
            'step_sha256':sha256(output.read_bytes()).hexdigest()}
