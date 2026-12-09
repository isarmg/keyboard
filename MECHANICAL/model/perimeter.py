"""Extrusion outlines for the case's four repeated continuous corners."""
import cadquery as cq
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
from OCP.Geom import Geom_BSplineCurve
from OCP.gp import gp_Pnt
from OCP.TColgp import TColgp_Array1OfPnt
from OCP.TColStd import TColStd_Array1OfInteger, TColStd_Array1OfReal


def corner_wire(xmin, xmax, ymin, ymax, poles, knots, degree=3, multiplicities=None):
    """Join four rotated copies of a clamped corner spline with tangent straight sides.

    The front-left master starts on the front edge and ends on the left edge,
    with its local origin at the intersection of those two extended lines.
    Interior knots are simple by default. Coordinates and bounds are in mm.
    """
    parameters = TColStd_Array1OfReal(1, len(knots))
    knot_multiplicities = TColStd_Array1OfInteger(1, len(knots))
    if multiplicities is None:
        multiplicities = [degree + 1] + [1] * (len(knots) - 2) + [degree + 1]
    for i, value in enumerate(knots, 1):
        parameters.SetValue(i, value)
        knot_multiplicities.SetValue(i, multiplicities[i - 1])

    corners = []
    for transform in (
        lambda u, v: (xmin + u, ymin + v),
        lambda u, v: (xmin + v, ymax - u),
        lambda u, v: (xmax - u, ymax - v),
        lambda u, v: (xmax - v, ymin + u),
    ):
        points = TColgp_Array1OfPnt(1, len(poles))
        for i, (u, v) in enumerate(poles, 1):
            x, y = transform(u, v)
            points.SetValue(i, gp_Pnt(x, y, 0))
        curve = Geom_BSplineCurve(points, parameters, knot_multiplicities, degree, False)
        corners.append(cq.Edge(BRepBuilderAPI_MakeEdge(curve).Edge()))

    edges = []
    for corner, following in zip(corners, corners[1:] + corners[:1]):
        edges.append(corner)
        edges.append(cq.Edge.makeLine(corner.endPoint(), following.startPoint()))
    return cq.Wire.assembleEdges(edges)
