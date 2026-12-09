"""Inspect the mounted YWF PTCFW-H22A-132 against the released native board."""
import argparse
from hashlib import sha256
from itertools import product
import json
from math import hypot
from pathlib import Path

import cadquery as cq
import pcbnew
from shapely.geometry import Polygon, box

import hardware_design as design
from MECHANICAL.model.step import exact_bounds, model_leaves
from .geometry import near, require, section_at
from .usb_tails import solder_lands

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def register_footprint(board, model):
    fp = board.FindFootprintByReference("J1")
    require(fp and fp.GetValue() == "PTCFW-H22A-132" and not fp.IsFlipped()
            and near(fp.GetOrientationDegrees(), 0), "Incorrect front-side YWF footprint")
    models = list(fp.Models())
    require(len(models) == 1 and Path(models[0].m_Filename).name == model.name,
            "Native footprint does not reference the selected STEP")
    transform = models[0]
    for vector, value in ((transform.m_Offset, 0), (transform.m_Rotation, 0), (transform.m_Scale, 1)):
        require(all(near(a, value) for a in (vector.x, vector.y, vector.z)), "Unexpected model transform")
    placement = design.pcb_to_case(*(pcbnew.ToMM(a) for a in fp.GetPosition()))
    require(near(placement[0], design.USB.x) and near(placement[1], design.USB.footprint_case_y),
            "Footprint and mounting entrance do not register")
    return fp, (*placement, design.BOARD_TOP_Z)


def native_profile(pad, origin, drill):
    outline = pcbnew.SHAPE_POLY_SET()
    if drill:
        pad.GetEffectiveHoleShape().TransformToPolygon(outline, 100, pcbnew.ERROR_INSIDE)
    else:
        pad.TransformShapeToPolygon(outline, pcbnew.F_Cu, 0, 100, pcbnew.ERROR_INSIDE)
    require(outline.OutlineCount() == 1, "Expected one drilled/land profile")
    chain = outline.COutline(0)
    return Polygon(native_ring(chain, origin))


def native_ring(chain, origin):
    return [(pcbnew.ToMM(p.x-origin.x), -pcbnew.ToMM(p.y-origin.y))
            for p in (chain.CPoint(i) for i in range(chain.PointCount()))]


def board_fit(board, fp, parts):
    """Check the full thickness around the port, including the curved tab shoulders."""
    outline = pcbnew.SHAPE_POLY_SET()
    require(board.GetBoardPolygonOutlines(outline, False) and outline.OutlineCount() == 1,
            "Expected one routed PCB")
    origin = fp.GetPosition()
    profile = Polygon(native_ring(outline.COutline(0), origin),
                      [native_ring(outline.CHole(0,i), origin) for i in range(outline.HoleCount(0))])
    # Restrict the substrate model to the connector neighbourhood.
    profile = profile.intersection(box(-6.5, -10, 6.5, 0))
    for pad in fp.Pads():
        if pad.GetDrillSize().x:
            profile = profile.difference(native_profile(pad, origin, True))
    z = -design.BOARD_THICKNESS
    def wire(ring):
        return cq.Wire.makePolygon([cq.Vector(x,y,z) for x,y in list(ring.coords)[:-1]], close=True)
    substrate = cq.Solid.extrudeLinear(wire(profile.exterior), [wire(r) for r in profile.interiors],
                                       (0, 0, design.BOARD_THICKNESS))
    overlaps = {}
    for name, part in parts.items():
        region = part.intersect(substrate)
        amount = sum(s.Volume() for s in region.Solids())
        require(amount < 1e-6, f"{name} overlaps routed PCB material by {amount:.6f} cubic mm")
        overlaps[name] = round(amount, 8)
    return overlaps


def mounting_points(fp, parts):
    origin = fp.GetPosition()
    holes = [p for p in fp.Pads() if p.GetDrillSize().x > 0]
    require(len(holes) == 6, "The YWF footprint requires four shield slots and two mechanical guide holes")
    specs = {
        "front_stakes": ("J1_front_", 5.35, 6.675, (.50, 1.31), (.50, 1.55), (.30, .95)),
        "rear_stakes": ("J1_fork_", 5.65, 8.60, (.50, 1.65), (.55, 1.90), (.30, 1.30)),
        "mechanical_guides": ("J1_locator_", 4.10, 8.90, (.50, .50), (.52, .52), (.20, .28)),
    }
    result = {group: {} for group in specs}
    for group, (prefix, x, depth, factory, finished, steel_dims) in specs.items():
        is_guide = group == "mechanical_guides"
        for side, label in ((-1, "left"), (1, "right")):
            matches = [p for p in holes if
                       near(pcbnew.ToMM(p.GetPosition().x - origin.x), side*x) and
                       near(pcbnew.ToMM(p.GetPosition().y - origin.y), depth)]
            require(len(matches) == 1, f"Missing single {group} at {label}")
            pad = matches[0]
            require(pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and pad.IsOnLayer(pcbnew.B_Cu)
                    and pad.IsOnLayer(pcbnew.F_Cu), "Supplier hatch requires an open plated hole")
            if is_guide:
                require(not pad.GetNumber() and not pad.GetNetname(), "Mechanical guide copper is isolated")
            else:
                number = ("SH3" if side < 0 else "SH4") if group == "front_stakes" else ("SH1" if side < 0 else "SH2")
                require(pad.GetNumber() == number and pad.GetNetname() == "GND", f"Wrong shield connection {number}")
            width, length = (pcbnew.ToMM(a) for a in pad.GetDrillSize())
            require(near(width, finished[0]) and near(length, finished[1]), "Wrong finished hole size")
            hole = native_profile(pad, origin, True)
            copper = native_profile(pad, origin, False)
            leaf = parts[prefix + label]
            faces = section_at(leaf, -.30).Faces()
            require(len(faces) == 1 and not faces[0].innerWires(), "Expected one solid metal shank in a hole")
            points = faces[0].outerWire().sample(.0001)[0]
            steel = Polygon([(p.x, p.y) for p in points])
            xmin, ymin, xmax, ymax = steel.bounds
            require(near(xmax-xmin, steel_dims[0]) and near(ymax-ymin, steel_dims[1])
                    and hole.covers(steel) and copper.covers(hole), "Invalid in-hole steel or copper ring")
            curve_clearance = steel.distance(hole.boundary)
            bottom = exact_bounds(leaf).zmin
            require(near(bottom, -.60), "Unexpected nominal shank projection")
            screen = {"front_stakes": (.33, 1.00, .05, .04),
                      "rear_stakes": (.33, 1.35, .05, .04),
                      "mechanical_guides": (.20, .28, .02, .05)}[group]
            max_x, max_y, size_error, xy_error = screen
            narrow, long = width - size_error, length - size_error
            dx = abs(steel.centroid.x-side*x) + xy_error
            dy = abs(steel.centroid.y+depth) + xy_error
            # The most distant corner sees a finished capsule, or a circle
            # when length == width. Respect displacement along both axes.
            radial = narrow/2 - hypot(max_x/2 + dx, max(0, max_y/2 + dy - (long-narrow)/2))
            require(radial > .007, f"Captured steel exceeds minimum finished hole at {group} {label}")
            result[group][label] = {
                "native_pad": pad.GetNumber() or None, "net": pad.GetNetname() or None,
                "center_local_xy_mm": [round(side*x, 5), round(-depth, 5)],
                "supplier_recommended_finished_hole_xy_mm": list(factory),
                "project_finished_hole_xy_mm": [round(width, 5), round(length, 5)],
                "nominal_steel_section_xy_mm": [round(xmax-xmin, 5), round(ymax-ymin, 5)],
                "nominal_steel_to_hole_wall_mm": round(curve_clearance, 6),
                "screened_maximum_steel_section_xy_mm": [max_x, max_y],
                "finished_hole_size_tolerance_mm": size_error,
                "maximum_shank_to_hole_registration_per_axis_mm": xy_error,
                "worst_screened_corner_to_minimum_hole_wall_mm": round(radial, 6),
                "nominal_minimum_copper_ring_mm": round(hole.distance(copper.boundary), 6),
                "insertion_below_front_copper_mm": round(-bottom, 5),
                "depth_above_pcb_back_mm": round(design.BOARD_THICKNESS + bottom, 5),
            }
    return result


def inspect(board_path, model_path):
    parts = dict(model_leaves(cq.Assembly.importStep(str(model_path))))
    expected = {"J1_shell", "J1_outer_shell", "J1_midplate", "J1_emi", "J1_contacts", "J1_housing"}
    expected.update("J1_" + kind + "_" + side for kind, side in product(
        ("front", "fork", "locator"), ("left", "right")))
    require(set(parts) == expected and all(part.isValid() for part in parts.values()), "Invalid YWF part hierarchy")
    board = pcbnew.LoadBoard(str(board_path))
    fp, pose = register_footprint(board, model_path)
    tongue = parts["J1_housing"]
    shell, cover = (exact_bounds(parts[n]) for n in ("J1_shell", "J1_outer_shell"))
    tip = exact_bounds(tongue).ymax
    setback = design.USB.outer_y - (pose[1] + tip)
    exposure = tip - max(shell.ymax, cover.ymax)
    require(near(setback, design.USB.tongue_setback) and near(exposure, 4.45) and near(cover.zmax, 1.47),
            "Wrong stop, roof or tongue setback")
    pins = solder_lands(board_path, parts["J1_contacts"].translate(pose), tongue.translate(pose))
    require(len(parts["J1_contacts"].Solids()) == 32 and pins["contact_count"] == pins["tail_count"] == 16,
            "Expected 16 mating contact surfaces and 16 independent exposed tails")
    return {
        "status": "pass", "pass": True, "board_sha256": digest(board_path), "model_sha256": digest(model_path),
        "pinout_sha256": digest(board_path.parent / "YWF-PTCFW-H22A-132-pinout.csv"),
        "manufacturer": design.USB.manufacturer_source,
        "model": "Dimensioned YWF reconstruction; stock component installed directly",
        "tongue_tip_setback_from_case_mm": round(setback, 5),
        "exposed_tongue_in_front_of_shield_mm": round(exposure, 5),
        "front_copper_world_z_mm": pose[2], "back_copper_world_z_mm": design.PCB_SEAT_Z,
        "mounted_axis_world_z_mm": round(design.USB.center_z, 5),
        "axis_above_front_copper_mm": round(design.USB.center_z - pose[2], 5),
        "root_steel_bottom_world_z_mm": round(pose[2] + shell.zmin, 5),
        "root_steel_top_world_z_mm": round(pose[2] + cover.zmax, 5),
        "submerged_material_intersection_with_native_substrate_mm3": board_fit(board, fp, parts),
        **pins, **mounting_points(fp, parts),
        "physical_acceptance": "On a production sample, probe all 16 mating contacts in both rows to the numbered lands before soldering; check CC1/CC2, both D+/D- pairs and adjacent isolation. Verify tail coplanarity, wetting, the complete six-point fit, shield-slot fill, guide-to-shield continuity separately from its floating board lands and both plug orientations.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", type=Path, default=ROOT / "PCB/Atelier65-F446-1k.kicad_pcb")
    parser.add_argument("--model", type=Path, help="Defaults to the footprint's model in the project's 3D folder")
    parser.add_argument("--output", type=Path, default=ROOT / "MECHANICAL/review/usb-solder-check.json")
    args = parser.parse_args()
    model = args.model or args.board.resolve().parent / "3D" / design.USB.step_filename
    result = inspect(args.board, model)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(result["status"], result["contact_count"], result["tail_count"], result["land_count"])


if __name__ == "__main__":
    main()
