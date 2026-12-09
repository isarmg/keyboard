"""Enclosure wall, fastener and USB interfaces measured on the exported parts."""
import math

import cadquery as cq

from hardware_design import BASE_RECESS_Z, BASE_TOP, BOARD_THICKNESS, CONTROLLER, PCB_POCKET_Z, PCB_SEAT_Z, STOCK_TOP, USB, pcb_to_case, screw_sites
from MECHANICAL.model import base as base_spec
from MECHANICAL.model import upper as upper_spec
from .geometry import circular_edges, contains, face_adjacency, near, require, rounded_rectangle, vertical_cylinder, volume


def outside_corner_walls(faces, adjacency, installed_board):
    cylinders = {}
    for face in faces:
        c = vertical_cylinder(face)
        if c is not None and near(c.Radius(), 1):
            cylinders.setdefault((round(c.Location().X(), 4), round(c.Location().Y(), 4)), []).append(face)
    result = []
    for side, cx in (('left', 5.90), ('right', 265.10)):
        for end, cy in (('front', 5.90), ('rear', 94.10)):
            arc, = cylinders[cx, cy]
            bounds = arc.BoundingBox()
            height = bounds.zlen
            require(near(bounds.zmin, BASE_RECESS_Z) and near(bounds.zmax, STOCK_TOP)
                    and near(arc.Area(), math.pi * height / 2), f'{end} {side} wall round must span the full height')
            walls = {}
            intervals = {'x': [], 'y': []}
            for edge in (e for e in arc.Edges() if e.geomType() == 'LINE'):
                span = edge.BoundingBox()
                require(near(span.zlen, edge.Length()), f'{end} {side} round boundary is not vertical')
                neighbour, = [f for f in adjacency[edge] if not f.isSame(arc)]
                point = edge.Center()
                normal = neighbour.normalAt(point)
                require(near(arc.normalAt(point).dot(normal),1),
                        f'{end} {side} wall-to-rear-shelf tangency')
                if near(abs(normal.x),1) and near(abs(point.x-cx),1):
                    axis, offset = 'x', point.x
                elif near(abs(normal.y),1) and near(abs(point.y-cy),1):
                    axis, offset = 'y', point.y
                else:
                    raise ValueError(f'{end} {side} unexpected corner tangent at {point}')
                require(near(walls.setdefault(axis, round(offset, 5)), offset), f'{end} {side} wall changes plane')
                intervals[axis].append((span.zmin, span.zmax))
            for axis, segments in intervals.items():
                # A STEP exporter may split a straight boundary at the PCB pocket ceiling.
                cursor = BASE_RECESS_Z
                for z0, z1 in sorted(segments):
                    require(near(z0, cursor), f'{end} {side} {axis} wall has a discontinuity at Z={cursor}')
                    cursor = z1
                require(near(cursor, STOCK_TOP), f'{end} {side} {axis} tangent wall does not span the rim')
            gap = arc.distance(installed_board)
            require(gap > 0, f'{end} {side} round touches PCB')
            result.append({'corner': end + '_' + side, 'center_xy_mm': [cx, cy], 'radius_mm': 1.0,
                           'arc_degrees': 90, 'continuous_wall_z_mm': [round(bounds.zmin, 5), round(bounds.zmax, 5)],
                           'full_height_tangent_plane_coordinates_mm': walls,
                           'rounded_wall_to_installed_pcb_mm': round(gap, 5)})
    return result


def straight_sidewalls(upper, installed_board):
    sites = [('SW66', 266.10, 9.), ('SW43', 4.90, 28.), ('SW29', 4.90, 47.),
             ('SW15', 4.90, 66.), ('SW1', 4.90, 85.)]
    result = []
    height = PCB_POCKET_Z - BASE_RECESS_Z
    for ref, x, y in sites:
        normal = 1 if ref == 'SW66' else -1
        for direction in (1, -1):
            start = min(x, x + direction * normal * .30)
            gauge = cq.Solid.makeBox(.30, 5.60, height, (start, y, BASE_RECESS_Z))
            target_volume = gauge.Volume() if direction > 0 else 0
            require(near(volume(upper.intersect(gauge)), target_volume), f'Irregular wall beside {ref}')
        wall = cq.Workplane('YZ', origin=(x, y + 2.80, BASE_RECESS_Z + height / 2)).rect(5.60, height).val()
        clearance = cq.Face.makeFromWires(wall).distance(installed_board)
        require(clearance > 0, f'Sidewall beside {ref} touches the installed PCB')
        result.append({'switch': ref, 'wall_x_mm': x, 'y_interval_mm': [y, y + 5.60],
                       'z_interval_mm': [BASE_RECESS_Z, PCB_POCKET_Z], 'wall_to_installed_pcb_mm': round(clearance, 5)})
    return result


def vertical_wall_junctions(adjacency):
    junctions = []
    for edge, faces in adjacency.items():
        b = edge.BoundingBox()
        if len(faces) != 2 or edge.geomType() != 'LINE' or not near(b.xlen, 0) or not near(b.ylen, 0) or near(b.zlen, 0):
            continue
        point = edge.Center()
        a, c = (f.normalAt(point) for f in faces)
        if not near(a.z, 0) or not near(c.z, 0):
            continue
        angle = math.degrees(math.acos(max(-1., min(1., a.dot(c)))))
        if angle >= .10:
            junctions.append({'xy_mm': [round(point.x, 5), round(point.y, 5)],
                              'z_mm': [round(b.zmin, 5), round(b.zmax, 5)], 'wall_normal_angle_deg': round(angle, 4)})
    return sorted(junctions, key=lambda j: (j['xy_mm'], j['z_mm']))


def walls(upper, base, installed_board, upper_faces):
    adjacent = face_adjacency(upper_faces)
    upper_junctions = vertical_wall_junctions(adjacent)
    base_junctions = vertical_wall_junctions(face_adjacency(base.Faces()))
    require(not base_junctions, f'Unsupported sharp base corners: {base_junctions}')
    # Orthogonal intersections are intentional only at the USB passage rims;
    # the housing corners and all switch lugs must keep their tangent rounds.
    for j in upper_junctions:
        x, y = j['xy_mm']
        require(abs(x-USB.x) <= USB.receiver_width/2+.01
                and USB.inner_y-1.01 <= y <= USB.outer_y+.01,
                f'Unexpected vertical corner outside the USB passage: {j}')
    for side in (-1,1):
        require(any(near(j['xy_mm'][1],USB.outer_y)
                    and near(j['xy_mm'][0],USB.x+side*USB.opening_width/2)
                    for j in upper_junctions), 'Missing outer plug-guide rim')
    return {
        'outside_corner_inner_walls': outside_corner_walls(upper_faces, adjacent, installed_board),
        'straight_sidewalls_at_former_led_slots': straight_sidewalls(upper, installed_board),
        'vertical_wall_audit': {'minimum_reported_angle_deg': .10, 'base': base_junctions,
                                'upper_transverse_usb_opening_rims': upper_junctions},
    }


def base_closure_gap(upper, base):
    """Bound perimeter closure for a thin board and machining limits at both seats."""
    # The thickest bottom plate and shallowest rebate consume another 0.06 mm
    # beyond the 0.11 mm maximum upward float from the board and both bosses.
    max_float = .05 + .03 + .03
    max_rise = max_float + .03 + .03
    exterior = max((face for face in base.Faces() if near(face.BoundingBox().zmin, 0.)
                    and near(face.BoundingBox().zmax, 0.)), key=lambda face: face.Area())
    # Fill the holes in this axial sweep. Bosses lie entirely inside this
    # projected rim outline; their two functional faces are inspected separately.
    swept = cq.Solid.extrudeLinear(exterior.outerWire(), [], (0,0,BASE_TOP + max_rise))
    gap = swept.distance(upper)
    require(volume(swept.intersect(upper)) < 1e-6 and gap >= .03-2e-5,
            f'Base perimeter prematurely stops the clamp stroke, gap {gap} mm')
    return {'nominal_vertical_float_mm':round(BASE_RECESS_Z-BASE_TOP,6),
            'minimum_rim_gap_with_full_float_and_height_tolerances_mm':round(gap,6),
            'nominal_radial_gap_at_rear_mm':round(USB.inner_y-USB.base_edge_y,6),
            'allowable_float_due_to_board_and_seats_mm':[-round(max_float,6),round(max_float,6)],
            'swept_plate_rise_including_both_surface_tolerances_mm':round(max_rise,6),
            'finished_flush_acceptance_mm':[-.03,.03]}


def screw_axes(upper, base, board_rings):
    top, bottom = circular_edges(upper), circular_edges(base)
    board_y_origin = pcb_to_case(0, 0)[1]
    result = []
    for x, y in screw_sites():
        pilot = upper_spec.PILOT_DIAMETER / 2
        bore = base_spec.BORE_DIAMETER / 2
        expected_top = {(x, y, PCB_POCKET_Z, pilot), (x, y, upper_spec.PILOT_FLOOR_Z, pilot)}
        expected_bottom = {(x, y, 0., base_spec.COUNTERSINK_DIAMETER / 2),
                           (x, y, round(base_spec.COUNTERSINK_DEPTH, 4), bore),
                           (x, y, PCB_SEAT_Z, bore), (x, y, PCB_SEAT_Z, base_spec.BOSS_DIAMETER / 2)}
        require(expected_top <= top and expected_bottom <= bottom, f'Pilot, countersink or boss at {(x, y)}')
        require((x, round(y - board_y_origin, 4), 0., 1.) in board_rings, f'PCB mounting bore at {(x, y)}')
        result.append([x, y])
    return result


def pcb_slot(board):
    board_y_origin = pcb_to_case(0, 0)[1]
    root_y = USB.slot_root_y - board_y_origin
    mid_y = (USB.slot_root_y + USB.board_edge_y) / 2 - board_y_origin
    sides, roots = [], []
    for face in board.Faces():
        b = face.BoundingBox()
        if face.geomType() != 'PLANE' or not b.zmin < BOARD_THICKNESS / 2 < b.zmax:
            continue
        if near(b.xlen, 0) and b.ymin < mid_y < b.ymax and abs(b.xmin - USB.x) < USB.slot_width / 2 + 2:
            sides.append(b.xmin)
        if near(b.ylen, 0) and b.xmin < USB.x < b.xmax and abs(b.ymin - root_y) < 1.5:
            roots.append(b.ymin)
    left, right = sorted(sides)
    root, = roots
    gaps = [USB.x - USB.mouth_width / 2 - left, right - USB.x - USB.mouth_width / 2]
    root_gap = root_y + USB.root_clearance - root
    require(near(right - left, USB.slot_width) and all(near(d, USB.side_clearance) for d in gaps)
            and near(root_gap, USB.root_clearance), 'USB PCB slot geometry')
    return {'slot_wall_x_mm': [round(left, 4), round(right, 4)], 'slot_width_mm': round(right - left, 4),
            'nominal_metal_shell_width_mm': USB.mouth_width, 'left_and_right_gaps_mm': [round(d, 4) for d in gaps],
            'root_gap_mm': round(root_gap, 4)}


def rear_profile(upper, base, upper_faces):
    wall, deck = contains(upper), contains(base)
    back = base.BoundingBox().ymax
    require(near(back, USB.base_edge_y), 'Base rear edge position')
    for dx in (-15., -USB.opening_width / 2, 0., USB.opening_width / 2, 15.):
        x = USB.x + dx
        floor = USB.bottom_pocket_floor_z if abs(dx) < 5 else BASE_TOP
        require(deck(x, back - .01, floor / 2) and not deck(x, back + .01, floor / 2)
                and deck(x, back - 3., floor - .01) and not deck(x, back - 3., floor + .01),
                'Base floor and rear edge at the port')
    lips = []
    for face in upper_faces:
        b = face.BoundingBox()
        if near(b.ymin, USB.outer_y) and near(b.ylen, 0):
            lips.extend(w for w in face.innerWires() if w.BoundingBox().xmin < USB.x < w.BoundingBox().xmax)
    lip, = lips
    dims, arcs = rounded_rectangle(lip, USB.opening_width, USB.opening_height, USB.opening_radius, 'USB rim', ('x', 'z'))
    b = lip.BoundingBox()
    require(near((b.xmin + b.xmax) / 2, USB.x) and near((b.zmin + b.zmax) / 2, USB.center_z), 'USB centre')
    # Sample inside and outside the mating radius through the straight section of the wall.
    rx = USB.opening_width / 2 - USB.opening_radius
    rz = USB.opening_height / 2 - USB.opening_radius
    for y in (USB.outer_y - 1.95, USB.outer_y - 1., USB.outer_y - .01):
        for sx, sz in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            for angle in (10, 45, 80):
                theta = math.radians(angle)
                for offset in (-.01, .01):
                    radius = USB.opening_radius + offset
                    x = USB.x + sx * (rx + radius * math.cos(theta))
                    z = USB.center_z + sz * (rz + radius * math.sin(theta))
                    require(wall(x, y, z) == (offset > 0), f'USB wall profile at {(x, y, z)}')
    # The thicker lower rear wall remains below the board. The central cap
    # bears on the top of the asymmetric shutter while the adjacent switch
    # apertures retain their own complete cutouts.
    port_floor = USB.receiver_center_z - USB.receiver_height/2
    port_roof = max(CONTROLLER.ceiling_z, USB.receiver_center_z + USB.receiver_height/2)
    for y in (USB.inner_y+.02, USB.shroud_y-.02, USB.guide_end_y-.02):
        for dx in (-1.,0.,1.):
            require(wall(USB.x+dx,y,port_floor-.01) and not wall(USB.x+dx,y,port_floor+.01)
                    and wall(USB.x+dx,y,port_roof+.01) and not wall(USB.x+dx,y,port_roof-.01),
                    f'Missing upper/lower socket bearing at Y={y}')
    return {'width_mm': dims[0], 'height_mm': dims[1], 'corner_r_mm': arcs,
            'mouth_center_xyz_mm': [USB.x, USB.outer_y, USB.center_z],
            'plug_guide_depth_mm': USB.guide_depth,
            'receiver_width_height_radius_mm':[USB.receiver_width,USB.receiver_height,USB.receiver_radius],
            'receiver_center_z_mm':USB.receiver_center_z,
            'receiver_inboard_y_mm':USB.inner_y,
            'nominal_metal_capture_depth_mm':round(USB.shroud_y-USB.inner_y,5),
            'base_rear_edge_y_mm': round(back, 4), 'base_setback_from_outer_face_mm': round(USB.outer_y - back, 4),
            'flat_deck_top_z_mm': BASE_TOP, 'board_edge_clearance_wall_y_mm': USB.board_wall_y}
