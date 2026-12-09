"""Gauge the assembled centre socket and the rigid-body interference from released solids."""
import cadquery as cq

from .geometry import near, require, volume


def intervals(shape, start, end, axis):
    gauge = cq.Edge.makeLine(start, end)
    values = []
    for edge in shape.intersect(gauge).Edges():
        values.append(sorted(getattr(p, axis) for p in (edge.startPoint(), edge.endPoint())))
    return sorted(values)


def span_at(shape, axis, fixed, z, opening):
    p, q = ((-3.4, fixed, z), (3.4, fixed, z)) if axis == 'x' else ((fixed, -3.4, z), (fixed, 3.4, z))
    spans = intervals(shape, p, q, axis)
    if opening:
        left = max(b for a, b in spans if b < 0)
        right = min(a for a, b in spans if a > 0)
    else:
        [(left, right)] = [(a, b) for a, b in spans if a < 0 < b]
    return right - left


def socket_fit(cap, slider, center_x=0.):
    secondary = center_x != 0.
    cap = cap.translate((-center_x, 0, 0))
    socket = cap.intersect(cq.Solid.makeBox(5.6, 5.6, 5.0, (-2.8, -2.8, 3.3)))
    axis_metal = intervals(socket, (0, 0, 3.3), (0, 0, 8.3), 'z')
    seat = axis_metal[0][0]
    nose = intervals(socket, (2.4, 0, 3.3), (2.4, 0, 8.3), 'z')[0][0]
    gauge_z = (nose + seat) / 2
    entry_z = nose + .001
    entry = [span_at(socket, a, 0., entry_z, True) for a in ('x', 'y')]
    widths = [span_at(socket, a, 0., gauge_z, True) for a in ('x', 'y')]
    # The tall finger relief slots are at x=1.71..1.98; gauge the solid arm faces.
    arm_gaps = [span_at(socket, a, 1.35, gauge_z, True) for a in ('x', 'y')]
    outside = intervals(socket, (-3.4, 0, gauge_z), (3.4, 0, gauge_z), 'x')
    outer_dia = outside[-1][1] - outside[0][0]
    cup = {'center_x_mm': round(center_x, 6), 'mouth_above_switch_shoulder_mm': round(nose, 6),
           'blind_stop_above_switch_shoulder_mm': round(seat, 6),
           'mouth_gauge_above_lip_mm': .001, 'mouth_cross_span_xy_mm': [round(v, 6) for v in entry],
           'body_gauge_z_mm': round(gauge_z, 6), 'cross_span_xy_mm': [round(v, 6) for v in widths],
           'unribbed_arm_width_xy_mm': [round(v, 6) for v in arm_gaps], 'outer_diameter_mm': round(outer_dia, 6)}
    require(all(near(v, 4.10) for v in widths) and all(near(v, 1.36) for v in arm_gaps)
            and all(4.29 < v < 4.31 for v in entry) and near(outer_dia, 5.30), 'Drive socket envelope or lead-in')
    if secondary:
        require(near(seat, 6.56) and near(span_at(socket, 'y', 1.35, 4.98, True), 1.36),
                'Satellite socket stop or unintended retention rib')
        return cup

    # Isolate the central post from the surrounding circular guard with axial gauges.
    slider_top = intervals(slider, (0, 0, 3.3), (0, 0, 8.3), 'z')[0][1]
    slider_span = [span_at(slider, a, 0., gauge_z, False) for a in ('x', 'y')]
    slider_arms = [span_at(slider, a, 1.35, gauge_z, False) for a in ('x', 'y')]
    guard = intervals(slider, (-3.4, 0, gauge_z), (3.4, 0, gauge_z), 'x')
    guard_bore = guard[-1][0] - guard[0][1]
    tip_gaps = [(w - m) / 2 for w, m in zip(widths, slider_span)]
    side_gaps = [(w - m) / 2 for w, m in zip(arm_gaps, slider_arms)]
    narrow = [span_at(socket, 'y', x, 4.98, True) for x in (-1.35, 1.35)]
    hits = socket.intersect(slider)
    contacts = []
    for part in hits.Solids():
        b = part.BoundingBox()
        require(1.0 <= min(abs(b.xmin), abs(b.xmax)) and max(abs(b.xmin), abs(b.xmax)) <= 1.70
                and .60 <= min(abs(b.ymin), abs(b.ymax)) and max(abs(b.ymin), abs(b.ymax)) <= .651
                and 4.65 - .00001 <= b.zmin <= b.zmax <= 5.30 + .00001,
                'Rigid interference outside the four compliant rib tips')
        contacts.append({'x_interval_mm': [round(b.xmin, 6), round(b.xmax, 6)],
                         'y_interval_mm': [round(b.ymin, 6), round(b.ymax, 6)],
                         'z_interval_mm': [round(b.zmin, 6), round(b.zmax, 6)],
                         'volume_mm3': round(part.Volume(), 8)})
    quadrants = {(q['x_interval_mm'][0] > 0, q['y_interval_mm'][0] > 0) for q in contacts}
    require(len(contacts) == len(quadrants) == 4 and all(near(v, 1.24) for v in narrow)
            and near(seat, slider_top) and slider_top > nose
            and all(g > 0 for g in tip_gaps + side_gaps) and guard_bore > outer_dia,
            'Centre drive engagement, stop, guard or retention rib fit')
    cup.update({'effective_engagement_mm': round(slider_top - nose, 6),
                'axial_stop_clearance_mm': round(seat - slider_top, 6),
                'slider_cross_span_xy_mm': [round(v, 6) for v in slider_span],
                'slider_arm_width_xy_mm': [round(v, 6) for v in slider_arms],
                'unribbed_end_gap_per_side_xy_mm': [round(v, 6) for v in tip_gaps],
                'unribbed_arm_gap_per_side_xy_mm': [round(v, 6) for v in side_gaps],
                'guard_bore_diameter_mm': round(guard_bore, 6),
                'guard_to_socket_radial_gap_mm': round((guard_bore - outer_dia) / 2, 6),
                'retention_rib_throats_at_x_minus_plus_1_35_mm': [round(v, 6) for v in narrow],
                'nominal_rib_deflection_per_side_mm': [round((slider_arms[1] - n) / 2, 6) for n in narrow],
                'rigid_intersections_before_rib_deflection': contacts,
                'total_undeformed_rib_overlap_mm3': round(volume(hits), 8)})
    return cup
