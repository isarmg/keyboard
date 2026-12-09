"""Shape loading and component placements shared by assembly export and CAD sectioning."""
import cadquery as cq
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib


def exact_bounds(shape):
    """Measure the original surfaces even if a prior orthographic view tessellated this shape."""
    bounds = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape.wrapped, bounds, False, False)
    return cq.BoundBox(bounds)


def load_shape(value):
    if isinstance(value, cq.Shape):
        return value
    return cq.importers.importStep(str(value)).val()


def model_leaves(node, parent=None):
    location = node.loc if parent is None else parent * node.loc
    if node.obj is not None:
        yield node.name, node.obj.moved(location)
    for child in node.children:
        yield from model_leaves(child, location)
