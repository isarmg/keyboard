"""Measure the released keyboard STEP assembly. Run as python -m MECHANICAL.verify_assembly."""
from hashlib import sha256
from itertools import combinations
from math import inf, sqrt
import re

import cadquery as cq
import pcbnew

import hardware_design as design
from .inspection import caps as keycaps, courtyards, switch_pins
from .inspection.files import AssemblyFiles, inspect_cli
from .inspection.usb_mount import mating_lip
from .inspection.fasteners import screw_stack_measurements
from .keycaps import TRAVEL
from .model.step import load_shape, model_leaves
from .model.components import box

INTERFERENCE_LIMIT = 1e-6


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def compound(items):
    return cq.Compound.makeCompound(list(items))


def intersection_volume(left, right):
    return sum(s.Volume() for s in left.intersect(right, tol=1e-7).Solids())


def step_parts(path):
    return dict(model_leaves(cq.Assembly.importStep(str(path))))


def lower_bound(a, b):
    gaps = [max(0., getattr(a, axis+'min') - getattr(b, axis+'max'),
                    getattr(b, axis+'min') - getattr(a, axis+'max')) for axis in 'xyz']
    return sqrt(sum(gap * gap for gap in gaps))


def nearest_pairs(pairs, shapes, bounds):
    ranked = sorted((lower_bound(bounds[a], bounds[b]), a, b) for a, b in pairs)
    nearest = (inf, '', '')
    for bound, a, b in ranked:
        if bound > nearest[0] + 1e-7:
            break
        nearest = min(nearest, (shapes[a].distance(shapes[b]), a, b))
    return {'mm': round(nearest[0], 6), 'components': list(nearest[1:])}


def component_clearances(shapes, smt, switches, caps, screws, connector_parts):
    """Check every separately installed part pair, including pairs absent from DRC."""
    components = {name: shapes[name] for name in [*smt, *switches, *caps, *screws]}
    components['J1'] = compound(shapes[name] for name in connector_parts)
    bounds = {name: shape.BoundingBox() for name, shape in components.items()}
    contacts = []
    pairs = 0
    exact = 0
    # One cap is retained by its own switch via modelled pressure ribs. All
    # other independently installed component pairs require positive separation.
    cap_mates = {frozenset((cap, cap.removeprefix('Keycap '))) for cap in caps}
    for a, b in combinations(components, 2):
        if frozenset((a, b)) in cap_mates:
            continue
        pairs += 1
        if lower_bound(bounds[a], bounds[b]) > 1e-6:
            continue
        exact += 1
        if components[a].distance(components[b]) > 1e-6:
            continue
        actual = components[a].intersect(components[b], tol=1e-7)
        volumes = []
        for solid in actual.Solids():
            extent = solid.BoundingBox()
            volumes.append({'volume_mm3': round(solid.Volume(), 8),
                            'bounds_xyz_mm': [[round(getattr(extent, axis+'min'), 5),
                                               round(getattr(extent, axis+'max'), 5)] for axis in 'xyz']})
        contacts.append({'components': [a, b], 'overlap_solids': volumes})
    return {'component_count': len(components), 'pairs_examined': pairs,
            'pairs_requiring_exact_solid_distance': exact, 'minimum_accepted_separation_mm': 1e-6,
            'designed_keycap_socket_mates': len(cap_mates), 'contacts': contacts}


def insulation_clearances(parts, names, port, smt, switches, screws, bounds):
    """Compare reopened die cuts against exact component geometry within each film's Z band."""
    from shapely.geometry import Polygon, box as rectangle
    from shapely.ops import unary_union
    from .inspection.geometry import vertical_cylinder

    def ring(wire):
        from OCP.TopAbs import TopAbs_REVERSED
        points=[]
        for edge in wire:
            vertices,_=edge.sample(.002)
            if edge.wrapped.Orientation()==TopAbs_REVERSED:
                vertices.reverse()
            if points and (points[-1]-vertices[0]).Length>1e-5:
                raise ValueError('Disconnected installed film die cut')
            points.extend(vertices[1:] if points else vertices)
        if (points[-1]-points[0]).Length>1e-5:
            raise ValueError('Open installed film die cut')
        return [(p.x,p.y) for p in points[:-1]]

    def transverse(shape, lower, upper):
        b = shape.BoundingBox()
        return box(b.xmin-.001,b.xmax+.001,b.ymin-.001,b.ymax+.001,lower,upper)

    thickness = design.BASE_RELIEFS.film_thickness
    heights = [(design.BOARD_TOP_Z, design.BOARD_TOP_Z+thickness),
               (design.PCB_SEAT_Z-thickness, design.PCB_SEAT_Z)]
    overlaps = {}
    rows = {}
    for name,(bottom,top) in zip(names,heights):
        sheet=parts[name]
        span=bounds[name]
        if max(abs(span.zmin-bottom),abs(span.zmax-top))>2e-5 or not sheet.isValid():
            raise ValueError(f'{name} has incorrect registration or broken geometry')
        broad=[f for f in sheet.Faces() if abs(f.BoundingBox().zmin-bottom)<2e-5 and f.BoundingBox().zlen<2e-5]
        flat_faces=[Polygon(ring(f.outerWire()),[ring(w) for w in f.innerWires()]) for f in broad]
        if abs(sum(g.area for g in flat_faces)-sum(f.Area() for f in broad)) > .003*sum(g.length for g in flat_faces):
            raise ValueError('Reopened insulation cut areas differ from the STEP faces')
        material=unary_union(flat_faces).buffer(.006)
        if not broad or not material.is_valid:
            raise ValueError(f'{name} has invalid planar cut contours')
        exact = 0
        for other in ['Upper','Base','PCB',*port,*smt,*switches,*screws]:
            if bounds[other].zmin>=top-1e-8 or bounds[other].zmax<=bottom+1e-8:
                continue
            pieces=parts[other].Solids()
            if other in ('Upper','Base'):
                # The metal shell has a large bounding box but only its rim
                # and nine bearing pads remain inside the film's thickness.
                pieces=parts[other].intersect(transverse(parts[other],bottom,top)).Solids()
            for solid in pieces:
                b=solid.BoundingBox()
                if b.zmin>=top-1e-8 or b.zmax<=bottom+1e-8:
                    continue
                region=rectangle(b.xmin-.001,b.ymin-.001,b.xmax+.001,b.ymax+.001)
                if not material.intersects(region):
                    continue
                # A cylindrical post's bounding square includes empty corners.
                # The exact disk is a tighter conservative XY cover.
                faces=solid.Faces()
                if len(faces)==3:
                    disk=next((vertical_cylinder(f) for f in faces if f.geomType()=='CYLINDER'),None)
                    if disk is not None:
                        from shapely.geometry import Point
                        c=disk.Location(); region=Point(c.X(),c.Y()).buffer(disk.Radius()+.003,quad_segs=48)
                        if not material.intersects(region):
                            continue
                if other in ('Upper','Base') and b.xlen>250:
                    # Split the exact sleeve into physical strips before
                    # comparing it with the die cuts near its boundary.
                    cells=[]
                    for xx in range(0,272,15):
                        cells.extend(solid.intersect(box(xx,xx+15,0,100,bottom,top)).Solids())
                else:
                    cells=[solid]
                for cell in cells:
                    cb=cell.BoundingBox(); xy=rectangle(cb.xmin-.001,cb.ymin-.001,cb.xmax+.001,cb.ymax+.001)
                    common=material.intersection(xy)
                    polygons=[common] if common.geom_type=='Polygon' else getattr(common,'geoms',[])
                    for polygon in polygons:
                        if polygon.geom_type!='Polygon' or polygon.area<1e-10:
                            continue
                        # Only around a possible conflict: cut the actual STEP
                        # sheet with the local witness and measure true solids.
                        x0,y0,x1,y1=polygon.bounds
                        local=sheet.intersect(box(x0-.001,x1+.001,y0-.001,y1+.001,bottom-.001,top+.001))
                        exact+=1
                        measure=intersection_volume(local,cell)
                        if measure>INTERFERENCE_LIMIT:
                            overlaps[name+'/'+other]=round(overlaps.get(name+'/'+other,0)+measure,8)
        rows[name]={'z_interval_mm':[round(span.zmin,5),round(span.zmax,5)],
                    'material_volume_mm3':round(sheet.Volume(),5),'local_exact_booleans':exact}
    return {'sheets':rows,'overlaps':overlaps}


class Skin:
    """Rank faces by the AABB lower bound before measuring the exact B-rep distance."""
    def __init__(self, shape):
        self.faces = [(face.BoundingBox(), face) for face in shape.Faces()]

    def distance(self, item, bounds):
        nearest = inf
        for bound, face in sorted(((lower_bound(bounds, b), f) for b, f in self.faces),
                                  key=lambda pair: pair[0]):
            if bound > nearest + 1e-7:
                break
            nearest = min(nearest, face.distance(item))
        return round(nearest, 6)


def cap_stroke(assembly, bounds, caps, upper):
    """Use vertical separation where possible. Socket projections can travel into an empty switch hole."""
    closest = inf
    overlapping_z_ranges = []
    for name in caps:
        gap_z = bounds[name].zmin - TRAVEL - bounds['Upper'].zmax
        if gap_z > 0:
            closest = min(closest, gap_z)
            continue
        overlapping_z_ranges.append(name)
        intervals = [(0., TRAVEL)]
        while intervals:
            lo, hi = intervals.pop()
            mid = (lo + hi) / 2
            moved = assembly[name].moved(cq.Location((0, 0, -mid)))
            measured = upper.distance(moved, moved.BoundingBox())
            # Distance to the stationary solid changes by at most half the
            # interval on either side of its midpoint. Allow for rounding in Skin.
            lower = measured - (hi - lo)/2 - 1e-6
            if lower > 0:
                closest = min(closest, lower)
            elif measured <= 1e-6 or hi - lo < 1e-5:
                overlap = intersection_volume(moved, assembly['Upper'])
                if overlap > INTERFERENCE_LIMIT:
                    raise ValueError(f'{name} intersects the upper by {overlap:.6f} mm³ at {mid:.6f} mm travel')
                raise ValueError(f'{name} upper-shell clearance unresolved at travel {lo:.6f}–{hi:.6f} mm')
            else:
                intervals.extend(((lo, mid), (mid, hi)))
    return {'travel_mm': TRAVEL, 'minimum_clearance_lower_bound_mm': round(closest, 6),
            'caps_requiring_surface_distances': overlapping_z_ranges}


def summarize_step(path, shape):
    bounds = shape.BoundingBox()
    return {'sha256': digest(path), 'solids': len(shape.Solids()),
            'extents_mm': [round(getattr(bounds, a+'len'), 6) for a in 'xyz']}


def registration(assembly, bounds, smt, switches, base_skin, board_path):
    """Compare the released STEP placements and switch blades to native PCB coordinates."""
    board = pcbnew.LoadBoard(str(board_path))
    footprints = {fp.GetReference(): fp for fp in board.GetFootprints()}
    populated = {ref for ref,fp in footprints.items()
                 if not fp.IsDNP() and not re.fullmatch(r'(?:H|TP)\d+',ref)}
    if populated != set([*smt,*switches,'J1']):
        raise ValueError(f'PCB and assembly designators differ: {sorted(populated ^ set([*smt,*switches,"J1"]))}')
    center_error = 0.
    for ref in [*smt, *switches, 'J1']:
        fp = footprints[ref]
        if fp.IsDNP():
            raise ValueError(f'{ref} is not fitted on the PCB')
        position = fp.GetPosition()
        x,y = design.pcb_to_case(pcbnew.ToMM(position.x),pcbnew.ToMM(position.y))
        if ref == 'J1':
            shroud_y, rim = mating_lip(assembly['J1_shell'])
            tongue_y = assembly['J1_housing'].BoundingBox().ymax
            step_y = tongue_y + design.USB.footprint_origin_to_tongue
            step_x = rim.center.x
            if abs(tongue_y-shroud_y-design.USB.tongue_to_shroud) > 2e-5:
                raise ValueError('Half-shield setback from the exposed tongue differs from the drawing')
            if abs(rim.center.z - design.USB.center_z) > 2e-5:
                raise ValueError(f'USB mating axis at Z={rim.center.z:.6f} differs from its case datum')
        else:
            step_x, step_y = bounds[ref].center.x, bounds[ref].center.y
        center_error = max(center_error, abs(step_x-x), abs(step_y-y))
    if center_error > 2e-5:
        raise ValueError(f'PCB/STEP package placement error {center_error} mm')
    # SW7 is the back-row switch immediately beside the left shield stake.
    # Report the fitted emitter registration; optical intensity and direction
    # need the populated board and the purchased translucent switch.
    emitter = assembly['LED107']
    led = bounds['LED107'].center
    sw = footprints['SW7'].GetPosition()
    sx,sy = design.pcb_to_case(pcbnew.ToMM(sw.x),pcbnew.ToMM(sw.y))
    optical = {'switch':'SW7','emitter':'LED107','center_offset_from_switch_xy_mm':
               [round(led.x-sx,5),round(led.y-sy,5)],
               'package_to_switch_solid_mm':round(emitter.distance(assembly['SW7']),6),
               'package_to_connector_mm':round(min(emitter.distance(p) for n,p in assembly.items()
                                                     if n.startswith('J1_')),6),
               'physical_check':'Compare key illumination and uniformity with the other switches.'}
    measured = switch_pins.inspect(assembly, footprints, switches, base_skin)
    blade_error = max(p['center_error_mm'] for row in measured['switches'] for p in row['pins'])
    return {'smt_centers':len(smt),'switch_centers':len(switches),
            'J1_datum':'Native footprint origin, located from the exposed tongue tip along the insertion axis and centred on the inner shield.',
            'maximum_axis_center_error_mm':round(center_error,7),
            'maximum_switch_blade_to_plated_pad_axis_error_mm':round(blade_error,7), 'switch_interfaces': measured,'usb_adjacent_emitter':optical}


def installed_fasteners(assembly, bounds):
    """Measure the actual seated screw STEP tips against each measured blind bore."""
    holes = screw_stack_measurements(assembly['Upper'], assembly['Base'])['released_step_seats_and_pilots']
    rows = []
    contact_witnesses = []
    pcb = assembly['PCB']
    pcb_bounds = bounds['PCB']
    for index, hole in enumerate(holes, 1):
        name = f'Case screw H{index}'
        bolt = bounds[name]
        x, y = hole['xy_mm']
        expected_head = bounds['Base'].zmin + hole['nominal_head_recess_mm']
        if max(abs(bolt.center.x - x), abs(bolt.center.y - y),
               abs(bolt.zmin - expected_head), abs(bolt.zlen - 6.)) > 2e-5:
            raise ValueError(f'{name}: screw axis, length or countersunk seating differs')
        clearance = hole['pilot_floor_z_mm'] - bolt.zmax
        if clearance <= 0:
            raise ValueError(f'{name}: installed tip reaches the blind hole floor')
        if (abs(pcb_bounds.zmin-hole['lower_boss_z_mm']) > 2e-5
                or abs(pcb_bounds.zmax-hole['upper_clamp_z_mm']) > 2e-5):
            raise ValueError(f'{name}: PCB is not clamped against both bearing faces')
        # Only the common pressure area is loaded. The Ø2.00 NPTH is wider
        # than the lower Ø1.90 support bore and matches the upper clearance bore.
        at = (x, y, pcb_bounds.zmin)
        outer = cq.Solid.makeCylinder(1.80, pcb_bounds.zlen, at)
        inner = cq.Solid.makeCylinder(1.00, pcb_bounds.zlen, at)
        contact_witnesses.append(outer.cut(inner))
        rows.append({'screw': name, 'head_z_mm': round(bolt.zmin, 6), 'tip_z_mm': round(bolt.zmax, 6),
                     'tip_to_blind_floor_mm': round(clearance, 6),
                     'nominal_loaded_PCB_ring_area_mm2': round(contact_witnesses[-1].Volume()/pcb_bounds.zlen, 6)})
    missed = sum(s.Volume() for s in compound(contact_witnesses).cut(pcb).Solids())
    if missed > INTERFERENCE_LIMIT:
        raise ValueError(f'PCB has {missed:.6f} mm³ missing under the nine opposed clamp rings')
    return rows


def measure(files=AssemblyFiles()):
    """Check the physical stack and placement against the supplied native board."""
    path = files.review / 'Atelier65-Assembly.step'
    a = step_parts(path)
    smt = sorted(ref for ref in a if re.fullmatch(r'(?:C|R|LED|U|FB|Y)\d+', ref))
    switches = sorted(ref for ref in a if re.fullmatch(r'SW\d+', ref))
    screws = [k for k in a if k.startswith('Case screw H')]
    caps = [k for k in a if k.startswith('Keycap SW')]
    port = [k for k in a if k.startswith('J1_')]
    films = ['Top insulation film', 'Bottom insulation film']
    if set(a) != set(['Upper', 'Base', 'PCB', *smt, *switches, *screws, *caps, *port, *films]):
        raise ValueError('Assembly contains an unclassified leaf')
    if len(caps) != len(switches) or len(screws) != len(design.screw_sites()):
        raise ValueError('Incomplete assembly')
    bounds = {k: v.BoundingBox() for k, v in a.items()}
    case = {k: Skin(a[k]) for k in ('Upper', 'Base')}
    placement = registration(a, bounds, smt, switches, case['Base'], files.board)
    keycap_registration = keycaps.check(a, bounds, files.review)
    pcb = a['PCB']
    print('Measuring package distances to the upper, base and switches', flush=True)
    each = {}
    for ref in smt:
        active = a[ref]
        gaps = {k: v.distance(active, bounds[ref]) for k, v in case.items()}
        near = nearest_pairs(((ref, s) for s in switches), a, bounds)
        each[ref] = {**gaps, 'switch': near['components'][1], 'switch_gap_mm': near['mm']}
    smt_set = compound(a[n] for n in smt)
    switch_set = compound(a[n] for n in switches)
    port_set = compound(a[n] for n in port)
    bolts = compound(a[n] for n in screws)
    clearance_audit = component_clearances(a, smt, switches, caps, screws, port)
    seated = {}
    cases = [(f'{group}_to_{name}', shape, a[name])
             for group, shape in [('switches', switch_set), ('smt', smt_set), ('usb', port_set)]
             for name in ('Upper', 'Base', 'PCB')]
    cases.extend([('case_to_base', a['Upper'], a['Base']), ('pcb_to_upper', pcb, a['Upper']),
                  ('pcb_to_base', pcb, a['Base']), ('usb_to_switches', port_set, switch_set),
                  ('fasteners_to_pcb', bolts, pcb),
                  ('fasteners_to_base', bolts, a['Base'])])
    # The shanks overlap the pilot bores' thread stock intentionally. Their contact
    # with the tapped upper is outside a nominal smooth-shank intersection check.
    for name, left, right in cases:
        seated[name] = round(intersection_volume(left, right), 9)
        print(name, seated[name], flush=True)
    films_check = insulation_clearances(a, films, port, smt, switches, screws, bounds)
    spacings = nearest_pairs(combinations(smt, 2), a, bounds)
    key_gap = min(bounds[n].zmin for n in caps) - TRAVEL - bounds['Upper'].zmax
    lowest_skirt = min(level['minimum_installed_skirt_z_mm'] for level in keycap_registration['measured_heights'].values())
    skirt_gap = lowest_skirt - TRAVEL - bounds['Upper'].zmax
    cap_motion = cap_stroke(a, bounds, caps, case['Upper'])
    bare_path = files.review / 'Atelier65-Bare-PCB.step'
    bare = load_shape(bare_path)
    aligned = bare.translate((0, design.CASE_Y_DATUM, design.PCB_SEAT_Z))
    populated_path = files.review / 'Atelier65-Populated-PCB.step'
    populated = step_parts(populated_path)
    if set(populated) != set(['PCB', *port, *smt, *films]):
        raise ValueError('Populated-board content differs from full assembly')
    for ref, standalone in populated.items():
        installed = a[ref]
        size = standalone.BoundingBox()
        if any(abs(getattr(size, key) - getattr(bounds[ref], key)) > 2e-5
               for key in ('xmin','xmax','ymin','ymax','zmin','zmax')):
            raise ValueError(f'{ref} position differs between populated board and assembly')
        if abs(standalone.Volume() - installed.Volume()) > INTERFERENCE_LIMIT:
            raise ValueError(f'{ref} volume differs between populated board and assembly')
    # Both B-reps are exported from the same body. STEP round trips can perturb
    # the integral by a few nanolitres; compare the solids in their installed frame.
    mismatch = max(sum(s.Volume() for s in x.cut(y).Solids()) for x, y in
                   [(aligned, pcb), (pcb, aligned)])
    warnings = courtyards.check(a, files.board, files.board.with_name('drc.json'))
    smt_intersections = {f'{ref}/{name}': round(intersection_volume(a[ref], a[name]), 9)
                         for ref, gaps in each.items() for name in case if gaps[name] == 0.0}
    return {'pcb_sha256': digest(files.board), 'upper_sha256': digest(files.housing / 'ATELIER65_UPPER.stp'),
            'base_sha256': digest(files.housing / 'ATELIER65_BASE.stp'), 'units': 'mm',
            'models': 'Released STEP boundary representations. Switches and keycaps are nominal external models; SMT uses package envelopes with 0.05 mm allowance. No physical sample or solder meniscus measured.',
            'smt_placements': len(smt), 'switch_count': len(switches), 'keycap_count': len(caps),
            'native_pcb_to_step_registration': placement,
            'screw_count': len(screws), 'installed_screws': installed_fasteners(a, bounds),
            'connector_model_leaves': port,
            'reopened_step_files': {'Bare-PCB': summarize_step(bare_path, bare),
                                    'Populated-PCB': summarize_step(populated_path, compound(populated.values())),
                                    'Assembly': summarize_step(path, compound(a.values()))},
            'bare_to_installed_pcb_max_directional_volume_difference_mm3': round(mismatch, 8),
            'pcb_nominal_thickness_mm': round(bare.BoundingBox().zlen, 6),
            'intersection_limit_mm3': INTERFERENCE_LIMIT, 'intersections_mm3': seated,
            'touching_or_interfering_smt_to_case_mm3': smt_intersections,
            'projected_courtyard_review': warnings,
            'keycap_registration': keycap_registration,
            'independent_component_clearances': clearance_audit,
            'adhesive_insulation_films': films_check,
            'minimum_SMT_package_to_package_mm': spacings,
            'minimum_smt_or_port_envelope_to_switch_model': nearest_pairs(
                ((ref, s) for ref in [*smt, *port] for s in switches), a, bounds),
            'minimum_smt_to_case_mm': {k: min((v[k], ref) for ref, v in each.items()) for k in case},
            'each_smt_to_case_and_nearest_switch_mm': each,
            'c2_to_SW21_minimum_mm': round(a['C2'].distance(a['SW21']), 6),
            'minimum_keycap_to_upper_z_gap_at_3_05_mm_travel': round(key_gap, 6),
            'minimum_skirt_to_upper_z_gap_at_3_05_mm_travel': round(skirt_gap, 6),
            'keycap_stroke_to_upper': cap_motion,
            'keycap_to_switch_motion': 'keycap-motion.json',
            'unmodeled_hardware': 'Solder fillets and formed screw threads are not modeled.',
            'status': 'pass' if not films_check['overlaps'] and not clearance_audit['contacts'] and max([mismatch, *seated.values()]) <= INTERFERENCE_LIMIT
                      and spacings['mm'] > 0 and cap_motion['minimum_clearance_lower_bound_mm'] > 0 and
                      (warnings['minimum_mm'] is None or warnings['minimum_mm'] > 0) and
                      min(min(v['Upper'], v['Base'], v['switch_gap_mm']) for v in each.values()) > 0 else 'interference',
            'motion_and_socket_tolerances': 'USB-port-check.json'}


if __name__ == '__main__':
    raise SystemExit(inspect_cli(measure, 'assembly-check.json'))
