"""Small OpenCascade operations shared by the dimensional inspections."""
import math
from collections import defaultdict

import cadquery as cq
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.gp import gp_Pnt
from OCP.TopAbs import TopAbs_IN


def require(condition, message):
    if not condition:
        raise ValueError(message)


def near(measured, expected):
    return math.isclose(measured, expected, rel_tol=0, abs_tol=2e-5)


def solid(path):
    roots = cq.importers.importStep(str(path)).vals()
    solids = [part for root in roots for part in root.Solids()]
    require(len(solids) == 1 and all(root.isValid() for root in roots), f'{path} must contain one valid solid')
    return solids[0]


def volume(shape):
    return sum(s.Volume() for s in shape.Solids())


def contains(shape):
    classifier = BRepClass3d_SolidClassifier(shape.wrapped)

    def inside(x, y, z):
        classifier.Perform(gp_Pnt(x, y, z), 1e-6)
        return classifier.State() == TopAbs_IN

    return inside


def circular_edges(shape):
    """Full circular edges, indexed by centre XYZ and radius in millimetres."""
    rings = set()
    for edge in shape.Edges():
        if edge.geomType() == 'CIRCLE' and near(edge.Length(), 2 * math.pi * edge.radius()):
            c = edge.arcCenter()
            rings.add(tuple(round(v, 4) for v in (c.x, c.y, c.z, edge.radius())))
    return rings


def vertical_cylinder(face):
    if face.geomType() == 'CYLINDER':
        cylinder = BRepAdaptor_Surface(face.wrapped).Cylinder()
        if near(abs(cylinder.Axis().Direction().Z()), 1):
            return cylinder
    return None


def face_adjacency(faces):
    adjacent = defaultdict(list)
    for face in faces:
        for edge in face.Edges():
            adjacent[edge].append(face)
    return adjacent


def section_at(shape, height):
    return cq.Workplane('XY', origin=(0, 0, height)).newObject([shape]).section().val()


def openings_by_center(faces):
    openings = {}
    for face in faces:
        for wire in face.innerWires():
            b = wire.BoundingBox()
            center = round((b.xmin + b.xmax) / 2, 3), round((b.ymin + b.ymax) / 2, 3)
            require(center not in openings, f'Multiple openings centred at {center}')
            openings[center] = wire
    return openings


def rounded_rectangle(wire, width, height, radius, label, axes=('x', 'y')):
    """Measure a planar rounded rectangle from its four flats and four quarter circles."""
    bounds = wire.BoundingBox()
    dims = [getattr(bounds, a + 'len') for a in axes]
    require(near(dims[0], width) and near(dims[1], height), f'{label} measures {dims}')
    edges = wire.Edges()
    arcs = [e for e in edges if e.geomType() == 'CIRCLE']
    flats = [e for e in edges if e.geomType() == 'LINE']
    require(len(edges) == 8 and len(arcs) == len(flats) == 4, f'{label} is not a rounded rectangle')
    for arc in arcs:
        require(near(arc.radius(), radius) and near(arc.Length(), math.pi * radius / 2),
                f'{label} has an unexpected corner')
    lengths = sorted(e.Length() for e in flats)
    expected = sorted([width - 2 * radius, height - 2 * radius] * 2)
    require(all(near(a, b) for a, b in zip(lengths, expected)), f'{label} has flats {lengths}')
    return [round(d, 5) for d in dims], [round(e.radius(), 5) for e in arcs]
