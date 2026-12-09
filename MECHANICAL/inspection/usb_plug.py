"""Inspect the USB 2.0 plug insertion envelope against the installed STEP solids."""
import cadquery as cq

import hardware_design as design
from .geometry import require, volume
from .installation import obround
from ..model.components import box


def rigid_gauge(entry, stop):
    """USB Type-C R2.5 Fig. 3-12, sections A/B/C and detail G, centred on J1."""
    x, z = design.USB.x, design.USB.center_z
    shell = obround(8.28, 2.43, 1.00, stop, entry + 8)
    # Minimum internal opening, shortest deep section, minimum 45-degree chamfer.
    # Compliant contact beams and latches are outside this rigid-material gauge.
    half_width = 6.805 / 2
    nose = box(x-half_width, x+half_width, stop-.01, stop+1.545, z-1.275/2, z+1.275/2)
    throat = box(x-half_width, x+half_width, stop+1.545, entry+8.01, z-.775/2, z+.775/2)
    chamfer = cq.Solid.makeLoft([cq.Workplane('XZ', origin=(x, stop+d, z)).rect(6.805, h).val()
                                 for d, h in ((1.545, .935), (1.625, .775))], ruled=True)
    return shell, shell.cut(nose, throat, chamfer)


def contact_band(material, tip, low, high, expected, label):
    """Check that each source contact spans the full plug-spring axial window."""
    x, z = design.USB.x, design.USB.center_z
    section = material.intersect(box(x-5, x+5, tip-high, tip-low, z-1, z+1))
    pieces = section.Solids()
    require(len(pieces) == expected and all(
        abs(s.BoundingBox().ymin - (tip-high)) < 2e-5
        and abs(s.BoundingBox().ymax - (tip-low)) < 2e-5 for s in pieces),
        f'{label}: missing continuous metal across the spring-position range')
    return {'axial_range_from_tongue_tip_mm': [round(low, 5), round(high, 5)], 'continuous_metal_strips': len(pieces)}


def check_plug(parts, wall, base, entry, stop):
    """Resolve first rigid contact independently of the supplier's rear stop."""
    u = design.USB
    x, z = u.x, u.center_z
    depth = entry - stop
    minimum = 6.00
    require(depth >= minimum, 'Insufficient entry-to-stop length for the project')
    shell, rigid = rigid_gauge(entry, stop)
    tongue = cq.Compound.makeCompound([parts[n] for n in ('J1_housing','J1_midplate','J1_contacts','J1_emi')])
    overmold = box(x-6.425, x+6.425, stop+6.51, entry+14, z-3.5, z+3.5)
    seating, at_minimum = {}, {}
    for angle in (0, 180):
        exterior = shell.rotate((x,0,z), (x,1,z), angle)
        gauge = rigid.rotate((x,0,z), (x,1,z), angle)
        def at(d):
            return gauge.translate((0, depth-d, 0))
        projected_overlap = volume(gauge.intersect(tongue))
        low, high = minimum, depth
        minimum_gap = at(low).distance(tongue)
        require(minimum_gap > 1e-6, f'{angle} degree plug cannot reach {minimum} mm without solid contact')
        # Within the mating zone the rigid socket only narrows towards the
        # overmold. Contact with the tongue is monotone on this straight stroke.
        if gauge.distance(tongue) > 1e-6:
            low = high
        else:
            while high-low > .001:
                middle = (low+high) / 2
                if at(middle).distance(tongue) > 1e-6:
                    low = middle
                else:
                    high = middle
        at_minimum[str(angle)] = {
            'plug_to_upper_mm3': round(volume(exterior.intersect(wall)), 8),
            'plug_to_base_mm3': round(volume(exterior.intersect(base)), 8),
            'plug_to_shield_mm3': round(volume(exterior.intersect(parts['J1_shell'])), 8),
            'tongue_to_rigid_bore_at_minimum_depth_mm3': round(volume(at(minimum).intersect(tongue)), 8),
        }
        seating[str(angle)] = {
            'minimum_depth_clearance_mm': round(minimum_gap, 6),
            'first_contact_depth_bracket_mm': [round(low, 6), round(high, 6)],
            'rigid_overlap_if_forced_to_steel_stop_mm3': round(projected_overlap, 8),
        }
    tip = parts['J1_housing'].BoundingBox().ymax
    lead_in = entry - tip
    bands = {
        'signal': contact_band(parts['J1_contacts'], tip, minimum-lead_in-2.74, depth-lead_in-2.54, 16, 'signal'),
        'emi': contact_band(parts['J1_emi'], tip, minimum-lead_in-.96, depth-lead_in-.71, 2, 'ground spring'),
    }
    return {'entry_to_supplier_hard_stop_mm': round(depth, 5), 'minimum_qualified_straight_travel_mm': minimum,
            'nominal_overmold_standoff_at_steel_stop_mm': round(overmold.distance(wall), 5),
            'minimum_exposed_plug_shell_mm': 6.51, 'plug_maximum_width_height_mm': [8.28,2.43],
            'project_corner_radius_mm': 1., 'minimum_plug_socket_width_mm': 6.805,
            'nose_and_tongue_slot_heights_mm': [1.275,.775], 'wide_nose_depth_mm': 1.545,
            'minimum_internal_lead_chamfer_mm': .08, 'seating_by_orientation': seating,
            'spring_position_axial_coverage': bands, 'intersections_by_orientation': at_minimum,
            'scope': 'Nominal receptacle reconstruction and a centred rigid limiting plug. Actual '
                     'contact force, side-latch engagement and loaded continuity require first articles.'}
