"""Verify the geometry printed by the released single-aperture-per-land top stencil."""
from collections import Counter
import re

from gerbonara import GerberFile
from gerbonara.graphic_objects import Flash
from gerbonara.utils import MM
import pcbnew as pcb
from shapely import STRtree, prepare
from shapely.affinity import translate

if __package__:
    from .cam_connectivity import CHORD_ERROR, image, paint, polygon
    from .inspect_cam import equal_rows, need, xy
else:
    from cam_connectivity import CHORD_ERROR, image, paint, polygon
    from inspect_cam import equal_rows, need, xy


def inspect_stencil(board, top_paste, top_copper, top_mask, placement_refs, assembly_notes):
    foil = re.search(r"^Top stencil foil: ([\d.]+) \+/-([\d.]+) mm\.$", assembly_notes, re.MULTILINE)
    need(foil, "Missing top stencil nominal thickness and tolerance in work order")
    nominal, tolerance = map(float, foil.groups())
    need(0 < nominal and 0 <= tolerance < nominal, "Invalid top stencil foil thickness")
    thickest = nominal + tolerance
    # The work order fits these references by reflow. Build its pin inventory from
    # copper lands so that removing F.Paste from the native pad is also detected.
    expected, names = Counter(), {}
    for footprint in board.GetFootprints():
        ref = footprint.GetReference()
        for pad in footprint.Pads():
            need(not pad.IsOnLayer(pcb.B_Paste), "A second stencil is required for bottom paste")
            if (ref in placement_refs and pad.GetAttribute() == pcb.PAD_ATTRIB_SMD
                    and pad.IsOnLayer(pcb.F_Cu) and pad.GetNumber()):
                x, y = xy(pad.GetPosition())
                expected[ref, x, y] += 1
                names[ref, x, y] = f"{ref}.{pad.GetNumber()}"

    exposed_copper = image(top_copper).intersection(image(top_mask))
    # Circles in the two source images and the stencil are independently chorded.
    covered = exposed_copper.buffer(2 * CHORD_ERROR)
    prepare(covered)
    plot = GerberFile.from_string(top_paste.decode())
    actual, apertures, shapes, lands = Counter(), {}, [], []
    smallest = (float("inf"), "")
    for obj in plot.objects:
        need(isinstance(obj, Flash) and obj.polarity_dark and len(obj.attrs.get(".C", ())) == 1,
             "Expected a positive component-labelled stencil flash")
        x, y = obj.unit.convert_to(MM, obj.x), obj.unit.convert_to(MM, obj.y)
        ref = obj.attrs[".C"][0]
        key = (ref, round(x * 1e6), round(y * 1e6))
        actual[key] += 1
        land = names.get(key, str(key))
        if obj.aperture not in apertures:
            apertures[obj.aperture] = paint((p.polarity_dark, polygon(p))
                                            for p in obj.aperture.flash(0, 0, MM, True))
        shape = translate(apertures[obj.aperture], x, y)
        need(shape.geom_type == "Polygon" and not shape.interiors and shape.area > 0,
             f"Invalid stencil opening at {land}")
        ratio = shape.area / (shape.length * thickest)
        need(ratio >= .66, f"Stencil area ratio {ratio:.3f} < 0.66 at {land}, maximum foil {thickest:.3f} mm")
        need(covered.covers(shape), f"Stencil opening extends beyond exposed solderable copper at {land}")
        smallest = min(smallest, (ratio, land))
        shapes.append(shape)
        lands.append(land)
    equal_rows(actual, expected, "Stencil versus fitted copper land (reference and XY)")
    need({k[0] for k in actual} == set(placement_refs), "Fitted component with no printed lands")

    # Any measured pair gives an upper bound for the nearest pair. Ask the spatial
    # index for all closer neighbours, including touching and overlapping shapes.
    radius = min(a.distance(b) for a, b in zip(shapes, shapes[1:])) + 1e-8
    pairs = STRtree(shapes).query(shapes, predicate="dwithin", distance=radius).T
    gap, a, b = min((shapes[i].distance(shapes[j]), lands[i], lands[j]) for i, j in pairs if i < j)
    need(gap - 2 * CHORD_ERROR >= .100, f"Stencil web {gap:.4f} mm between {a} and {b} is too narrow")
    return {"front_apertures": len(shapes), "front_components": len(placement_refs), "bottom_apertures": 0,
            "foil_nominal_mm": nominal, "foil_tolerance_mm": tolerance,
            "minimum_aperture_area_ratio_at_maximum_foil": round(smallest[0], 5), "limiting_area_ratio_land": smallest[1],
            "minimum_web_mm": round(gap, 5), "limiting_web_lands": [a, b],
            "apertures_within_exposed_top_copper": len(shapes), "curve_chord_error_mm": CHORD_ERROR}
