"""Conservative continuous swept volumes of the populated PCB during insertion."""
from math import cos, hypot, radians, sin

import cadquery as cq
from shapely import affinity, union_all
from shapely.geometry import MultiPoint, Polygon, box as rectangle

from MECHANICAL.model.components import box
import hardware_design as design

PITCH = 3.20
SETBACK = 4.10
PIVOT = (design.USB.x, 96.72, design.USB.center_z)


def tilt(shape, angle=PITCH):
    x, y, z = PIVOT
    return shape.rotate(PIVOT, (x+1, y, z), angle)


def obround(width, height, radius, y0, y1):
    x, _, z = PIVOT
    body = box(x-width/2, x+width/2, y0, y1, z-height/2, z+height/2)
    return cq.Workplane(obj=body).edges('|Y').fillet(radius).val()


def slide_polygon(poly, lo, hi):
    points = list(poly.exterior.coords)
    pieces = [affinity.translate(poly, yoff=t) for t in (lo, hi)]
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        if abs(x1 - x2) > 1e-8:
            pieces.append(Polygon([(x1,y1+lo), (x2,y2+lo), (x2,y2+hi), (x1,y1+hi)]))
    return union_all(pieces)


def prism(poly, z0, z1):
    return (cq.Workplane('XY', origin=(0,0,z0)).polyline(list(poly.exterior.coords)[:-1])
            .close().extrude(z1-z0).val())


def enclosing_box(shape):
    b = shape.BoundingBox()
    return box(b.xmin,b.xmax,b.ymin,b.ymax,b.zmin,b.zmax)


def lift(shape):
    points = list(shape.Vertices())
    poly = MultiPoint([(v.X, v.Y) for v in points]).convex_hull
    return prism(poly, min(v.Z for v in points)-10, max(v.Z for v in points))


def slide_box(shape):
    b = shape.BoundingBox()
    return tilt(box(b.xmin,b.xmax,b.ymin-SETBACK,b.ymax,b.zmin,b.zmax))


def swing_box(shape):
    b = shape.BoundingBox()
    _, py, pz = PIVOT
    yz = []
    radius = 0.
    for y in (b.ymin,b.ymax):
        for z in (b.zmin,b.zmax):
            dy, dz = y-py, z-pz
            radius = max(radius, hypot(dy,dz))
            for a in (0.,PITCH/2,PITCH):
                c, s = cos(radians(a)), sin(radians(a))
                yz.append((py+dy*c-dz*s, pz+dy*s+dz*c))
    sagitta = radius * (1-cos(radians(PITCH/4))) + .0001
    ys, zs = zip(*yz)
    return box(b.xmin,b.xmax,min(ys)-sagitta,max(ys)+sagitta,min(zs)-sagitta,max(zs)+sagitta)


def board_envelopes(pcb):
    bounds = pcb.BoundingBox()
    zlo, zhi = bounds.zmin, bounds.zmax
    top = max((f for f in pcb.Faces() if f.BoundingBox().zlen < 2e-6
               and abs(f.Center().z-zhi) < 2e-6), key=lambda f: f.Area())
    points, _ = top.outerWire().sample(.002)
    outline = Polygon([(v.x,v.y) for v in points])
    # The buffer covers the max .002 mm curve chord error. The 0.05 mm
    # projection covers the rotated PCB thickness (0.80 sin 3.2° = .045).
    expanded = slide_polygon(outline,-.05,.05).buffer(.004)
    thin = tilt(prism(expanded,zhi-.002,zhi).translate((0,-SETBACK,0)))
    top_face = max((f for f in thin.Faces() if f.Area()>outline.area*.95),
                   key=lambda f: f.Center().z)
    rise = cq.Solid.extrudeLinear(top_face.outerWire(), [], (0,0,-10.))
    slide = tilt(prism(slide_polygon(outline,-SETBACK,0.).buffer(.006),zlo,zhi))
    # At each Y band, enclose every rotated point in both Y and Z. The convex
    # radial displacement of a rigid point bounds its whole circular arc.
    bands = []
    for y0 in range(int(bounds.ymin)-1, int(bounds.ymax)+1, 8):
        region = outline.intersection(rectangle(bounds.xmin-1,y0,bounds.xmax+1,y0+8))
        if region.is_empty:
            continue
        items = [region] if region.geom_type == 'Polygon' else region.geoms
        for piece in items:
            if piece.geom_type != 'Polygon':
                continue
            c = 1-cos(radians(PITCH))
            s = sin(radians(PITCH))
            zrad = max(abs(zlo-PIVOT[2]), abs(zhi-PIVOT[2]))
            y_minus = -zrad*s - max(0.,y0+8-PIVOT[1])*c
            y_plus = zrad*s + max(0.,PIVOT[1]-y0)*c
            bands.append(slide_polygon(piece,y_minus-.002,y_plus+.002))
    # Bounding the swing of the whole board in Z only cannot exclude a real collision.
    sweep_bounds = swing_box(pcb).BoundingBox()
    swing = prism(union_all(bands).buffer(.004),sweep_bounds.zmin,sweep_bounds.zmax)
    return {'pcb_pitched_raise': rise, 'pcb_pitched_insertion': slide, 'pcb_final_swing': swing}


def rotation_bound(gauge, housing, resolution=None):
    b = gauge.BoundingBox()
    radius = max(hypot(y-PIVOT[1],z-PIVOT[2]) for y in (b.ymin,b.ymax) for z in (b.zmin,b.zmax))
    intervals = [(0., PITCH)]
    certified = []
    sampled = min(tilt(gauge,a).distance(housing) for a in (0.,PITCH))
    while intervals:
        lo, hi = intervals.pop()
        mid = (lo+hi)/2
        tilted = tilt(gauge,mid)
        distance = tilted.distance(housing)
        sampled = min(sampled,distance)
        bound = distance - 2*radius*sin(radians(hi-lo)/4)
        if bound > 1e-5 and (resolution is None or bound >= sampled-resolution):
            certified.append(bound)
        else:
            if distance < 1e-7:
                volume = sum(v.Volume() for v in tilted.intersect(housing, tol=1e-7).Solids())
                if volume > 1e-6:
                    return {'status': 'interference', 'angle_deg': mid, 'volume_mm3': round(volume,9)}
            if hi-lo <= .0001:
                return {'status': 'unresolved', 'interval_deg': [lo,hi], 'distance_mm': distance}
            intervals.extend([(lo,mid),(mid,hi)])
    return {'status': 'pass', 'intervals': len(certified), 'clearance_lower_bound_mm': round(min(certified),6),
            'smallest_sampled_clearance_mm':round(sampled,6)}
