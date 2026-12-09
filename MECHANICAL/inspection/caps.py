"""Register the installed cap solids to the front artwork and the two released cap parts."""
import csv
from hashlib import sha256
from math import dist

import cadquery as cq
import numpy as np
from scipy.spatial import cKDTree

import hardware_design as design
from ..keycaps import cap_path
from ..model.components import KEYCAP_SKIRT_Z
from .geometry import require
from .keycap_outline import exterior_planes, read_outlines, measure_wire, OUTLINE_TOLERANCE


def landmarks(solid):
    """Oriented edge interiors, vertices and face centroids/areas include the internal sockets."""
    by_kind = {}
    for edge in solid.Edges():
        curve = edge._geomAdaptor()
        a, b = curve.FirstParameter(), curve.LastParameter()
        points = by_kind.setdefault(('edge', edge.geomType()), [])
        for t in (0, .25, .5, .75, 1):
            points.append(curve.Value(a+(b-a)*t).Coord())
    for face in solid.Faces():
        by_kind.setdefault(('face', face.geomType()), []).append((*face.Center().toTuple(), face.Area()))
    return {kind: np.asarray(samples) for kind, samples in by_kind.items()}


def compare_landmarks(shape, reference, ref):
    measured = landmarks(shape)
    require(measured.keys() == reference.keys(), f'{ref} surface or curve types differ')
    for kind, expected in reference.items():
        actual = measured[kind]
        require(actual.shape == expected.shape, f'{ref} {kind} topology differs')
        for a, b in ((actual, expected), (expected, actual)):
            require(cKDTree(b).query(a)[0].max() < 2e-5, f'{ref} {kind} geometry differs')


def check(assembly, bounds, review):
    with design.PIN_MAP.open(encoding='utf-8-sig', newline='') as stream:
        labels = {row['base']: row['switch'] for row in csv.DictReader(stream)}
    switches = {ref: (x, y) for ref, x, y, _ in design.key_sites()}
    require(len(labels) == len(switches) == 68, 'Expected 68 unique cap labels and axes')
    templates = {}
    results = {}
    checked = {}
    skirt_z = design.STOCK_TOP + KEYCAP_SKIRT_Z
    sources = read_outlines(design.FRONT_LAYOUT)
    sites = ((label, site, units) for units, source in sources.items()
             for label, site in source.sites_by_label.items())
    for label, (x, y, width, height), units in sites:
        ref = labels[label]
        require(ref not in results, f'Duplicate artwork cap {ref}')
        name = f'Keycap {ref}'
        require(units == 1 or ref == 'SW61', '3u space must be on SW61')
        cap, = assembly[name].Solids()
        box = bounds[name]
        cx, cy = switches[ref]
        err_xy = max(dist((x, y), (cx, cy)), dist((box.center.x, box.center.y), (x, y)))
        err_size = max(abs(a-b) for a, b in zip((box.xlen, box.ylen), (width, height)))
        require(max(err_xy, err_size) < 2e-5, f'{name} differs from the front artwork')
        if units not in templates:
            path = cap_path(review, units)
            part, = cq.importers.importStep(str(path)).val().Solids()
            part_skirt, _, _, top = exterior_planes(part)
            require(abs(part_skirt) < 2e-5, f'{units}u standalone skirt datum must be Z=0')
            outline = measure_wire(top.outerWire(), sources[units])
            require(outline['pass'], f'{units}u top contour differs from its registered SVG outlines')
            templates[units] = (part, landmarks(part), outline['all_source_paths_sampled_deviation_bound_mm'],
                                part.BoundingBox().zmin)
        part, expected, deviation, part_low = templates[units]
        require(abs(box.zmin - skirt_z - part_low) < 2e-5, f'{name} lowest solid height differs')
        # Normalise by translation only. A rotated, inverted or mirrored socket
        # remains detectably different unless the actual unprinted part is symmetric.
        local = cap.moved(cq.Location((-cx, -cy, -skirt_z)))
        pose = tuple(round(v, 7) for vector in local.location().toTuple() for v in vector)
        key = (units, local.located(cq.Location()), local.wrapped.Orientation(), pose)
        if key not in checked:
            compare_landmarks(local, expected, name)
            require(abs(local.Volume()-part.Volume()) < 1e-4, f'{name} volume differs from {units}u master')
            local_skirt, _, _, _ = exterior_planes(local)
            require(abs(local_skirt) < 2e-5, f'{name} skirt mounting plane differs')
            checked[key] = skirt_z + local_skirt
        results[ref] = (units, err_xy, err_size, deviation, checked[key], box.zmin)
    require(set(results) == set(switches), 'SVG, pin map and installed keycap identities differ')
    require({key for key in assembly if key.startswith('Keycap ')} ==
            {f'Keycap {ref}' for ref in results}, 'Unexpected installed keycap references')
    heights = {}
    for units in templates:
        group = [row for row in results.values() if row[0] == units]
        heights[f'{units}u'] = {'minimum_installed_skirt_z_mm': round(min(row[4] for row in group), 6),
                                'minimum_installed_solid_z_mm': round(min(row[5] for row in group), 6),
                                'maximum_projection_below_skirt_mm': round(max(row[4]-row[5] for row in group), 6)}
    return {'artwork_sha256': sha256(design.FRONT_LAYOUT.read_bytes()).hexdigest(),
            'part_sha256': {f'{u}u': sha256(cap_path(review, u).read_bytes()).hexdigest() for u in templates},
            'verified_installed_caps': len(results), '1u_count': sum(i[0] == 1 for i in results.values()),
            '3u_reference': 'SW61', '3u_case_center_xy_mm': list(switches['SW61']),
            'maximum_xy_center_error_mm': round(max(i[1] for i in results.values()), 8),
            'maximum_artwork_width_or_height_error_mm': round(max(i[2] for i in results.values()), 8),
            'maximum_sampled_top_outline_deviation_mm': round(max(i[3] for i in results.values()), 6),
            'outline_acceptance_mm': OUTLINE_TOLERANCE, 'nominal_installed_skirt_z_mm': skirt_z,
            'measured_heights': heights,
            'basis': 'Registered SVG outlines use the 1.50 mm front-artwork origin offset and increasing case Y toward the rear. Labels are joined to PCB axis references. Each STEP cap is compared by oriented boundary samples, surface centroids/areas and volume to its standalone master. Blank cap rotations with identical geometry are indistinguishable; legends are separate artwork.'}
