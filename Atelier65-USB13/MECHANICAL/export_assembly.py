"""Write and reopen a named, single-root AP214 assembly. Input parts use assembly coordinates."""

import argparse
import json
from pathlib import Path

import cadquery as cq
from cadquery.occ_impl.exporters.assembly import exportAssembly
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.IFSelect import IFSelect_RetDone
from OCP.Interface import Interface_Static
from OCP.STEPControl import STEPControl_Controller
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDF import TDF_Label, TDF_LabelSequence
from OCP.TDocStd import TDocStd_Document
from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ShapeTool


def bounds(shape):
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape.wrapped, box, False, False)
    return box.Get()


def label_name(label):
    attr = TDataStd_Name()
    return attr.Get().ToExtString() if label.FindAttribute(TDataStd_Name.GetID_s(), attr) else ''


def validate_step(path, root_name, expected):
    """Resolve the assembly from its displayed root, not via a global list of STEP entities."""
    reader = STEPCAFControl_Reader()
    doc = TDocStd_Document(TCollection_ExtendedString('BinXCAF'))
    if reader.ReadFile(str(path)) != IFSelect_RetDone or not reader.Transfer(doc):
        raise ValueError(f'Cannot import exported STEP: {path}')
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    roots = TDF_LabelSequence()
    tool.GetFreeShapes(roots)
    if roots.Length() != 1:
        raise ValueError('STEP does not contain exactly one free product')
    root = roots.Value(1)
    st = XCAFDoc_ShapeTool
    occurrences = TDF_LabelSequence()
    if label_name(root) != root_name or not st.GetComponents_s(root, occurrences):
        raise ValueError('Named root is not an assembly')
    actual = set()
    max_bound_error = max_volume_error = 0.
    for i in range(1, occurrences.Length() + 1):
        item = occurrences.Value(i)
        name, ref = label_name(item), TDF_Label()
        if name not in expected or name in actual or not st.GetReferredShape_s(item, ref):
            raise ValueError(f'Unexpected/missing component reference: {name}')
        if label_name(ref) != name or not st.IsSimpleShape_s(ref):
            raise ValueError(f'{name}: component definition is not a named part')
        located = cq.Shape.cast(st.GetShape_s(item))
        solids = located.Solids()
        if len(solids) != 1 or not solids[0].Faces():
            raise ValueError(f'{name}: instance has no single displayable solid')
        wanted_bounds, wanted_volume = expected[name]
        error = max(abs(a-b) for a, b in zip(bounds(solids[0]), wanted_bounds))
        volume_error = abs(solids[0].Volume() - wanted_volume) / max(1., abs(wanted_volume))
        if error > 1e-5 or volume_error > 1e-5:
            raise ValueError(f'{name}: changed geometry/placement ({error:g} mm, volume {volume_error:g})')
        max_bound_error = max(max_bound_error, error)
        max_volume_error = max(max_volume_error, volume_error)
        actual.add(name)
    whole = cq.Shape.cast(st.GetShape_s(root))
    if actual != set(expected) or len(whole.Solids()) != len(expected):
        raise ValueError('Root does not contain every source solid')
    b = bounds(whole)
    return dict(root_product=root_name, free_roots=roots.Length(), component_occurrences=len(actual),
                solids=len(whole.Solids()), overall_mm=[round(b[n+3]-b[n], 6) for n in range(3)],
                bounds_mm=[round(v, 6) for v in b], max_per_solid_bound_error_mm=max_bound_error,
                max_scaled_volume_error=max_volume_error)


def export_assembly(parts, output, *, name='Atelier65-USB13-Assembly'):
    """Take (name, shape[, RGB]) tuples; a compound gets one named part per constituent solid."""
    assembly = cq.Assembly(name=name)
    expected = {}
    for entry in parts:
        part, shape, *rgb = entry
        solids = shape.Solids()
        if not solids:
            raise ValueError(f'{part}: empty shape')
        for i, solid in enumerate(solids, 1):
            label = part if len(solids) == 1 else f'{part}-{i:03d}'
            if not label or label == name or label in expected:
                raise ValueError(f'Empty or repeated part name: {label}')
            b = bounds(solid)
            loc = cq.Location(tuple((b[n]+b[n+3])/2 for n in range(3)))
            color = cq.Color(*(rgb[0] if rgb else (.68, .72, .76)))
            assembly.add(solid.moved(loc.inverse), name=label, loc=loc, color=color)
            expected[label] = b, solid.Volume()
    STEPControl_Controller.Init_s()
    Interface_Static.SetCVal_s('write.step.schema', 'AP214IS')
    if not expected or not exportAssembly(assembly, str(output)):
        raise ValueError('No solids exported')
    return validate_step(output, name, expected)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Flat fallback STEP with the final, placed bodies; left unchanged')
    parser.add_argument('output', type=Path, help='New assembly STEP; must differ from the source')
    parser.add_argument('--report', type=Path, help='Write the assembly round-trip checks as JSON')
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve():
        parser.error('Do not overwrite the geometry source')
    inputs = cq.importers.importStep(str(args.source)).vals()
    bodies = [s for shape in inputs for s in shape.Solids()]
    result = export_assembly(((f'Body-{i:03d}', s) for i, s in enumerate(bodies, 1)), args.output)
    evidence = json.dumps(result, indent=2) + '\n'
    if args.report:
        args.report.write_text(evidence, encoding='utf-8')
    print(evidence, end='')
