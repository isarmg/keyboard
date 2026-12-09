"""Compare a backlight resistor and its branch routing against fixed holes and the enclosure."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import cadquery as cq
import pcbnew as k
from shapely import union_all

from audit_copper import geometry
from measure import axis, holes, physical, poly

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from MECHANICAL.inspection.board_deflection import footprint_solids
from MECHANICAL.model.assembly import located_usb_parts
from MECHANICAL.model.step import load_shape
from MECHANICAL.verify_assembly import Skin, intersection_volume, lower_bound


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def nearest_part(shape, others):
    bounds = shape.BoundingBox()
    ranking = sorted((lower_bound(bounds, part.BoundingBox()), name) for name, part in others.items())
    best = float("inf")
    for bound, name in ranking:
        if bound > best + 1e-7:
            break
        actual = shape.distance(others[name])
        if actual < best:
            best, ref = actual, name
    return {"item": ref, "mm": round(best, 5)}


def hole_gaps(data, geometries):
    # Compare the complete branch, not just the endpoints that were edited.
    # Distances to circular tracks/vias are computed from exact radii, not polygonized barrels.
    result = {}
    for family in ("leg", "locator", "mount", "usb", "usb_guide"):
        candidates = [hole for hole in holes(data) if hole["family"] == family]
        wall = min((shape.distance(h["axis"]) - radius - h["r"], h["ref"], h["pin"])
                   for h in candidates for shape, radius in geometries)
        result[family] = {"drill_wall_mm": round(wall[0], 5), "hole": [*wall[1:]]}
        if candidates[0]["land"] is not None:
            gap = min((shape.distance(h["land"]) - radius, h["ref"], h["pin"])
                      for h in candidates for shape, radius in geometries)
            result[family].update(opening_mm=round(gap[0], 5), land=[*gap[1:]])
    return result


def review(data, board_file, model_dir, shells, resistor, nets):
    key = resistor.lower()
    emitter = "LED" + resistor[1:]
    native = k.LoadBoard(str(board_file))
    packages, switches = footprint_solids(native)
    shape = packages.pop(resistor)
    rect = shape.BoundingBox()
    usb = cq.Compound.makeCompound([part for _, part in located_usb_parts(
        native.FindFootprintByReference("J1"), model_dir / board_file.name)])
    part = data["parts"][resistor]
    mask = union_all([poly(p["mask"]) for p in part["pads"]])
    other = min((mask.distance(poly(p["mask"])), name, p["num"])
                for name, comp in data["parts"].items() if name != resistor
                for p in comp["pads"] if p["mask"])
    return {"board_sha256": data["hash"],
            f"{key}_pcb_xy_mm_deg": [*part["at"], part["angle"]],
            f"{key}_package_and_lands_to_holes": hole_gaps(data, [(physical(part), 0)]),
            f"{key}_to_another_footprint_mask_opening": {"mm": round(other[0], 5), "pad": [*other[1:]]},
            f"{key}_between_own_mask_openings_mm": round(poly(part["pads"][0]["mask"]).distance(
                poly(part["pads"][1]["mask"])), 5),
            f"{key}_to_its_emitter_package_and_lands_mm": round(
                physical(part).distance(physical(data["parts"][emitter])), 5),
            f"{key}_installed": {**{name: {"gap_mm": skin.distance(shape, rect),
                                         "overlap_mm3": round(intersection_volume(shape, solid), 7)}
                                 for name, (solid, skin) in shells.items()},
                               "nearest_switch": nearest_part(shape, switches),
                               "nearest_other_smt": nearest_part(shape, packages),
                               "usb_mm": round(shape.distance(usb), 5)},
            "trace_or_via_edge_to_holes": {net: hole_gaps(data, [(axis(t["a"], t["b"]), t["w"] / 2)
                                            for t in data["tracks"] if t["net"] == net])
                                          for net in nets}}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference-board", required=True, type=Path)
    p.add_argument("--board", type=Path, default=ROOT / "PCB/Atelier65-F446-1k.kicad_pcb")
    p.add_argument("--output", type=Path, default=ROOT / "progress/backlight-setback.json")
    p.add_argument("--resistor", default="R137", help="Reference of the backlight resistor to check.")
    p.add_argument("--net", action="append", help="Anode branch(es) to measure (default: historically reviewed branches 21/37).")
    args = p.parse_args()
    files = {name: ROOT / f"MECHANICAL/STP/ATELIER65_{name.upper()}.stp" for name in ("upper", "base")}
    shells = {name: (solid, Skin(solid)) for name, file in files.items() for solid in [load_shape(file)]}
    result = {"basis": "Nominal boundary-to-boundary distances in mm; hole openings use native pad mask polygons. "
                       "Mechanical distances use the purchased body envelopes, 0.05 mm assembly allowance and "
                       "the restored upper and base STEP solids. Solder fillets and assembly tolerances are not modelled.",
              "shell_sha256": {name: digest(path) for name, path in files.items()}}
    with TemporaryDirectory() as temp:
        for label, path in (("before", args.reference_board), ("after", args.board)):
            info = geometry(path, Path(temp) / f"{label}.json")
            result[label] = review(info, path, args.board.resolve().parent, shells, args.resistor,
                                   args.net or ("KEY_LED_A_21", "KEY_LED_A_37"))
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
