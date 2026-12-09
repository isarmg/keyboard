"""Exact local cap perimeter from the keyboard's original, millimetre-scaled front artwork."""
from functools import lru_cache
import math
import re
import xml.etree.ElementTree as ET

import cadquery as cq
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
from OCP.GC import GC_MakeArcOfCircle
from OCP.Geom import Geom_BezierCurve
from OCP.GeomConvert import GeomConvert_CompCurveToBSplineCurve
from OCP.TColgp import TColgp_Array1OfPnt
from OCP.gp import gp_Pnt

import hardware_design as design

SVG_NS = {'s': 'http://www.w3.org/2000/svg'}


def cubic(points):
    poles = TColgp_Array1OfPnt(1, 4)
    for index, point in enumerate(points, 1):
        poles.SetValue(index, point)
    return Geom_BezierCurve(poles)


def arc_midpoint(start, end, radius):
    # SVG uses Y down; its short positive circular arc has its centre to the
    # left of the directed chord in this numeric coordinate system.
    dx, dy = end[0] - start[0], end[1] - start[1]
    chord = math.hypot(dx, dy)
    mx, my = (start[0] + end[0]) / 2, (start[1] + end[1]) / 2
    sagitta = radius - math.sqrt(radius * radius - (chord / 2) ** 2)
    return mx + dy * sagitta / chord, my - dx * sagitta / chord


@lru_cache(maxsize=2)
def profile(units):
    """One exact rational spline per shoulder and one edge per straight side, at Z0."""
    label = {1: 'Esc', 3: 'Space'}[units]
    svg = ET.parse(design.FRONT_LAYOUT)
    path = svg.find(f".//s:g[@id='keycap-outlines']/s:path[@data-label='{label}']", SVG_NS)
    if path is None:
        raise ValueError(f'Missing original {label} keycap outline in {design.FRONT_LAYOUT}')
    # Both reference paths are absolute SVG geometry. Space's placement translate
    # cancels exactly when the cap is centered on its own axis.
    transform = path.get('transform', '')
    if transform and not re.fullmatch(r'translate\([^()]+\)', transform):
        raise ValueError(f'Unsupported keycap transform {transform}')
    groups = [(op, [float(s) for s in raw.replace(',', ' ').split()])
              for op, raw in re.findall(r'([a-zA-Z])([^a-zA-Z]*)', path.attrib['d'])]
    endpoints = [v[-2:] for op, v in groups if op in ('L', 'M')]
    x0 = (max(p[0] for p in endpoints) + min(p[0] for p in endpoints)) / 2
    y0 = (max(p[1] for p in endpoints) + min(p[1] for p in endpoints)) / 2

    def point(xy):
        return gp_Pnt(xy[0] - x0, y0 - xy[1], 0)

    edges = []
    shoulder = None
    current = None
    for op, v in groups:
        end = tuple(v[-2:])
        if op == 'M':
            current = end
            continue
        if op == 'Z':
            break
        if op == 'L':
            if shoulder is None:
                raise ValueError('Missing G4 transition before straight side')
            edges.append(cq.Edge(BRepBuilderAPI_MakeEdge(shoulder.BSplineCurve()).Edge()))
            edges.append(cq.Edge.makeLine(cq.Vector(point(current)), cq.Vector(point(end))))
            shoulder = None
        else:
            if op == 'C':
                curve = cubic([point(current), point(v[:2]), point(v[2:4]), point(end)])
            elif op == 'A' and v[0] == v[1] and v[2:5] == [0., 0., 1.]:
                mid = arc_midpoint(current, end, v[0])
                curve = GC_MakeArcOfCircle(point(current), point(mid), point(end)).Value()
            else:
                raise ValueError(f'Unsupported G4 path command: {op} {v}')
            if shoulder is None:
                shoulder = GeomConvert_CompCurveToBSplineCurve(curve)
            elif not shoulder.Add(curve, 1e-9, True, True, 2):
                raise ValueError(f'Disconnected curve in original {label} outline')
        current = end
    if len(edges) != 8 or shoulder is not None:
        raise ValueError(f'The {label} outline should have four complete rounded shoulders')
    return cq.Wire.assembleEdges(edges)
