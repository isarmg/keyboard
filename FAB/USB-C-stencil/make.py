"""Generate and read back the 70-key J1-only paste stencil from KiCad and released CAM."""
import argparse
import csv
import io
import json
from collections import Counter
from itertools import combinations, pairwise
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import pcbnew as pcb
from gerbonara import GerberFile
from gerbonara.apertures import RectangleAperture
from gerbonara.graphic_objects import Arc, Flash, Line
from gerbonara.utils import MM
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "FAB"))
from cam_connectivity import holes, image  # noqa: E402
from inspect_cam import need  # noqa: E402

# KiCad front view, mm; +Y towards the keys. The two (X, 5.2) shoulders are
# tangent to the straight rear PCB edge on either side of the connector cutout.
FOIL = [(118.5, -17.8), (154.5, -17.8), (155.5, -16.8), (155.5, 4.7),
        (155.0, 5.2), (142.9, 5.2), (142.9, 11.7), (142.4, 12.2),
        (128.6, 12.2), (128.1, 11.7), (128.1, 5.2), (116.0, 5.2),
        (115.5, 4.7), (115.5, -14.8), (118.5, -17.8)]
PASTE = "J1-F_Paste.gtp"
OUTLINE = "J1-Foil-Outline.gko"
NOTE = "Fabrication-note.txt"
ZIP = "Atelier65-J1-local-stencil.zip"
FOIL_MM, TOL_MM = .100, .005


def layer(archive, suffix):
    names = [n for n in archive.namelist() if n.endswith(suffix)]
    need(len(names) == 1, f"Expected exactly one {suffix}: {names}")
    return archive.read(names[0])


def am(values):
    return tuple(round(v / 1e6, 6) for v in values)


def headers(function, polarity=None):
    text = [f"%TF.FileFunction,{function}*%", "%TF.SameCoordinates,Original*%"]
    if polarity:
        text.append(f"%TF.FilePolarity,{polarity}*%")
    return text + ["%FSLAX46Y46*%", "%MOMM*%", "%LPD*%", "G01*"]


def coord(x, y, mode):
    return f"X{round(x * 1e6)}Y{round(-y * 1e6)}D{mode:02d}*"


def gerber(lines):
    return ("\n".join([*lines, "M02*", ""])).encode("ascii")


def cam_rows(plot):
    rows = []
    for f in plot.objects:
        need(isinstance(f, Flash) and f.polarity_dark and isinstance(f.aperture, RectangleAperture)
             and not f.aperture.hole_dia and f.unit == f.aperture.unit == MM, "Expected positive metric rectangles")
        rows.append(tuple(round(v, 6) for v in (f.x, -f.y, f.aperture.w, f.aperture.h)))
    return sorted(rows)


def j1_source(path):
    board = pcb.LoadBoard(str(path))
    matches = [fp for fp in board.GetFootprints() if fp.GetReference() == "J1"]
    need(len(matches) == 1 and matches[0].GetValue() == "PTCFW-H22A-132"
         and matches[0].GetLayer() == pcb.F_Cu, "Wrong connector, side, or variant")
    fp = matches[0]
    paste, drill, names = [], [], []
    for p in fp.Pads():
        x, y = am(p.GetPosition())
        if p.GetAttribute() == pcb.PAD_ATTRIB_SMD:
            need(all(p.IsOnLayer(l) for l in (pcb.F_Cu, pcb.F_Mask, pcb.F_Paste))
                 and p.GetShape() == pcb.PAD_SHAPE_RECT and p.GetOrientationDegrees() % 180 == 0
                 and not p.IsOnLayer(pcb.B_Paste),
                 f"New SMD geometry at {p.GetNumber()}; review stencil")
            paste.append((x, y, *am(p.GetSize())))
            names.append((x, p.GetNumber()))
        else:
            need(p.GetAttribute() == pcb.PAD_ATTRIB_PTH and not p.IsOnLayer(pcb.F_Paste),
                 "Unexpected guide/shell feature or paste")
            drill.append((x, y, *am(p.GetDrillSize()), p.GetNumber()))
    with (ROOT / "PCB/YWF-PTCFW-H22A-132-pinout.csv").open() as data:
        pinout = sorted(csv.DictReader(data), key=lambda r: int(r["reference_pad"]), reverse=True)
    need([p for _, p in sorted(names)] == [r["kicad_pad"] for r in pinout]
         and len(pinout) == 12 and sum(len(r["contacts"].split("/")) for r in pinout) == 16, "Pin map changed")
    need(len(drill) == 6 and {p[-1] for p in drill} == {"SH1", "SH2", "SH3", "SH4", ""}, "Anchor/guide inventory")
    return board, sorted(paste), sorted(drill), pinout


def make_cam(rows):
    tools = {size: 10+i for i, size in enumerate(sorted({(w, h) for _, _, w, h in rows}))}
    paste = headers("Paste,Top", "Positive")
    for (w, h), tool in tools.items():
        paste.append(f"%ADD{tool}R,{w:.6f}X{h:.6f}*%")
    paste.append("%TO.C,J1*%")
    for x, y, w, h in rows:
        paste.extend([f"D{tools[w,h]}*", coord(x, y, 3)])
    paste.append("%TD*%")
    outline = headers("Profile,NP") + ["G04 OUTER FOIL CUT CENTERLINE ONLY - NOT PASTE*",
                                        "%TA.AperFunction,Profile*%", "%ADD10C,0.050000*%", "%TD*%", "D10*"]
    outline.extend(coord(x, y, 2 if i == 0 else 1) for i, (x, y) in enumerate(FOIL))
    return {PASTE: gerber(paste), OUTLINE: gerber(outline), NOTE: (HERE / NOTE).read_bytes()}


def pack(files):
    data = io.BytesIO()
    with ZipFile(data, "w") as z:
        for name, content in files.items():
            item = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            item.create_system, item.external_attr = 3, 0o100644 << 16
            z.writestr(item, content, compress_type=ZIP_DEFLATED)
    return data.getvalue()


def inspect_zip(data, board, rows, drill, pinout, assembly, fab):
    with ZipFile(io.BytesIO(data)) as z:
        need(z.testzip() is None and sorted(z.namelist()) == sorted((PASTE, OUTLINE, NOTE)), "Unexpected ZIP members/CRC")
        raw = z.read(PASTE)
        local = GerberFile.from_string(raw.decode())
        need(local.file_attrs.get(".FileFunction") == ("Paste", "Top") and
             local.file_attrs.get(".FilePolarity") == ("Positive",) and
             all(o.attrs.get(".C") == ("J1",) for o in local.objects), "Wrong face, polarity or ref")
        outline = GerberFile.from_string(z.read(OUTLINE).decode())
    need(outline.file_attrs.get(".FileFunction") == ("Profile", "NP") and
         all(isinstance(o, Line) and o.unit == MM and o.polarity_dark for o in outline.objects), "Bad foil outline")
    edges = [[(o.x1, -o.y1), (o.x2, -o.y2)] for o in outline.objects]
    need(edges == [list(p) for p in pairwise(FOIL)], "Outline is not the specified closed cut centreline")
    contour = Polygon(FOIL)
    need(contour.is_valid and contour.bounds == (115.5, -17.8, 155.5, 12.2), "40 × 30 mm foil expected")
    full = GerberFile.from_string(layer(assembly, ".gtp").decode())
    full.objects = [o for o in full.objects if o.attrs.get(".C") == ("J1",)]
    need(cam_rows(local) == cam_rows(full) == rows, "Gerber mismatch with released paste or native J1 copper")
    need(Counter((w, h) for _, _, w, h in rows) == {(0.3, 0.8):8, (0.65, 0.8):4}, "Expected 8 single + 4 double lands")
    need(all((len(r["contacts"].split("/")) == 2) == (w == .65)
             for (_, _, w, _), r in zip(rows, pinout)), "Double-tail land has wrong aperture")
    windows = [box(x-w/2, y-h/2, x+w/2, y+h/2) for x, y, w, h in rows]
    printed = image(raw)  # Gerber coordinates: +Y towards the outside of the keyboard
    need(printed.geom_type == "MultiPolygon" and len(printed.geoms) == 12, "Merged/missing openings")
    need(contour.contains(unary_union(windows)), "Window outside local steel foil")
    for suffix in ("F_Cu.gtl", "F_Mask.gts"):
        need(printed.difference(image(layer(fab, suffix)).buffer(.000001)).is_empty,
             "Window off solderable top copper or mask opening")
    cuts = holes(fab)
    for x, y, _, _, _ in drill:
        matched = [shape for c, shape, layers, plated in cuts
                   if plated and tuple(layers) == (1,2,3,4) and abs(c.x-x)+abs(c.y+y) < .000002]
        need(len(matched)==1 and printed.disjoint(matched[0]), "Shell or guide intersects paste")
    # The foil is intended for the connector first, before switches SW7/SW8.
    # The nearby front SMT bounding boxes include copper, silk and courtyard outlines.
    other = []
    for fp in board.GetFootprints():
        if fp.GetReference() != "J1" and any(p.GetAttribute() == pcb.PAD_ATTRIB_SMD and p.IsOnLayer(pcb.F_Cu)
                                             for p in fp.Pads()):
            b = fp.GetBoundingBox(False, False)
            r = box(*am(b.GetOrigin()), *am(b.GetEnd()))
            other.append((contour.distance(r), fp.GetReference()))
    clear, ref = min(other)
    need(clear > .3, f"Foil overlaps/is too close to neighbouring footprint {ref}; review toe")
    pitch = [round(r[0]-l[0], 6) for l, r in pairwise(rows)]
    need(all(y == 10.25 for _, y, _, _ in rows) and pitch == [.85,.67]+[.5]*7+[.67,.85], "J1 pitch/orientation")
    minimum = min(a.distance(b) for a,b in combinations(windows, 2))
    ar = lambda t: min(p.area/(p.length*t) for p in windows)
    need(minimum >= .100 and ar(FOIL_MM+TOL_MM) >= .66, "Foil release rule failed")
    board_edge = GerberFile.from_string(layer(fab, "Edge_Cuts.gm1").decode())
    lines = [((o.x1,-o.y1),(o.x2,-o.y2)) for o in board_edge.objects if isinstance(o, Line)]
    ends = {pt for seg in lines if seg[0][1] == seg[1][1] == 5.2 for pt in seg}
    need({(128.1,5.2),(142.9,5.2)} <= ends and any(set(seg) == {(131.31,9.64),(139.69,9.64)}
         for seg in lines), "Local registration edge changed")
    report = {"board": "Atelier65 70-key, component side", "ref": "J1", "part": "YWF PTCFW-H22A-132",
              "foil_mm": FOIL_MM, "foil_tolerance_mm": TOL_MM, "foil_overall_mm":[40,30],
              "single_land_openings":8, "double_land_openings":4, "tails":16, "paste_pth":0,
              "min_web_mm":round(minimum,6), "center_pitches_left_to_right_mm":pitch,
              "min_area_ratio_nominal":round(ar(FOIL_MM),5), "min_area_ratio_max_foil":round(ar(FOIL_MM+TOL_MM),5),
              "opening_to_foil_edge_min_mm": round(min(p.distance(contour.boundary) for p in windows), 5),
              "native_and_released_top_paste_match":True, "all_inside_exposed_top_copper":True,
              "nearest_other_smt_footprint_bounds":[ref,round(clear,5)], "physical_print":"not run"}
    return report, board_edge


def reference_svg(rows, drill, edge):
    # Drawing coordinates are native KiCad (Y down). Show true-size and magnified views separately.
    region = box(114.5, 4, 156.5, 13)
    cuts = []
    for o in edge.objects:
        segments = o.approximate(.002, MM) if isinstance(o, Arc) else [o]
        for s in segments:
            part = LineString([(s.x1, -s.y1), (s.x2, -s.y2)]).intersection(region)
            if part.geom_type == "LineString" and not part.is_empty:
                (x,y),(a,b)=part.coords
                cuts.append(f"M{x:.4f},{y:.4f}L{a:.4f},{b:.4f}")
    path = " ".join(cuts)
    windows = "".join(f'<rect x="{x-w/2:g}" y="{y-h/2:g}" width="{w:g}" height="{h:g}"/>' for x,y,w,h in rows)
    pth = "".join(f'<rect x="{x-w/2:g}" y="{y-h/2:g}" width="{w:g}" height="{h:g}" rx="{min(w,h)/2:g}"/>' for x,y,w,h,_ in drill)
    foil = " ".join(f"{x:g},{y:g}" for x,y in FOIL)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="105mm" height="52mm" viewBox="0 0 105 52">
<title>Atelier65 J1 — top alignment, reference only</title>
<defs><g id="sites"><path d="{path}" fill="none" stroke="#077866" stroke-width=".12"/>
<g fill="#e67d12">{windows}</g><g fill="none" stroke="#557088" stroke-width=".1">{pth}</g></g>
<clipPath id="zoom"><rect x="128.1" y="6.3" width="14.8" height="5.9"/></clipPath></defs>
<g font-family="DejaVu Sans, sans-serif" fill="#12283e">
<text x="4" y="4" font-size="2.5" font-weight="bold">J1  /  TOP, PORT UP</text>
<text x="52" y="4" font-size="2" font-weight="bold">CONTACT ROW  /  3:1</text>
<g transform="translate(-110.5,25.8)"><polygon points="{foil}" fill="none" stroke="#152c43" stroke-width=".2"/>
<use xlink:href="#sites"/><path d="M135.5,-11v-2.5m-.6,.75l.6,-.75l.6,.75" fill="none" stroke="#12283e" stroke-width=".18"/>
<text x="135.5" y="-6" font-size="1.7" text-anchor="middle">OUTSIDE PCB</text></g>
<g transform="translate(77,23) scale(3) translate(-135.5,-10.25)" clip-path="url(#zoom)"><use xlink:href="#sites"/></g>
<text x="65" y="29.5" font-size="1.6">12</text><text x="86" y="29.5" font-size="1.6">1</text>
<text x="52" y="35" font-size="1.8" fill="#c16306">Orange = 12 paste apertures</text>
<text x="52" y="38" font-size="1.8" fill="#077866">Green = actual board edge</text>
<text x="52" y="41" font-size="1.8" fill="#557088">Blue = drill/slot, NO paste</text>
<path d="M5 38v10h10m-10-10h1m9 10v-1" fill="none" stroke="#12283e" stroke-width=".16"/>
<text x="7" y="45" font-size="1.65">10 mm both axes</text><text x="52" y="47" font-size="1.8">Left drawing 1:1 • print 100%</text>
<text x="52" y="50" font-size="1.7">REFERENCE ONLY — not laser artwork</text></g></svg>
'''.encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify all existing artifacts instead of replacing them")
    parser.add_argument("--board", type=Path, default=ROOT / "PCB/Atelier65-F446-1k.kicad_pcb")
    parser.add_argument("--assembly", type=Path, default=ROOT / "FAB/Atelier65-PCB-assembly.zip")
    parser.add_argument("--fabrication", type=Path, default=ROOT / "FAB/Atelier65-PCB-fabrication.zip")
    args = parser.parse_args()
    board, rows, drill, pinout = j1_source(args.board)
    files = make_cam(rows)
    data = pack(files)
    with ZipFile(args.assembly) as assembly, ZipFile(args.fabrication) as fab:
        result, edge = inspect_zip((HERE/ZIP).read_bytes() if args.check else data, board, rows, drill, pinout, assembly, fab)
    outputs = {**files, ZIP:data, "alignment-1to1.svg":reference_svg(rows, drill, edge),
               "verification.json":(json.dumps(result, indent=2)+"\n").encode()}
    for name, contents in outputs.items():
        if args.check:
            need((HERE/name).read_bytes()==contents, f"{name} differs from regenerated output")
        elif name != NOTE:
            (HERE/name).write_bytes(contents)
    print(json.dumps(result, separators=(",",":")))


if __name__ == "__main__":
    main()
