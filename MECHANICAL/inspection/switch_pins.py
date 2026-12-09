"""Measure the direct-solder PG1353 interfaces on the reopened keyboard assembly."""
from collections import Counter, defaultdict
import math

import cadquery as cq
import pcbnew

import hardware_design as design
from .geometry import near, require, vertical_cylinder


def xy(point):
    return design.pcb_to_case(pcbnew.ToMM(point.x), pcbnew.ToMM(point.y))


def key(x, y):
    return round(x, 5), round(y, 5)


def barrel_index(pcb):
    holes = defaultdict(list)
    for face in pcb.Faces():
        cyl = vertical_cylinder(face)
        if cyl is not None:
            p = cyl.Location()
            holes[key(p.X(), p.Y())].append((cyl.Radius(), face))
    return holes


def hole(holes, position, diameter, board):
    faces = [(radius, f) for radius, f in holes[position] if near(radius * 2, diameter)]
    require(faces, f'No Ø{diameter} STEP bore at {position}')
    # A split STEP seam or copper skin may subdivide the cylindrical wall. The
    # total cylinder area must still cover the full board thickness and angle.
    radius = faces[0][0]
    area = sum(f.Area() for _, f in faces)
    require(near(area, 2 * math.pi * radius * board.zlen)
            and near(min(f.BoundingBox().zmin for _, f in faces), board.zmin)
            and near(max(f.BoundingBox().zmax for _, f in faces), board.zmax),
            f'Incomplete circular bore at {position}')
    return radius


def overlaps(a, b):
    return a.xmin < b.xmax and b.xmin < a.xmax and a.ymin < b.ymax and b.ymin < a.ymax


def horizontal_faces(faces, z):
    return [(f.BoundingBox(), f) for f in faces if f.geomType() == 'PLANE'
            and near(f.BoundingBox().zmin, z) and near(f.BoundingBox().zmax, z)]


def clip_interface(ref, body, roof_outline, plate_holes, seats):
    body_faces = body.Faces()
    [(flange_box, flange)] = horizontal_faces(body_faces, design.STOCK_TOP)
    require(near(flange_box.xlen, 15.) and near(flange_box.ylen, 15.), f'{ref} flange')
    supported = flange.intersect(roof_outline)
    for b, opening in plate_holes:
        if overlaps(b, flange_box):
            supported = supported.cut(opening)
    require(supported.Area() > 0, f'{ref} has no shoulder bearing area on the upper plate')
    lugs = horizontal_faces(body_faces, design.STOCK_TOP - 1.35)
    require(len(lugs) == 4, f'{ref} must have four plate lugs')
    engagement, play = [], []
    for b, lug in lugs:
        candidates = [(s, seat) for s, seat in seats if overlaps(s, b)]
        [(s, seat)] = candidates
        dz = s.zmin - b.zmax
        require(near(dz, .15), f'{ref} lug-to-ledge height {dz}')
        area = lug.translate((0, 0, dz)).intersect(seat).Area()
        width = max(b.xlen, b.ylen)
        require(near(width, 2.) and near(area / width, .15), f'{ref} insufficient plate-lug overlap')
        engagement.append(round(area / width, 6))
        play.append(round(dz, 6))
    return {'shoulder_bearing_area_mm2': round(supported.Area(), 6),
            'each_lug_under_ledge_mm': engagement, 'each_lug_axial_gap_mm': play}


def blade_measurement(blade, number, center, bore_r, tangent, board, floor):
    # Inspect the actual rectangular end and all four 3-D corners. The tangent
    # is independent of CAD rotation: in the maker's bottom view the 0.80 mm
    # width is perpendicular to the radial line from the centre post to pin 2.
    b = blade.BoundingBox()
    bottom, = [face for _, face in horizontal_faces(blade.Faces(), b.zmin)]
    corners = bottom.Vertices()
    edges = bottom.Edges()
    require(len(corners) == len(edges) == 4 and all(e.geomType() == 'LINE' for e in edges),
            f'Pin {number} is not rectangular at {center}')
    lengths = sorted(e.Length() for e in edges)
    thick = .40 if number == '1' else .20
    require(all(near(a, expected) for a, expected in zip(lengths, [thick, thick, .80, .80]))
            and near(b.zlen, 3.) and near(blade.Volume(), thick * .8 * b.zlen), f'Pin {number} dimensions')
    longest = max(edges, key=lambda e: e.Length())
    direction = (longest.endPoint() - longest.startPoint()).normalized()
    alignment = abs(direction.x * tangent[0] + direction.y * tangent[1])
    require(abs(1 - alignment) < 1e-8, f'Pin {number} 0.80 mm blade turned relative to native pad pair at {center}')
    cx, cy = center
    axis_error = math.hypot(b.center.x-cx, b.center.y-cy)
    farthest = max(math.hypot(v.X - cx, v.Y - cy) for v in corners)
    require(near(axis_error, 0) and farthest < bore_r and near(b.zmin, board.zmin) and board.zmin < board.zmax < b.zmax,
            f'Pin {number} does not span its bore at {center}')
    gap = floor.distance(blade, b)
    require(gap > 0, f'Pin {number} reaches the base at {center}')
    return {'pin': number, 'bore_center_xy_mm': list(center), 'bore_diameter_mm': round(2*bore_r, 6),
            'angle_of_long_edge_deg_mod_180': round(math.degrees(math.atan2(direction.y, direction.x)) % 180, 5) % 180,
            'blade_width_mm': round(lengths[-1], 6), 'blade_thickness_mm': round(lengths[0], 6),
            'center_error_mm': round(axis_error, 7), 'minimum_hole_wall_clearance_mm': round(bore_r - farthest, 6),
            'exposed_below_board_mm': round(board.zmin - b.zmin, 6), 'distance_to_base_mm': round(gap, 6)}


def inspect(assembly, footprints, switches, base_skin):
    pcb = assembly['PCB']
    board = pcb.BoundingBox()
    holes = barrel_index(pcb)
    upper_faces = assembly['Upper'].Faces()
    _, roof = max(horizontal_faces(upper_faces, design.STOCK_TOP), key=lambda pair: pair[1].Area())
    roof_outline = cq.Face.makeFromWires(roof.outerWire())
    plate_holes = [(w.BoundingBox(), cq.Face.makeFromWires(w)) for w in roof.innerWires()]
    seats = horizontal_faces(upper_faces, design.CLIP_SEAT_Z)
    results = []
    angles = Counter()
    for ref in sorted(switches, key=lambda s: int(s[2:])):
        fp = footprints[ref]
        pads = {p.GetNumber(): p for p in fp.Pads()}
        require(set(pads) == {'', '1', '2'} and pads[''].GetAttribute() == pcbnew.PAD_ATTRIB_NPTH,
                f'{ref} center locating hole')
        x, y = key(*xy(fp.GetPosition()))
        require(key(*xy(pads[''].GetPosition())) == (x, y), f'{ref} locating post datum')
        angle = fp.GetOrientationDegrees()
        angles[angle] += 1
        sin, cos = math.sin(math.radians(angle)), math.cos(math.radians(angle))
        pieces = assembly[ref].Solids()
        blades = [s for s in pieces if near(s.BoundingBox().zlen, 3.0) and max(s.BoundingBox().xlen, s.BoundingBox().ylen) < 1]
        require(len(blades) == 2, f'{ref} should have two electrical blades')
        post, = [s for s in pieces if near(s.BoundingBox().xlen, 4.80) and near(s.BoundingBox().ylen, 4.80)]
        body, = [s for s in pieces if near(s.BoundingBox().xlen, 15.) and near(s.BoundingBox().ylen, 15.)]
        cylinder, = [c for face in post.Faces() if (c := vertical_cylinder(face)) is not None]
        post_box = post.BoundingBox()
        post_r = cylinder.Radius()
        post_hole_r = hole(holes, (x, y), 5., board)
        require(near(post_r, 2.40) and near(post_box.zlen, 3.30)
                and key(cylinder.Location().X(), cylinder.Location().Y()) == (x, y)
                and near(post_box.zmax, design.STOCK_TOP - 2.20) and post_box.zmin < board.zmin,
                f'{ref} center locating post or shoulder-to-body dimension')
        # PCB documents the maker's pattern from below. The KiCad footprint has
        # already reflected it once; these are its unrotated coordinates in the case.
        pad2 = xy(pads['2'].GetPosition())
        length = math.hypot(pad2[0]-x, pad2[1]-y)
        tangent = ((pad2[1]-y)/length, -(pad2[0]-x)/length)
        pin_rows = []
        for number, dx, dy in [('1', -3.80, 5.), ('2', -5.90, 0.)]:
            pad = pads[number]
            center = key(*xy(pad.GetPosition()))
            drill = pad.GetDrillSize()
            require(pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and not fp.IsFlipped()
                    and near(pcbnew.ToMM(drill.x), 1.20) and drill.x == drill.y
                    and center == key(x + dx*cos - dy*sin, y + dx*sin + dy*cos),
                    f'{ref}.{number} deviates from the maker pattern or rotation')
            blade, = [s for s in blades if key(s.BoundingBox().center.x, s.BoundingBox().center.y) == center]
            pin_rows.append(blade_measurement(blade, number, center, hole(holes, center, 1.20, board), tangent, board, base_skin))
        post_gap = base_skin.distance(post, post_box)
        require(post_gap > 0 and str(fp.GetFPID().GetLibItemName()).endswith('_Soldered'), f'{ref} post or mount type')
        results.append({'switch': ref, 'footprint_rotation_deg': angle, 'pins': pin_rows,
                        'body_underside_to_pcb_top_mm': round(post_box.zmax - board.zmax, 6),
                        'center_post_diameter_mm': round(2*post_r, 6), 'center_hole_diameter_mm': round(2*post_hole_r, 6),
                        'center_post_radial_clearance_mm': round(post_hole_r-post_r, 6),
                        'center_post_to_base_mm': round(post_gap, 6),
                        **clip_interface(ref, body, roof_outline, plate_holes, seats)})
    require(len(results) == design.KEY_COUNT, 'Incomplete PG1353 inspection')
    pins = [pin for row in results for pin in row['pins']]
    # Length growth sweeps each measured solid by at most the manufacturer's
    # positive length tolerance. Distance to any base feature can decrease by
    # no more than that growth, including when a nearby boss is the closest face.
    lead_gap = min(p['distance_to_base_mm'] for p in pins)
    post_gap = min(row['center_post_to_base_mm'] for row in results)
    longest_lead_gap = round(lead_gap - .20 - .10, 6)
    longest_post_gap = round(post_gap - .10 - .10, 6)
    require(min(longest_lead_gap, longest_post_gap) > 0,
            'A maximum-length bare switch pin or locating post can contact the base')
    # Each witness is below the board and sees the actual flat floor. The sum
    # is the available vertical budget for a finished pin and its solder peak.
    total_heights = [p['exposed_below_board_mm'] + p['distance_to_base_mm'] for p in pins]
    require(all(near(height, board.zmin - design.BASE_RELIEFS.floor_z) for height in total_heights),
            'A switch pin does not face its machined solder relief floor')
    # KHA-PG1353S-001 title block: 14.50 ±0.20. The moulded body is
    # explicitly 13.95 ±0.05. CASE.md specifies 14.20 ±0.02 and 1.20 ±0.03.
    largest_opening = design.SWITCH.opening + .02
    smallest_centered_overlap = (14.50 - .20 - largest_opening) / 2
    max_lateral_float = (largest_opening - (13.95 - .05)) / 2
    clip_plate = design.STOCK_TOP - design.CLIP_SEAT_Z
    tight_side_gap = (design.SWITCH.opening - .02 - (13.95 + .05)) / 2
    # A quarter-round removes (1 - 1/√2)*R from each ideal square-corner
    # coordinate at 45°. The moulded switch corner radius is unspecified.
    body_corner_needed = design.SWITCH.corner_radius + .03 - tight_side_gap / (1 - 1/math.sqrt(2))
    return {'mount': 'Through-hole direct solder, without hot-swap contacts',
            'drawing': 'Kaihua KHA-PG1353S-001, CPG1353S01D01-07 page 1 (2024-04-01)',
            'switch_count': len(results), 'electrical_blade_count': len(pins),
            'footprint_rotation_counts': dict(sorted(angles.items())), 'switches': results,
            'nominal_minima_mm': {
                'pin_to_finished_hole_wall': min(p['minimum_hole_wall_clearance_mm'] for p in pins),
                'electrical_pin_to_base': lead_gap,
                'center_post_to_base': post_gap},
            'longest_part_clearance_to_base_mm': {
                'housing_shoulder_to_underside_tolerance_plus': .10, 'electrical_lead_length_tolerance_plus': .20, 'electrical_lead_lower_bound': longest_lead_gap,
                'center_post_length_tolerance_plus': .10, 'center_post_lower_bound': longest_post_gap,
                'finished_pin_and_solder_total_height_budget_below_nominal_pcb': round(min(total_heights), 6),
                'scope': 'Measured pocket floors, PCB and installed switch positions. Deduct required electrical separation, assembly variation, load deflection and measurement uncertainty from the finished pin-and-solder budget.'},
            'clip_tolerance_limits': {
                'smallest_centered_lug_overlap_per_side_mm': round(smallest_centered_overlap, 4),
                'maximum_lateral_body_float_per_side_mm': round(max_lateral_float, 4),
                'worst_one_side_signed_overlap_mm': round(smallest_centered_overlap - max_lateral_float, 4),
                'axial_lug_play_mm': [round(1.25 - (clip_plate + .03), 4), round(1.35 - (clip_plate - .03), 4)],
                'body_corner_r_needed_at_tight_fit_mm': round(body_corner_needed, 6),
                'corner_basis': 'Centred, aligned, tangent quarter-rounds; opening 14.18, R1.03 and switch body 14.00. The actual moulded corner is not dimensioned on the drawing.',
                'scope': 'Independent drawing limits before soldering. They do not guarantee simultaneous engagement at all four lugs on a fully displaced switch.'},
            'limits': 'Nominal external envelopes. Local PCB bore clearance assumes a centred switch. The post uses the maximum diameter through its tip. Lead tapers, solder fillets, moulded corners, contact forces and assembled tolerance extremes require inspection of parts.'}
