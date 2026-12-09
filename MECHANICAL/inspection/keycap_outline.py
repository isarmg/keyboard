"""Compare reopened STEP wires to the original face-layout SVG in millimetres."""
import csv
from dataclasses import dataclass, field
import math
from xml.etree import ElementTree

import numpy as np
from shapely import hausdorff_distance
from shapely.geometry import LineString, MultiLineString
from svgpathtools import Arc, CubicBezier, Line, parse_path
from svgpathtools.parser import parse_transform

from hardware_design import PIN_MAP
from .geometry import require, section_at

CHORD_ERROR = .00001
OUTLINE_TOLERANCE = .001


@dataclass
class Reference:
    points: np.ndarray
    labels: list
    largest_path_difference: float = 0.
    sites_by_label: dict = field(default_factory=dict)


def sample_svg(data):
    """Include all curve endpoints. Bound each curved segment's linear interpolation error."""
    path = parse_path(data)
    require(path.iscontinuous() and path.isclosed(), 'Open or disconnected SVG key outline')
    points = []
    for seg in path:
        if isinstance(seg, CubicBezier):
            p0, p1, p2, p3 = seg.bpoints()
            accel = 6 * max(abs(p0 - 2 * p1 + p2), abs(p1 - 2 * p2 + p3))
        elif isinstance(seg, Arc):
            accel = math.radians(seg.delta) ** 2 * max(seg.radius.real, seg.radius.imag)
        elif isinstance(seg, Line):
            accel = 0.
        else:
            raise ValueError(f'Unsupported SVG key outline segment {type(seg).__name__}')
        # Chord error <= sup |curve"(t)| / (8 n²), including noncircular ellipses.
        n = max(1, math.ceil(math.sqrt(accel / (8 * CHORD_ERROR))))
        points.extend(seg.point(i / n) for i in range(n))
    points.append(path[-1].end)
    return np.array([(p.real, p.imag) for p in points])


def read_outlines(source):
    svg = ElementTree.parse(source).getroot()
    require(svg.get('width') == '268.00mm' and svg.get('height') == '97.00mm'
            and list(map(float, svg.attrib['viewBox'].split())) == [0, 0, 268, 97], 'SVG physical scale')
    group = svg.find("./{*}g[@id='keycap-outlines']")
    require(group is not None and not group.get('transform'), 'Missing or transformed SVG keycap outlines')
    with PIN_MAP.open(encoding='utf-8-sig', newline='') as keys:
        sites = {k['base']: (float(k['native_x_mm']), float(k['native_y_mm'])) for k in csv.DictReader(keys)}
    references = {}
    for path in group:
        label = path.attrib['data-label']
        require(path.tag.rsplit('}', 1)[-1] == 'path', f'{label} SVG outline')
        points = sample_svg(path.attrib['d'])
        if path.get('transform'):
            affine = parse_transform(path.attrib['transform'])
            points = points @ affine[:2, :2].T + affine[:2, 2]
        x, y = sites.pop(label)
        # KiCad and SVG both increase downwards. The artboard is 1.50 mm
        # inwards of the PCB drawing datum on both axes. Local STEP Y points up.
        svg_lo, svg_hi = points.min(axis=0), points.max(axis=0)
        sx, sy = (svg_lo + svg_hi) / 2
        points = (points - [x - 1.50, y - 1.50]) * [1., -1.]
        lo, hi = points.min(axis=0), points.max(axis=0)
        units = 3 if label == 'Space' else 1
        require(np.max(np.abs(lo + hi)) < 2 * OUTLINE_TOLERANCE
                and np.allclose(hi - lo, [55 if units == 3 else 17, 17], atol=OUTLINE_TOLERANCE, rtol=0),
                f'{label} SVG centre or physical size')
        if units not in references:
            references[units] = Reference(points, [])
        ref = references[units]
        # Congruence of all samples is a stronger check than equality of the two bounds.
        if ref.points.shape == points.shape:
            delta = np.linalg.norm(ref.points - points, axis=1).max().item()
        else:
            delta = float(hausdorff_distance(LineString(ref.points), LineString(points)))
        require(delta <= OUTLINE_TOLERANCE, f'{label} differs from its per-size SVG reference by {delta} mm')
        ref.largest_path_difference = max(ref.largest_path_difference, delta)
        ref.labels.append(label)
        ref.sites_by_label[label] = (float(sx + 1.5), float(98.5 - sy), *map(float, svg_hi - svg_lo))
    require(not sites and len(references[1].labels) == 67 and references[3].labels == ['Space'],
            'The source must match all 67 1u keys and the 3u space bar')
    return references


def measure_wire(wire, reference, scale=(1., 1.)):
    step_segments = []
    for edge in wire.Edges():
        points, _ = edge.sample(CHORD_ERROR)
        step_segments.append([(p.x, p.y) for p in points])
    actual = MultiLineString(step_segments)
    source = LineString(reference.points * scale)
    measured = float(hausdorff_distance(actual, source))
    # Each of the other SVG paths was compared above after registering on its actual switch centre.
    combined = measured + reference.largest_path_difference * max(scale)
    return {'step_edge_count': len(step_segments),
            'step_sample_points': sum(map(len, step_segments)),
            'source_sample_points_per_reference': len(reference.points),
            'reference_label': reference.labels[0], 'source_path_count': len(reference.labels),
            'max_registered_source_path_difference_mm': round(reference.largest_path_difference, 9),
            'bidirectional_sampled_hausdorff_mm': round(measured, 9),
            'all_source_paths_sampled_deviation_bound_mm': round(combined, 9),
            'chord_deflection_target_mm': CHORD_ERROR, 'acceptance_mm': OUTLINE_TOLERANCE,
            'pass': combined <= OUTLINE_TOLERANCE}


def exterior_planes(solid):
    """Return skirt Z/face then crown Z/face, independent of a projecting socket."""
    from .geometry import near
    bounds = solid.BoundingBox()
    levels = []
    for face in solid.Faces():
        if face.geomType() != 'PLANE':
            continue
        b = face.BoundingBox()
        if near(b.zlen, 0) and near(b.xlen, bounds.xlen) and near(b.ylen, bounds.ylen):
            levels.append((b.zmin, face))
    require(len(levels) == 2, 'Expected a level full-size skirt lip and crown')
    (bottom_z, skirt), (top_z, crown) = sorted(levels, key=lambda item: item[0])
    return bottom_z, skirt, top_z, crown


def measure_exterior(solid, reference):
    """Use the actual skirt lip, a mid-height slice, and the crown of this STEP."""
    from .geometry import face_adjacency, near

    bottom_z, skirt, top_z, crown = exterior_planes(solid)
    middle_z = (bottom_z + top_z) / 2
    ring = midsection_ring(solid, middle_z)
    sections = [(bottom_z, skirt.outerWire()), (middle_z, ring.outerWire()), (top_z, crown.outerWire())]
    outlines = []
    for z, wire in sections:
        row = measure_wire(wire, reference)
        row['z_from_skirt_datum_mm'] = round(z, 6)
        outlines.append(row)

    # Follow every crown edge to its adjoining exterior wall, independent of
    # the generating feature type. Sample the normals over the full lateral faces.
    adjacency = face_adjacency(solid.Faces())
    pending = {face for edge in crown.outerWire().Edges() for face in adjacency[edge] if face != crown}
    outer = set()
    max_tilt = 0.
    while pending:
        face = pending.pop()
        if face in outer:
            continue
        outer.add(face)
        b = face.BoundingBox()
        require(b.zlen > .00001, 'An exterior wall terminates on a lateral step')
        if not near(b.zmin, bottom_z):
            # STEP may retain a seam between the upper disk and the lower skirt.
            # Across that seam the next face must continue downwards on the same rim.
            seams = [edge for edge in face.Edges() if near(edge.BoundingBox().zmax, b.zmin)]
            require(seams, 'Incomplete lower edge on exterior wall')
            for edge in seams:
                nxt, = [f for f in adjacency[edge] if f != face]
                nb = nxt.BoundingBox()
                require(near(b.zmin, nb.zmax) and nb.zlen > .00001, 'Skirt wall has a horizontal step')
                pending.add(nxt)
        u0, u1, v0, v1 = face.uvBounds()
        for du in (.15, .5, .85):
            for dv in (.15, .5, .85):
                normal, _ = face.normalAt(u0 + du * (u1 - u0), v0 + dv * (v1 - v0))
                max_tilt = max(max_tilt, math.degrees(math.asin(min(1., abs(normal.z)))))
    right_angle = max_tilt <= .001
    return {'skirt_lip_z_mm': round(bottom_z, 6), 'crown_z_mm': round(top_z, 6),
            'skirt_to_crown_height_mm': round(top_z - bottom_z, 6),
            'outer_wall_faces': len(outer), 'normals_sampled_per_wall': 9,
            'max_sidewall_deviation_from_vertical_degrees': round(max_tilt, 8),
            'continuous_wall_z_mm': [round(bottom_z, 6), round(top_z, 6)], 'sections': outlines,
            'pass': bool(outer) and right_angle and all(s['pass'] for s in outlines)}


def midsection_ring(solid, z):
    sections = section_at(solid, z).Faces()
    ring = max(sections, key=lambda f: f.outerWire().BoundingBox().xlen)
    require(len(ring.innerWires()) == 1, f'Keycap skirt must be a closed ring at Z={z}')
    return ring


def skirt_thickness(solid, surface):
    """Probe both limits of each cavity step; ignore separate drive posts in the cup."""
    bottom, top = surface['skirt_lip_z_mm'], surface['crown_z_mm']
    planes = {bottom, top}
    for v in solid.Vertices():
        # Outside the drive sockets. This also catches a tapered entry meeting
        # a vertical cavity without an intervening horizontal face.
        if abs(v.Y) > 4. and bottom < v.Z < top:
            planes.add(round(v.Z, 6))
    samples = []
    levels = sorted(planes)
    for lower, upper in zip(levels, levels[1:]):
        for z in (lower + .0001, upper - .0001):
            if upper - lower <= .0002:
                continue
            faces = section_at(solid, z).Faces()
            ring = max(faces, key=lambda f: f.outerWire().BoundingBox().xlen)
            if not ring.innerWires():
                continue  # Above the cup ceiling the section is the solid crown.
            inner, = ring.innerWires()
            samples.append({'z_from_skirt_datum_mm': round(z, 6),
                            'min_skirt_thickness_mm': round(ring.outerWire().distance(inner), 6)})
    require(samples and min(row['min_skirt_thickness_mm'] for row in samples) > 0,
            'Open or broken cap skirt')
    # The axial gauge is inside the hollow, clear of the central and satellite bosses.
    import cadquery as cq
    gauge = cq.Edge.makeLine((0., 4., bottom + .0001), (0., 4., top + .0001))
    roof, = solid.intersect(gauge).Edges()
    return {'sections': samples, 'roof_thickness_mm': round(roof.Length(), 6),
            'roof_gauge_xy_mm': [0., 4.], 'roof_underside_z_mm': round(roof.BoundingBox().zmin, 6)}
