"""Read a STEP using FreeCAD's importer and verify the visible assembly graph."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import FreeCAD
import Import
import Part


def check(path, expected):
    document = FreeCAD.newDocument("USB13Readback")
    Import.insert(str(path), document.Name)
    root, = [obj for obj in document.RootObjects if obj.TypeId == "App::Part"]
    parts = [obj for obj in root.Group if obj.TypeId == "Part::Feature"]
    if not root.Visibility or len(parts) != expected["component_occurrences"] or any(
        not obj.Visibility or len(obj.Shape.Solids) != 1 or not obj.Label for obj in parts
    ):
        raise ValueError("Only visible, individually located solids are allowed in the assembly")
    shape = root.Shape
    bbox = shape.BoundBox
    dims = [bbox.XLength, bbox.YLength, bbox.ZLength]
    if len(shape.Solids) != expected["solids"] or any(
        abs(a - b) > 1e-4 for a, b in zip(dims, expected["overall_mm"])
    ):
        raise ValueError("FreeCAD readback differs from the source")
    vertices, triangles = shape.tessellate(.12)
    if not triangles:
        raise ValueError("No display mesh was generated")
    return {"freecad": FreeCAD.Version()[:3], "kernel": Part.OCC_VERSION,
            "root": root.Label, "visible_direct_parts": len(parts), "bbox_mm": dims,
            "tessellated_vertices": len(vertices), "triangles": len(triangles),
            "assembly_sha256": sha256(path.read_bytes()).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", type=Path)
    parser.add_argument("expected", type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.step, json.loads(args.expected.read_text())["assembly"]), indent=2))
