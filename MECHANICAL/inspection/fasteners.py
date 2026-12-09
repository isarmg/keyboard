"""Read the nine screw seats and blind-hole floor/roof pairs from the case solids."""
from math import degrees, pi

import cadquery as cq

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.gp import gp_Dir, gp_Lin, gp_Pnt

from hardware_design import screw_sites
from MECHANICAL.model.base import BORE_DIAMETER, COUNTERSINK_DEPTH, COUNTERSINK_DIAMETER
from .geometry import circular_edges, near, require, vertical_cylinder


def screw_stack_measurements(upper, base):
    axes = set(screw_sites())
    pilots, seats, clamps, guides = {}, {}, {}, {}
    for face in upper.Faces():
        cylinder = vertical_cylinder(face)
        if cylinder is None:
            continue
        center = cylinder.Location()
        xy = round(center.X(), 4), round(center.Y(), 4)
        if xy in axes and near(cylinder.Radius() * 2, 2.00):
            bounds = face.BoundingBox()
            require(xy not in guides and near(bounds.zmin, 2.90) and near(bounds.zmax, 3.80),
                    f'Upper clearance guide must run from Z2.90 to Z3.80 at {xy}')
            guides[xy] = bounds.zmax - bounds.zmin
        if xy in axes and near(cylinder.Radius() * 2, 1.25):
            require(xy not in pilots, f'Multiple coaxial upper bores at {xy}')
            box = face.BoundingBox()
            pilots[xy] = cylinder.Radius() * 2, box.zmin, box.zmax
    for face in base.Faces():
        if face.geomType() != 'CONE':
            continue
        cone = BRepAdaptor_Surface(face.wrapped).Cone()
        center = cone.Location()
        xy = round(center.X(), 4), round(center.Y(), 4)
        if xy in axes:
            rings = sorted(circular_edges(face))
            require(xy not in seats and len(rings) == 2 and near(abs(cone.Axis().Direction().Z()), 1),
                    f'Invalid countersunk seat at {xy}')
            seats[xy] = rings, degrees(2 * abs(cone.SemiAngle()))
    for face in upper.Faces():
        if face.geomType() != 'PLANE' or not near(face.Center().z, 2.90):
            continue
        center = face.Center()
        xy = round(center.x, 4), round(center.y, 4)
        if xy not in axes:
            continue
        require(xy not in clamps and circular_edges(face) == {(*xy, 2.90, 1.00), (*xy, 2.90, 1.80)}
                and near(face.Area(), pi * (1.80 ** 2 - 1.00 ** 2)),
                f'Invalid upper clearance ring at {xy}')
        clamps[xy] = round(center.z, 5)
    require(set(seats) == set(pilots) == set(clamps) == set(guides) == axes,
            'Each screw needs a pilot, a countersink and an upper clearance ring')

    axis_cut = IntCurvesFace_ShapeIntersector()
    axis_cut.Load(upper.wrapped, 1e-7)
    holes = []
    for x, y in screw_sites():
        diameter, mouth, floor = pilots[x, y]
        (outer, inner), included = seats[x, y]
        axis_cut.Perform(gp_Lin(gp_Pnt(x, y, 0), gp_Dir(0, 0, 1)), -1, 10)
        require(axis_cut.IsDone() and axis_cut.NbPnt() == 2, f'Missing blind-hole roof at {(x, y)}')
        lower, upper_point = sorted((1, 2), key=lambda i: axis_cut.Pnt(i).Z())
        floor_face = cq.Face(axis_cut.Face(lower))
        require(floor_face.geomType() == "PLANE" and near(abs(floor_face.normalAt().z), 1)
                and near(floor_face.Area(), pi * (diameter / 2) ** 2)
                and near(axis_cut.Pnt(lower).Z(), floor), f'Pilot lacks the specified flat bottom at {(x, y)}')
        roof = axis_cut.Pnt(upper_point).Z() - floor
        values = (diameter, mouth, floor, roof, included, outer[2], 2 * outer[3], inner[2], 2 * inner[3])
        expected = (1.25, 3.80, 6.65, .65, 90, 0, COUNTERSINK_DIAMETER,
                    COUNTERSINK_DEPTH, BORE_DIAMETER)
        require(all(near(a, b) for a, b in zip(values, expected)), f'Invalid screw geometry at {(x, y)}: {values}')

        # The nominal 90-degree head has radius 1.50 and 6 mm includes its head.
        recess = outer[3] - 1.50
        tip = outer[2] + recess + 6.00
        require(floor > tip, f'Nominal screw bottoms out at {x, y}')
        holes.append({'xy_mm': [x, y], 'upper_clearance_ring_z_mm': clamps[x, y],
                      'clearance_lead_in_mm': round(guides[x, y], 5),
                      'pilot_mouth_z_mm': round(mouth, 5),
                      'pilot_floor_z_mm': round(floor, 5), 'roof_mm': round(roof, 5),
                      'seat_included_deg': round(included, 5), 'nominal_head_recess_mm': round(recess, 5),
                      'nominal_entry_mm': round(tip - mouth, 5), 'nominal_tip_to_floor_mm': round(floor - tip, 5)})

    # These are finished-part acceptance limits in SCREWS.md. No physical screw or
    # helical thread is represented by the smooth pilot in the released STEP.
    projection = (5.95, 6.25)
    last_thread = (2.55, 2.58)
    mouth = holes[0]['pilot_mouth_z_mm']
    depth = holes[0]['pilot_floor_z_mm'] - mouth
    entry_min = projection[0] - (mouth + .03)
    entry_max = projection[1] - (mouth - .03)
    return {'released_step_seats_and_pilots': holes,
            'finished_part_acceptance': {'thread': 'M1.6 x 0.35-6H', 'base_to_rim_flushness_mm': [-.03, .03],
                                         'clamped_tip_from_upper_rim_datum_mm': projection,
                                         'unpaired_tip_from_base_gauge_mm': [round(projection[0] + .03, 5),
                                                                            round(projection[1] - .03, 5)],
                                         'last_full_thread_depth_mm': last_thread, 'minimum_effective_overlap_mm': 1.60},
            'worst_case_from_acceptance_limits': {
                'entry_mm': [round(entry_min, 4), round(entry_max, 4)],
                'tip_to_last_full_internal_thread_mm': round(last_thread[0] - entry_max, 4),
                'tip_to_flat_floor_mm': round(depth - .03 - entry_max, 4),
                'last_full_thread_to_flat_floor_mm': round(depth - .03 - last_thread[1], 4),
                'roof_mm': round(holes[0]['roof_mm'] - 3 * .03, 4)}}
