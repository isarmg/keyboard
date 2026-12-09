"""Port main's 3.40 mm straight G4 crown without moving USB13's mating geometry."""

import argparse
import json
from pathlib import Path

import cadquery as cq


PREFIX = "Atelier65-USB13-"
CAP_HEIGHT = 3.40
ORIGINAL_HEIGHT = 3.20
ASSEMBLED_TOP = 14.90
TOL = 1e-5


def near(a, b):
    return abs(a - b) < TOL


def read(path):
    return cq.importers.importStep(str(path)).val()


def dimensions(shape):
    b = shape.BoundingBox()
    return (b.xmin, b.ymin, b.zmin, b.xmax, b.ymax, b.zmax)


def extend_cap(cap):
    z = cap.BoundingBox().zmax
    faces = [f for f in cap.Faces()
             if f.geomType() == "PLANE" and near(f.BoundingBox().zmin, z)
             and near(f.BoundingBox().zmax, z)]
    if len(faces) != 1 or faces[0].innerWires():
        raise ValueError("Expected one uninterrupted planar crown")
    crown = faces[0]
    extra = cq.Solid.extrudeLinear(crown.outerWire(), [], (0, 0, CAP_HEIGHT - ORIGINAL_HEIGHT))
    result = cap.fuse(extra).clean()
    if len(result.Solids()) != 1 or not result.isValid():
        raise ValueError("Crown extension did not form one valid solid")
    if not near(result.Volume() - cap.Volume(), extra.Volume()):
        raise ValueError("Unexpected volume change")
    if cap.cut(result).Volume() > TOL:
        raise ValueError("Original mating geometry was removed")
    return result.Solids()[0]


def write(path, shape):
    cq.exporters.export(shape, str(path), exportType="STEP")
    reopened = read(path)
    if len(reopened.Solids()) != len(shape.Solids()) or not all(
        near(x, y) for x, y in zip(dimensions(reopened), dimensions(shape))
    ):
        raise ValueError(f"STEP readback differs: {path}")
    return reopened


def main(source, destination):
    destination.mkdir(parents=True, exist_ok=True)
    for key, width in (("1U-Keycap", 17.0), ("3U-Spacebar", 55.0)):
        filename = f"{PREFIX}{key}.stp"
        cap = read(source / filename)
        bounds = cap.BoundingBox()
        if not near(bounds.zlen, ORIGINAL_HEIGHT) or not near(bounds.xlen, width):
            raise ValueError(f"Unexpected source revision: {filename}")
        write(destination / filename, extend_cap(cap))

    original = read(source / f"{PREFIX}Assembly.stp")
    changed = {17: 0, 55: 0}
    solids = []
    for solid in original.Solids():
        b = solid.BoundingBox()
        if near(b.zmax, ASSEMBLED_TOP) and near(b.zlen, ORIGINAL_HEIGHT) and near(b.ylen, 17):
            w = round(b.xlen)
            if w not in changed or not near(b.xlen, w):
                raise ValueError("Unexpected keycap width in assembly")
            solid = extend_cap(solid)
            changed[w] += 1
        solids.append(solid)
    if len(solids) != 187 or changed != {17: 12, 55: 1}:
        raise ValueError(f"Expected 187 bodies and 13 caps, got {len(solids)} / {changed}")
    reopened = write(destination / f"{PREFIX}Assembly-flat.stp", cq.Compound.makeCompound(solids))
    print(json.dumps({"solids": len(solids), "updated_caps": changed,
                      "assembly_bounds_mm": dimensions(reopened)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Original mechanical folder from 4ad99c7")
    parser.add_argument("destination", type=Path, help="New output directory")
    args = parser.parse_args()
    main(args.source, args.destination)
