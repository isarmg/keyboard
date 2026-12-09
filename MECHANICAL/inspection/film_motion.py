"""Continuous insertion envelope for the two adhesive-backed insulating sheets."""
from itertools import pairwise
from math import cos, hypot, radians, tan

import cadquery as cq
from OCP.TopAbs import TopAbs_REVERSED
from shapely import make_valid, union_all
from shapely.geometry import MultiPolygon, Polygon, box as rectangle

import hardware_design as design
from MECHANICAL.model.components import box
from MECHANICAL.model.insulation import ADHESIVE_FLOW, PLACEMENT_TOLERANCE, PROFILE_TOLERANCE, THICKNESS
from .geometry import near, require
from .installation import ANGLE_ERROR, BOARD_REGISTRATION, BOARD_THICKNESS_TOLERANCE, PIVOT, swept_box


CHORD = .003
FILM_ALLOWANCE = PROFILE_TOLERANCE + PLACEMENT_TOLERANCE + ADHESIVE_FLOW
CLAMP_DIAMETER_TOLERANCE = .03


def _outline(solid):
    zmax = solid.BoundingBox().zmax
    top = max((f for f in solid.Faces() if f.geomType() == 'PLANE' and
               f.BoundingBox().zlen < 1e-6 and near(f.Center().z, zmax)),
              key=lambda f: f.Area())
    # These released film outlines consist only of circular arcs and straight cuts.
    points = []
    for edge in top.outerWire():
        require(edge.geomType() in ('LINE', 'CIRCLE'), 'Unexpected die-cut edge in insulating film')
        vertices, _ = edge.sample(CHORD)
        if edge.wrapped.Orientation() == TopAbs_REVERSED:
            vertices.reverse()
        if points:
            require((points[-1] - vertices[0]).Length < 1e-5, 'Disconnected film boundary')
        points.extend(vertices[1:] if points else vertices)
    require((points[-1] - points[0]).Length < 1e-5, 'Open film outline')
    # Join the coincident STEP vertices on a micron-subdivision grid. Arc chords
    # can touch across a narrow re-entrant cut; retain all material islands.
    coords = [(round(p.x, 7), round(p.y, 7)) for p in points]
    coords[-1] = coords[0]
    profile = make_valid(Polygon(coords))
    wire = top.outerWire()
    exact_area = cq.Face.makeFromWires(wire).Area()
    require(abs(profile.area - exact_area) < 2 * CHORD * wire.Length(), 'Film outline area disagrees with STEP')
    return profile


def _strips(outline, zmin, zmax):
    xmin, ymin, xmax, ymax = outline.bounds
    cuts = sorted({ymin + i * .30 for i in range(24)} | {ymax - i * .30 for i in range(24)})
    for lo, hi in pairwise(cuts):
        zone = outline.intersection(rectangle(xmin - 1, lo, xmax + 1, hi))
        regions = zone.geoms if isinstance(zone, MultiPolygon) else [zone]
        for region in regions:
            if region.area > 1e-9:
                x0, y0, x1, y1 = region.bounds
                yield box(x0, x1, y0, y1, zmin, zmax)


def _product(a, b):
    values = [x * y for x in a for y in b]
    return min(values), max(values)


def _clamp_bound(y, radius, zmin, zmax, clearance_z, opening, first, last):
    """Lower-bound either vertical clearance or radial aperture margin for a tilted sheet."""
    _, py, pz = PIVOT
    xm, ym, zm = BOARD_REGISTRATION
    low = max(0., radians(min(first.angle, last.angle) - ANGLE_ERROR))
    high = radians(max(first.angle, last.angle) + ANGLE_ERROR)
    sec = (1 / cos(low), 1 / cos(high))
    slope = (tan(low), tan(high))
    start_y, end_y = min(first.y, last.y), max(first.y, last.y)
    # At fixed global Y, inverse rotation gives Zg=pz+(Y-py-dY)*tan+(Zlocal-pz)*sec+dZ.
    vertical = clearance_z - (pz + _product((y - radius - py - end_y - ym,
                                             y + radius - py - start_y + ym), slope)[1] +
                              _product((zmin - pz, zmax - pz), sec)[1] + max(first.z, last.z) + zm)
    # Intersect the fixed vertical cylinder with the tilted sheet. In board XY
    # this is an ellipse with semiaxis at most radius*sec. Its centre travels
    # by (Y-py)*(sec-1) - dY*sec + (Zlocal-pz)*tan across the local aperture.
    terms = (_product((y - py, y - py), (sec[0] - 1, sec[1] - 1)),
             _product((-end_y, -start_y), sec),
             _product((zmin - pz, zmax - pz), slope))
    displacement = max(abs(sum(term[i] for term in terms)) for i in (0, 1))
    radial = opening - (radius * sec[1] + displacement + hypot(xm, ym * sec[1]) + FILM_ALLOWANCE)
    return max(vertical, radial)


def assess(upper, pcb, films, poses):
    """Read installed STEP solids and certify the complete piecewise-linear fixture trajectory."""
    sheets = {side: films[side + ' insulation film'] for side in ('Top', 'Bottom')}
    bounds = {k: v.BoundingBox() for k, v in sheets.items()}
    laminate = pcb.BoundingBox()
    require(near(bounds['Top'].zmin, laminate.zmax) and near(bounds['Bottom'].zmax, laminate.zmin)
            and all(near(b.zlen, THICKNESS) for b in bounds.values()), 'Film placement on laminate')
    # A buffered chord polygon encloses the true outer wire and the radial
    # cutting, placement and adhesive variation. Extra chord allowance also
    # covers the rounded polygon buffer's own chord error.
    outline = union_all([_outline(v) for v in sheets.values()]).buffer(FILM_ALLOWANCE + 2 * CHORD, quad_segs=32)
    slabs = list(_strips(outline, bounds['Bottom'].zmin - BOARD_THICKNESS_TOLERANCE, bounds['Top'].zmax))
    # Slice below the cavity ceiling. The nine clamping annuli are disconnected
    # solids in this slice, while the remaining shell retains its real shelf and corner profiles.
    height = design.PCB_POCKET_Z - .12
    ub = upper.BoundingBox()
    lower = upper.intersect(box(ub.xmin - 1, ub.xmax + 1, ub.ymin - 1, ub.ymax + 1, ub.zmin - 1, height))
    clamps, shell = {}, []
    for solid in lower.Solids():
        b = solid.BoundingBox()
        key = round(b.center.x, 3), round(b.center.y, 3)
        if key in design.screw_sites() and near(b.xlen, 3.60) and near(b.ylen, 3.60):
            require(near(b.zmin, laminate.zmax), f'Clamp seating height at {key}')
            clamps[key] = (b.xlen / 2 + CLAMP_DIAMETER_TOLERANCE / 2, b.zmin - .03)
        else:
            shell.append(solid)
    require(set(clamps) == set(design.screw_sites()) and shell, 'Separate lower case and nine clamp annuli')
    wall = cq.Compound.makeCompound(shell)
    apertures = {}
    for side, film in sheets.items():
        b = bounds[side]
        for x, y in clamps:
            # Orthogonal point-to-solid distance in the middle of a completely
            # extruded sheet is the inscribed radius of the actual STEP aperture.
            apertures[side, x, y] = film.distance(cq.Vertex.makeVertex(x, y, b.center.z))
    rows = []
    def interval(first, last, depth, wall_gap=None, clamp_gap=None):
        # A parent bound already proven positive applies to every true pose
        # in a subinterval. Only refine the still unresolved obstacle.
        if wall_gap is None:
            covers = [swept_box(slab, first, last) for slab in slabs]
            peak = max(s.BoundingBox().zmax for s in covers)
            require(peak < height, 'Film sweep exceeds the inspected upper-case slice')
            sweep = cq.Compound.makeCompound(covers)
            wall_gap = sweep.distance(wall) - 1e-6
        if clamp_gap is None:
            clamp_gap = float('inf')
            for (x, y), (r, z) in clamps.items():
                for side, b in bounds.items():
                    low_z, high_z = b.zmin, b.zmax
                    if side == 'Bottom':
                        low_z -= BOARD_THICKNESS_TOLERANCE
                        high_z += BOARD_THICKNESS_TOLERANCE
                    clamp_gap = min(clamp_gap, _clamp_bound(y, r, low_z, high_z, z,
                                                           apertures[side, x, y], first, last))
        if min(wall_gap, clamp_gap) > 1e-5:
            return wall_gap, clamp_gap, 1
        require(depth < 10, f'Cannot clear film insertion at pitch {first.angle:.5f}..{last.angle:.5f}: '
                f'wall {wall_gap:.6f}, clamp {clamp_gap:.6f}')
        mid = first.midpoint(last)
        resolved = (wall_gap if wall_gap > 1e-5 else None, clamp_gap if clamp_gap > 1e-5 else None)
        a = interval(first, mid, depth + 1, *resolved)
        b = interval(mid, last, depth + 1, *resolved)
        return min(a[0], b[0]), min(a[1], b[1]), a[2] + b[2]
    for first, last in pairwise(poses):
        wall_gap, clamp_gap, count = interval(first, last, 0)
        rows.append({'intervals': count, 'wall_clearance_bound_mm': round(wall_gap, 6),
                     'clamp_pass_margin_mm': round(clamp_gap, 6)})
    return {'status': 'pass', 'poses_checked': len(poses), 'layers': list(sheets),
            'cut_placement_adhesive_radial_allowance_mm': round(FILM_ALLOWANCE, 3),
            'smallest_inscribed_step_window_radius_mm': round(min(apertures.values()), 6),
            'phases': rows, 'clamp_margin_definition': 'Positive vertical separation over the cylinder footprint, '
            'or positive radial fit margin within the local film aperture.', 'scope': 'Rigid adhered films and registered unloaded board. '
            'Each clamping annulus is separated vertically or lies inside its moving film aperture.'}
