"""Measure solder-window separation and drill-to-copper margins in exported CAM."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import pcbnew as pcb
from shapely import STRtree
from shapely.geometry import Point

if __package__:
    from .cam_connectivity import CHORD_ERROR, holes, image
else:
    from cam_connectivity import CHORD_ERROR, holes, image


def polygons(shape):
    return ([shape] if shape.geom_type == "Polygon" else
            [part for part in shape.geoms if part.geom_type == "Polygon"])


def closest(shape, tree, excluded):
    for radius in (.25, .5, 1., 2., 5., 10.):
        items = [i for i in tree.query(shape, predicate="dwithin", distance=radius)
                 if i not in excluded]
        if items:
            gap, index = min((tree.geometries[i].distance(shape), int(i)) for i in items)
            return round(max(0., gap - 2 * CHORD_ERROR), 5), index
    return None, None


def report(board_file, archive_file, extra_refs=()):
    board = pcb.LoadBoard(str(board_file))
    pads, target = [], []
    for footprint in board.GetFootprints():
        ref = footprint.GetReference()
        for index, pad in enumerate(footprint.Pads(), 1):
            p = pad.GetPosition()
            point = Point(pcb.ToMM(p.x), -pcb.ToMM(p.y))
            label = f"{ref}.{pad.GetNumber() or 'slot-' + str(index)}"
            row = (label, pad, point)
            pads.append(row)
            kind = pad.GetAttribute()
            if ref == "J1" or ref.startswith("SW") and kind in (pcb.PAD_ATTRIB_PTH, pcb.PAD_ATTRIB_NPTH):
                group = "usb_c" if ref == "J1" else "switch_leads" if kind == pcb.PAD_ATTRIB_PTH else "switch_posts"
                target.append((group, *row))
            elif ref in extra_refs:
                target.append(("changed_smt", *row))

    sides = {}
    with ZipFile(archive_file) as archive:
        drills = holes(archive)
        drill_tree = STRtree([point for point, *_ in drills])
        for face, copper_ext, mask_ext, layer in (("front", ".gtl", ".gts", pcb.F_Cu),
                                                 ("back", ".gbl", ".gbs", pcb.B_Cu)):
            def tree(suffix):
                name, = [n for n in archive.namelist() if n.endswith(suffix)]
                return STRtree(polygons(image(archive.read(name))))

            copper, mask = tree(copper_ext), tree(mask_ext)
            opening_pads = defaultdict(list)
            nets = {}
            for label, pad, point in pads:
                if pad.IsOnLayer(layer):
                    nets[label] = pad.GetNetname()
                    for opening in mask.query(point, predicate="intersects"):
                        opening_pads[int(opening)].append(label)

            groups = defaultdict(list)
            for group, label, pad, point in target:
                result = {"pad": label}
                kind = pad.GetAttribute()
                if kind in (pcb.PAD_ATTRIB_PTH, pcb.PAD_ATTRIB_NPTH):
                    index, = drill_tree.query(point, predicate="dwithin", distance=.0005)
                    drill = drills[index][1]
                    own = (set(copper.query(point, predicate="intersects"))
                           if kind == pcb.PAD_ATTRIB_PTH else set())
                    result["drill_to_other_local_copper_mm"], _ = closest(drill, copper, own)
                if pad.IsOnLayer(layer):
                    openings = mask.query(point, predicate="intersects")
                    if len(openings) == 1:
                        i = int(openings[0])
                        gap, neighbor = closest(mask.geometries[i], mask, {i})
                        result["mask_web_mm"] = gap
                        result["neighbor"] = opening_pads[neighbor] if neighbor is not None else []
                        neighbors = [name for name in opening_pads[i] if name != label]
                        if neighbors:
                            result["shared_opening"] = neighbors
                            result["shared_other_named_nets"] = [name for name in neighbors
                                                                if nets[name] != nets[label]]
                if len(result) > 1:
                    groups[group].append(result)

            side = {}
            for group, rows in groups.items():
                summary = {"sites": len(rows)}
                for metric in ("drill_to_other_local_copper_mm", "mask_web_mm"):
                    observed = [row for row in rows if row.get(metric) is not None]
                    if observed:
                        lowest = min(row[metric] for row in observed)
                        keys = ("pad", "neighbor") if metric == "mask_web_mm" else ("pad",)
                        summary[metric] = lowest
                        summary[metric + "_limiting"] = [
                            {key: row[key] for key in keys if key in row}
                            for row in observed if row[metric] == lowest]
                summary["shared_openings"] = [row for row in rows if "shared_opening" in row]
                selected = [row for row in rows if row["pad"].split(".", 1)[0] in extra_refs]
                if selected:
                    summary["requested_sites"] = selected
                side[group] = summary
            sides[face] = side

    return {"pcb_sha256": sha256(board_file.read_bytes()).hexdigest(),
            "fabrication_zip_sha256": sha256(archive_file.read_bytes()).hexdigest(),
            "units": "mm",
            "method": "External-layer Gerber and physical drill geometry. The drill-to-copper metric excludes the local island connected to the plated barrel; isolated islands could share a net through a different layer. Mask web is distance between finished artwork openings, not a measured manufactured part. Distances deduct twice the arc discretization bound.",
            "layers": sides}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", type=Path)
    parser.add_argument("fabrication", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ref", action="append", default=[], help="Also measure openings on this placed reference.")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report(args.board, args.fabrication, args.ref), indent=2) + "\n")
