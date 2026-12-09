"""Compare the released CAM and assembly orders with the native PCB and purchasing source."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import pcbnew as pcb
from shapely.geometry import LineString, Point
from shapely.ops import polygonize_full
from gerbonara import GerberFile
from gerbonara.graphic_objects import Flash
from gerbonara.utils import MM

from cam_connectivity import CHORD_ERROR, LOCATOR_XY_MM, connectivity, holes, image, paint, polygon
from design_population import NC_FILE, nc_order, schematic_nc, switch_population
from stencil import inspect_stencil
from inspect_cam import drills, equal_rows, ipc, need, outline, xy

ROOT = Path(__file__).resolve().parents[1]
PLOTS = {"Copper,L1,Top", "Copper,L2,Inr", "Copper,L3,Inr", "Copper,L4,Bot", "Legend,Top", "Legend,Bot",
         "Soldermask,Top", "Soldermask,Bot", "Profile,NP", "Paste,Top"}
LAYERS = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask,F.Silkscreen,B.Silkscreen,Edge.Cuts,F.Paste"


def member(archive, suffix):
    name, = [n for n in archive.namelist() if n.endswith(suffix)]
    return archive.read(name)


def csv_rows(blob):
    return list(csv.DictReader(io.StringIO(blob.decode("utf-8-sig"))))


def gerber_function(data):
    return re.search(rb"%TF\.FileFunction,([^*]+)\*%", data)[1].decode()


def artwork_commands(data):
    # Keep all geometry, apertures, net attributes and modal state, only discard the two clocks.
    return [s for s in data.splitlines() if not s.startswith((b"%TF.CreationDate,", b"G04 Created by KiCad "))]


def plots(args, source, fabrication, assembly):
    job = json.loads(member(fabrication, ".gbrjob"))
    archived = {}
    for layer in job["FilesAttributes"]:
        blob = fabrication.read("Gerber/" + layer["Path"])
        function = gerber_function(blob)
        # The job schema uses Profile and SolderMask; the Gerber X2 header adds
        # the non-plated outline subtype and spells mask with a lower-case m.
        job_function = "Profile,NP" if layer["FileFunction"] == "Profile" else layer["FileFunction"]
        need(function.casefold() == job_function.casefold() and function not in archived,
             f"Gerber job layer mismatch or duplication: {layer['Path']}")
        archived[function] = blob
    gerbers = {"Gerber/" + layer["Path"] for layer in job["FilesAttributes"]}
    need(gerbers == {n for n in fabrication.namelist() if n.startswith("Gerber/") and not n.endswith(".gbrjob")},
         "Fabrication archive contains a Gerber absent from the job")
    stencil = member(assembly, ".gtp")
    archived[gerber_function(stencil)] = stencil
    need(set(archived) == PLOTS, "Unexpected archived Gerber layers")
    with TemporaryDirectory() as work:
        subprocess.run([args.kicad_cli, "pcb", "export", "gerbers", "--check-zones", "--layers", LAYERS,
                        "-o", work + "/", str(args.board)], check=True, stdout=subprocess.DEVNULL)
        fresh_files = [p for p in Path(work).iterdir() if p.suffix != ".gbrjob"]
        compared = {}
        for path in fresh_files:
            data = path.read_bytes()
            function = gerber_function(data)
            need(function in archived and function not in compared, f"Unexpected freshly plotted layer {function}")
            commands = artwork_commands(archived[function])
            need(commands == artwork_commands(data), f"{function} Gerber command stream differs from native board plot")
            compared[function] = len(commands)
        need(set(compared) == PLOTS, "Missing source plot")
        fresh_job = json.loads(next(Path(work).glob("*.gbrjob")).read_bytes())
        for key in ("GeneralSpecs", "DesignRules", "MaterialStackup"):
            need(job[key] == fresh_job[key], f"Gerber job {key} differs from the board")
    return {"compared_gerber_lines": dict(sorted(compared.items())), "edge_cuts": outline(source, archived["Profile,NP"].decode()),
            "finished_thickness_mm": job["GeneralSpecs"]["BoardThickness"], "finish": job["GeneralSpecs"]["Finish"],
            "copper_um_top_to_bottom": [round(1000 * l["Thickness"]) for l in job["MaterialStackup"] if l["Type"] == "Copper"]}


def assembly_data(board, package, purchasing):
    fitted = {f.GetReference(): f for f in board.GetFootprints() if not f.IsExcludedFromBOM() and not f.IsDNP()}
    excluded = sorted(f.GetReference() for f in board.GetFootprints() if f.IsExcludedFromBOM() or f.IsDNP())
    parts = {}
    with purchasing.open(encoding="utf-8-sig", newline="") as stream:
        for group in csv.DictReader(stream):
            need(None not in group and None not in group.values(), "Malformed purchasing CSV columns")
            for ref in group["Designators"].split(","):
                ref = ref.strip()
                need(ref not in parts, f"Duplicate purchasing reference {ref}")
                parts[ref] = group

    seen, smt, generic, process = set(), set(), [], Counter()
    for group in csv_rows(member(package, "-BOM.csv")):
        refs = [r.strip() for r in group["Designators"].split(",")]
        need(len(refs) == int(group["Quantity"]), f"Invalid BOM order quantity, {refs}")
        for ref in refs:
            need(ref not in seen and ref in fitted and ref in parts, f"Unexpected or duplicate BOM designator {ref}")
            seen.add(ref)
            fp, part = fitted[ref], parts[ref]
            need(fp.GetValue() == part["Board value"] and fp.GetFPIDAsString() in part["Footprints"].split("|"),
                 f"Board value/footprint differs from purchasing specification, {ref}")
            for field in ("MPN", "Manufacturer", "Purchasing specification", "Process"):
                need(group[field] == part[field], f"Delivered BOM differs from purchasing source for {ref} / {field}")
            if "Datasheet" in part:
                need(group.get("Datasheet") == part["Datasheet"], f"Source/order datasheet differs for {ref}")
                if part["Datasheet"]:
                    need(part["Datasheet"].startswith(("https://", "http://")), f"Unexpected datasheet link for {ref}")
            if fp.HasField("MPN") and fp.GetFieldText("MPN"):
                need(fp.GetFieldText("MPN") == group["MPN"], f"Board-pinned MPN and order differ, {ref}")
            if group["Process"] == "SMT":
                smt.add(ref)
        process[group["Process"]] += len(refs)
        if not group["MPN"] or not group["Manufacturer"]:
            generic.append({"designators": refs, "specification": group["Purchasing specification"]})
    need(seen == set(fitted), f"Incomplete BOM coverage: {set(fitted) - seen}")

    placed = set()
    for row in csv_rows(member(package, "-pos.csv")):
        ref = row["Ref"]
        need(ref not in placed and ref in smt, f"Unexpected or duplicate placement {ref}")
        placed.add(ref)
        fp = fitted[ref]
        need(fp.GetLayer() == pcb.F_Cu and row["Side"] == "top", f"Placement side {ref}")
        need(row["Val"] == fp.GetValue() and row["Package"] == fp.GetFPIDAsString().split(":", 1)[1],
             f"Placement value or package {ref}")
        angle_error = (float(row["Rot"]) - fp.GetOrientationDegrees() + 180) % 360 - 180
        a, b = xy(fp.GetPosition())
        if ref == "J1":
            # On the assembled top face the taught roof location is 1.20 mm
            # right of the centerline and 5.25 mm behind the recessed tongue.
            angle = fp.GetOrientation()
            a += 1_200_000 * angle.Cos() + 7_000_000 * angle.Sin()
            b += 1_200_000 * angle.Sin() - 7_000_000 * angle.Cos()
        need(abs(angle_error) < 1e-6 and abs(float(row["PosX"]) * 1e6 - a) < 0.51
             and abs(float(row["PosY"]) * 1e6 - b) < 0.51, f"Position or angle of {ref}")
    need(placed == smt, f"SMT placements omitted {smt - placed}")
    linked = {r for r in seen if parts[r].get("Datasheet")}
    tp = {fp.GetReference(): {"label": fp.GetValue(), "net": next(iter(fp.Pads())).GetNetname()}
          for fp in board.GetFootprints() if re.fullmatch(r"TP\d+", fp.GetReference())}
    return {"fitted_designators": len(fitted), "process_counts": dict(process), "front_placements": len(placed),
            "excluded_from_population": excluded, "designators_with_purchasing_datasheet_link": len(linked),
            "purchasing_groups_without_fixed_mpn_or_manufacturer": generic,
            "designators_without_fixed_mpn_or_manufacturer": sum(len(g["designators"]) for g in generic),
            "probe_points": dict(sorted(tp.items())), "probe_label_net_mismatches": [k for k in sorted(tp) if tp[k]["label"] != tp[k]["net"]]}


def fill(board, fabrication):
    expected, actual = Counter(), Counter()
    exposed = {pcb.F_Cu: [], pcb.B_Cu: []}
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            for layer, mask in ((pcb.F_Cu, pcb.F_Mask), (pcb.B_Cu, pcb.B_Mask)):
                if pad.IsOnLayer(layer) and pad.IsOnLayer(mask):
                    poly = pcb.SHAPE_POLY_SET()
                    pad.TransformShapeToPolygon(poly, layer, pad.GetSolderMaskExpansion(mask), 1000, pcb.ERROR_OUTSIDE)
                    exposed[layer].append((poly.BBox(), poly, fp.GetReference(), pad.GetNumber()))
    unfilled_openings = []
    for via in board.GetTracks():
        if not isinstance(via, pcb.PCB_VIA):
            continue
        pos, dia = via.GetPosition(), via.GetDrillValue()
        drilled = pcb.BOX2I(pcb.VECTOR2I(pos.x - dia // 2, pos.y - dia // 2), pcb.VECTOR2I(dia, dia))
        owners = set()
        for layer, polygons in exposed.items():
            if via.IsOnLayer(layer):
                for box, poly, ref, number in polygons:
                    if box.Intersects(drilled) and poly.Collide(pos, dia // 2):
                        owners.add((ref, number))
        filled = via.GetFillingMode() == pcb.FILLING_MODE_FILLED
        capped = via.GetCappingMode() == pcb.CAPPING_MODE_CAPPED
        need(filled == capped, "Via has mismatched fill and cap specification")
        if owners and not filled:
            unfilled_openings.append({"pad_ids": sorted(owners), "drill_xy_nm": xy(pos), "net": via.GetNetname()})
        if filled:
            ref = ", ".join(r for r, _ in sorted(owners))
            pad = ", ".join(n for _, n in sorted(owners))
            expected[ref, pad, via.GetNetname(), *xy(pos), dia, board.GetLayerName(via.TopLayer()),
                     board.GetLayerName(via.BottomLayer())] += 1
    for row in csv_rows(member(fabrication, "-filled-vias.csv")):
        actual[row["Component"], row["Pad"], row["Net"], *(round(float(row[k]) * 1e6) for k in
               ("DrillX_mm", "DrillY_mm", "DrillDiam_mm")), row["Top"], row["Bottom"]] += 1
    equal_rows(actual, expected, "Selective fill list (owner, net, bore, coordinates, span)")
    need(not unfilled_openings, f"Unfilled via drill intersects external solder land: {unfilled_openings[:3]}")
    return {"listed_sites": actual.total(), "component_insertion_holes_filled": 0,
            "unlisted_via_drills_intersecting_external_pad_openings": unfilled_openings}


SEAT_LAYERS = {
    "F.Cu": ".gtl", "In1.Cu": ".g1", "In2.Cu": ".g2", "B.Cu": ".gbl",
    "F.Mask": ".gts", "B.Mask": ".gbs", "F.Silkscreen": ".gto", "B.Silkscreen": ".gbo",
}


def mounting_seats(board, plots):
    """Measure copper and surface finishes relative to the finished metal clamps."""
    shapes = {layer: image(data) for layer, data in plots.items()}
    parts = {}
    bare = {}
    for face in ("F", "B"):
        mask = shapes[face + ".Mask"]
        parts[face] = list(mask.geoms) if mask.geom_type == "MultiPolygon" else [mask]
        bare[face] = shapes[face + ".Cu"].intersection(mask)

    measurements = {}
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if not re.fullmatch(r"H\d+", ref):
            continue
        seat, = [item for item in fp.GraphicalItems() if item.GetLayer() == pcb.B_CrtYd
                 and item.GetShapeStr() == "Circle"]
        x, y = xy(seat.GetCenter())
        need(xy(fp.GetPosition()) == (x, y), f"Mounting seat is off center at {ref}")
        hole, = fp.Pads()
        need(hole.GetAttribute() == pcb.PAD_ATTRIB_NPTH and xy(hole.GetPosition()) == (x, y)
             and hole.GetDrillSize().x == hole.GetDrillSize().y == 2000000, f"Incorrect Ø2.00 mm unplated bore at {ref}")
        center = Point(x / 1e6, y / 1e6)
        radius = seat.GetRadius() / 1e6
        need(radius >= 2.0, f"Isolated mounting seat is smaller than Ø4.00 mm at {ref}")
        copper = {}
        for layer in ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu"):
            # Enclosure limits are radial. Subtract the maximum arc chord error.
            copper[layer] = center.distance(shapes[layer]) - CHORD_ERROR
            need(copper[layer] >= radius, f"{layer} copper enters the mounting seat at {ref}")
        record = {"minimum_axis_to_copper_by_layer_mm": {k: round(d, 5) for k, d in copper.items()}}
        for face, clamp_radius in (("F", 3.63 / 2), ("B", 3.73 / 2)):
            own = [opening for opening in parts[face] if opening.covers(center)]
            need(len(own) == 1, f"Missing isolated NPTH mask opening at {ref} on {face}")
            other_opening = min(center.distance(p) for p in parts[face] if p is not own[0])
            silk = shapes[face + ".Silkscreen"]
            ink = None if silk.is_empty else center.distance(silk) - CHORD_ERROR - clamp_radius
            need(ink is None or ink >= 0, f"Legend ink under {face} metal clamp at {ref}")
            copper_margin = copper[face + ".Cu"] - clamp_radius
            record[face] = {
                "max_clamp_od_mm": 2 * clamp_radius,
                "radial_clearance_to_copper_mm": round(copper_margin, 5),
                "radial_clearance_to_exposed_copper_mm": round(center.distance(bare[face]) - CHORD_ERROR - clamp_radius, 5),
                "clearance_to_other_mask_opening_mm": round(other_opening - CHORD_ERROR - clamp_radius, 5),
                "clearance_to_silkscreen_mm": None if ink is None else round(ink, 5),
                "own_mask_opening_max_radius_mm": round(max(center.distance(Point(point))
                        for point in own[0].exterior.coords) + CHORD_ERROR, 5),
            }
        measurements[ref] = record
    need(len(measurements) == 9, "Expected nine isolated PCB mounting seats")
    margin, ref, face = min((row[face]["radial_clearance_to_copper_mm"], ref, face)
                            for ref, row in measurements.items() for face in ("F", "B"))
    return {"inspected_mounting_seats": len(measurements), "seats": dict(sorted(measurements.items())),
            "maximum_center_displacement_before_outer_copper_contact_mm": margin,
            "limiting_seat_and_face": [ref, face], "geometry_chord_error_mm": CHORD_ERROR,
            "basis": "Nominal CAM copper relative to the maximum finished clamp diameters. "
                     "Subtract PCB-to-case registration and fabrication tolerances from the radial clearance."}


def usb_footprint(board, fabrication):
    """Check all lands against YWF P-TCF-200 A0 dimensions and the project-approved numbered tail drawing."""
    socket = board.FindFootprintByReference("J1")
    need(socket.GetValue() == "PTCFW-H22A-132"
         and socket.GetFPIDAsString() == "Atelier:USB_C_YWF_PTCFW_H22A_132",
         "Wrong YWF short-shell receptacle or footprint")
    # The drawing shows the opening at the foot of the page. On this board the
    # mating cable comes from decreasing KiCad Y. Read the rotated row left-to-right.
    row = (
        ("A12_B1", "GND", -3.27), ("A9_B4", "VBUS", -2.42),
        ("A8", "unconnected-(J1-SBU1-PadA8)", -1.75), ("B5", "CC2", -1.25),
        ("A7", "PORT_DN", -.75), ("B6", "PORT_DP", -.25),
        ("A6", "PORT_DP", .25), ("B7", "PORT_DN", .75),
        ("B8", "unconnected-(J1-SBU2-PadB8)", 1.25), ("A5", "CC1", 1.75),
        ("A4_B9", "VBUS", 2.42), ("A1_B12", "GND", 3.27),
    )
    for pin, net, offset in row:
        pad = socket.FindPadByNumber(pin)
        need(pad and pad.GetNetname() == net and pad.GetAttribute() == pcb.PAD_ATTRIB_SMD
             and all(pad.IsOnLayer(layer) for layer in (pcb.F_Cu, pcb.F_Mask, pcb.F_Paste))
             and not pad.IsOnLayer(pcb.B_Cu), f"USB front contact or net at {pin}")
        bounds = pad.GetBoundingBox()
        need(tuple(pad.GetPosition()) == (socket.GetPosition().x + round(offset * 1e6), socket.GetPosition().y + 8850000)
             and (bounds.GetWidth(), bounds.GetHeight()) == (650000 if "_" in pin else 300000, 800000),
             f"USB solder-land position or size at {pin}")
    # Component-side dimensions in mm; front/rear refer to the insertion mouth.
    anchor_sites = {
        "SH1": (129.85, 10.00, .55, 1.90), "SH2": (141.15, 10.00, .55, 1.90),
        "SH3": (130.15, 8.075, .50, 1.55), "SH4": (140.85, 8.075, .50, 1.55),
    }
    all_sites = {**anchor_sites, **{name: (*xy_mm, .52, .52) for name, xy_mm in LOCATOR_XY_MM.items()}}
    measures, guides = {}, {}
    bores = holes(fabrication)
    edge_stroke = image(member(fabrication, ".gm1"))
    faces = {face: GerberFile.from_string(member(fabrication, ext).decode())
             for face, ext in (("F.Cu", ".gtl"), ("B.Cu", ".gbl"))}
    for pin, (x, y, width, length) in all_sites.items():
        is_guide = pin in LOCATOR_XY_MM
        pad_number = "" if is_guide else pin
        [pad] = [p for p in socket.Pads() if p.GetNumber() == pad_number
                 and tuple(p.GetPosition()) == (round(x * 1e6), round(y * 1e6))]
        need(pad.GetAttribute() == pcb.PAD_ATTRIB_PTH and pad.GetNetname() == ("" if is_guide else "GND")
             and all(pad.IsOnLayer(layer) for layer in (pcb.F_Cu, pcb.B_Cu, pcb.F_Mask, pcb.B_Mask))
             and not pad.IsOnLayer(pcb.F_Paste), f"USB anchor/guide process or electrical assignment at {pin}")
        hole = pad.GetEffectiveHoleShape()
        half_travel = (length - width) / 2
        endpoints = {(round(x*1e6), round((y+t)*1e6)) for t in (-half_travel, half_travel)}
        need(hole.GetWidth() == round(width * 1e6) and {tuple(hole.GetStart()),tuple(hole.GetEnd())} == endpoints,
             f"USB plated slot diameter, endpoints or orientation at {pin}")
        # Measure the plated opening from delivered Excellon, the copper land from
        # its X2 pad flash and the board edge from the plotted milling artwork.
        [bore] = [geom for site, geom, span, plated in bores
                  if plated and tuple(span) == (1, 2, 3, 4) and site.distance(Point(x, -y)) <= .001]
        ring = {}
        for face, plot in faces.items():
            [flash] = [obj for obj in plot.objects if isinstance(obj, Flash)
                       and obj.attrs.get(".P") == ("J1", pad_number)
                       and abs(obj.unit.convert_to(MM, obj.x) - x) < .001
                       and abs(obj.unit.convert_to(MM, obj.y) + y) < .001]
            stamp = paint((p.polarity_dark, polygon(p)) for p in flash.to_primitives(MM))
            need(stamp.covers(bore), f"{face} pad does not enclose full {pin} plated slot")
            # Subtract chords at both boundaries. The edge stroke itself is a
            # conservative limit because the mechanical profile is its centerline.
            ring[face] = round(min(bore.distance(stamp.boundary), bore.distance(edge_stroke))
                               - 2 * CHORD_ERROR, 5)
        tolerance = .02 if is_guide else .05
        margin = min(ring.values()) - tolerance / 2
        need(margin > 0, f"Maximum finished hole could break out of pad at {pin}")
        site = {"x_mm": x, "y_mm": y, "minimum_nominal_external_ring_mm": ring}
        if is_guide:
            guides[pin] = {**site, "finished_diameter_mm": width, "diameter_tolerance_mm": tolerance,
                           "radial_registration_and_etch_budget_at_maximum_hole_mm": round(margin, 5)}
        else:
            measures[pin] = {**site, "finished_slot_mm": [width, length], "width_and_length_tolerance_mm": tolerance,
                             "radial_registration_and_etch_budget_at_maximum_slot_mm": round(margin, 5)}
    need(len(list(socket.Pads())) == len(row) + len(all_sites), "Unexpected USB lands, anchors or guides")
    return {"receptacle": socket.GetValue(), "contact_lands_top_bottom": [len(row), 0],
            "soldered_contact_tails": 16, "shared_two_tail_lands": 4,
            "open_grounded_shell_slots": measures, "electrically_unassigned_plated_guides": guides}



def package_notes(board, fabrication, assembly, source_dir, soldering_drawing, pinout_drawing):
    work_drawing = assembly.read("Atelier65-USB-soldering.pdf")
    need(work_drawing.startswith(b"%PDF-") and work_drawing == soldering_drawing.read_bytes(),
         "Assembly order does not include the current J1 soldering drawing")
    pinout_pdf = assembly.read("Atelier65-USB-pinout.pdf")
    need(pinout_pdf.startswith(b"%PDF-") and pinout_pdf == pinout_drawing.read_bytes(),
         "Assembly order does not include the current numbered J1 contact drawing")
    filled = csv_rows(member(fabrication, "-filled-vias.csv"))
    pos = csv_rows(member(assembly, "-pos.csv"))
    switches = [fp for fp in board.GetFootprints() if re.fullmatch(r"SW\d+", fp.GetReference()) and not fp.IsDNP()]
    values = {"fill_count": len(filled), "front_count": len(pos), "switch_count": len(switches)}
    for package, name in ((fabrication, "Fabrication-notes.txt"), (assembly, "Assembly-notes.txt")):
        text = (source_dir / name).read_text(encoding="utf-8").format(**values)
        need(package.read(name).decode() == text, f"The ordered {name} differs from the source or population counts")

    for switch in switches:
        pattern = Counter((pad.GetNumber(), pad.GetAttribute(), pad.GetDrillSize().x, pad.GetDrillSize().y)
                          for pad in switch.Pads())
        need(pattern == Counter([("", pcb.PAD_ATTRIB_NPTH, 5000000, 5000000),
                                 ("1", pcb.PAD_ATTRIB_PTH, 1200000, 1200000),
                                 ("2", pcb.PAD_ATTRIB_PTH, 1200000, 1200000)]),
             f"Direct-solder switch terminal/locating holes disagree with fabrication order at {switch.GetReference()}")
    for ref, cc in (("R1", "CC1"), ("R2", "CC2")):
        resistor = board.FindFootprintByReference(ref)
        need({p.GetNetname() for p in resistor.Pads()} == {cc, "GND"} and resistor.GetValue() == "5.1 kΩ",
             f"USB sink termination at {ref}")
    return {"text_templates_match": True, "usb_pinout_drawing_sha256": sha256(pinout_pdf).hexdigest(),
            "usb_soldering_drawing_sha256": sha256(work_drawing).hexdigest(),
            "direct_solder_switches": len(switches), "open_switch_plated_lead_holes": 2 * len(switches),
            "unplated_switch_locating_holes": len(switches), **usb_footprint(board, fabrication), "independent_cc_pulldowns_ohm": 5100}


def insulation(package, manifest, directory, board_hash):
    """Bind the two cutting patterns to the checked film geometry for this very board."""
    import ezdxf
    from ezdxf import units
    from ezdxf.path import make_path

    report = json.loads((directory / "insulation-check.json").read_bytes())
    need(report["status"] == "pass" and report["board_sha256"] == board_hash,
         "Insulating film inspection failed or is from a different board")
    patterns = {}
    for face, side in (("Top", "front"), ("Bottom", "back")):
        name = f"Atelier65-insulation-{side}.dxf"
        data = package.read(name)
        digest = sha256(data).hexdigest()
        need(data == (directory / name).read_bytes() and manifest["insulation_patterns_sha256"][name] == digest
             and report["sides"][face]["dxf_sha256"] == digest, f"Wrong {face} insulation cutting pattern")
        document = ezdxf.read(io.StringIO(data.decode("utf-8-sig")))
        curves = list(document.modelspace().query('*[layer=="CUT"]'))
        need(document.units == units.MM and curves, f"Missing metric cutting contours for {face}")
        paths = []
        for curve in curves:
            need(curve.dxftype() in {"LWPOLYLINE", "LINE", "CIRCLE", "ARC"},
                 f"Unexpected {curve.dxftype()} on the {face} film cutting layer")
            path = make_path(curve)
            coords = [(round(v.x, 7), round(v.y, 7)) for v in path.flattening(.001)]
            paths.append(LineString(coords))
        loops, cuts, dangles, invalid = polygonize_full(paths)
        row = report["sides"][face]
        need(loops.geoms and all(v.is_empty for v in (cuts, dangles, invalid)),
             f"Open or invalid insulation toolpath on {face}")
        sheet = max(loops.geoms, key=lambda v: v.area)
        # Nested cut contours enclose scrap. The largest polygon has their whole
        # outlines as holes even when native arcs were split into separate paths.
        need(len(sheet.interiors) == row["holes"] and len(loops.geoms) == row["holes"] + 1,
             f"{face} film contour count differs from its inspection")
        need(abs(sheet.area - row["reopened_cut_area_mm2"]) <= .001 * sheet.length,
             f"{face} film area differs from its inspected shape")
        normal = -1 if face == "Top" else 1
        need(row["adhesive_normal_in_assembly_z"] == normal
             and report["permanent_thickness_with_adhesive_mm"] == .10,
             f"Wrong adhesive face or permanent laminate thickness on {face}")
        patterns[face] = {"dxf": name, "sha256": digest, "closed_cut_contours": len(loops.geoms),
                          "cut_area_mm2": round(sheet.area, 3), "adhesive_normal_in_assembly_z": normal}
    need(patterns["Top"]["sha256"] != patterns["Bottom"]["sha256"], "Front and back use the same film cutting file")
    return {"drawing_view": "case XY as viewed from the component side", "adhesive_toward_pcb": True,
            "total_thickness_including_adhesive_nominal_mm": .100, "sides": patterns}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", type=Path, default=ROOT / "PCB/Atelier65-F446-1k.kicad_pcb")
    parser.add_argument("--fab", type=Path, default=ROOT / "FAB")
    parser.add_argument("--pin-map", type=Path, help="Declared switch assignments (default: beside the board)")
    parser.add_argument("--schematic", type=Path, help="Native schematic (default: beside the board)")
    parser.add_argument("--sources", type=Path, help="Production notes and purchasing.csv")
    parser.add_argument("--firmware", type=Path, default=ROOT / "FIRMWARE/Atelier65-F446-1k-Backlight.bin")
    parser.add_argument("--insulation-dir", type=Path, default=ROOT / "MECHANICAL/review")
    parser.add_argument("--usb-pinout", type=Path, default=ROOT / "MECHANICAL/review/Atelier65-USB-pinout.pdf")
    parser.add_argument("--usb-soldering", type=Path, default=ROOT / "MECHANICAL/review/Atelier65-USB-soldering.pdf")
    parser.add_argument("--kicad-cli", default="kicad-cli")
    parser.add_argument("--output", type=Path, default=ROOT / "FAB/release-check.json")
    args = parser.parse_args()
    board = pcb.LoadBoard(str(args.board))
    fab_path = args.fab / "Atelier65-PCB-fabrication.zip"
    asm_path = args.fab / "Atelier65-PCB-assembly.zip"
    source_dir = args.sources or (args.fab / "sources" if (args.fab / "sources").is_dir() else ROOT / "FAB/sources")
    source = source_dir / "purchasing.csv"
    key_map = args.pin_map or args.board.with_name("key-pin-map.csv")
    manifest = json.loads((args.fab / "verification.json").read_bytes())
    digests = {p.name: sha256(p.read_bytes()).hexdigest() for p in (args.board, fab_path, asm_path, args.firmware, source)}
    report = {"inputs_sha256": digests, "kicad": pcb.Version(), "checks": {}, "errors": {}, "open_items": []}

    def check(name, func, *params):
        try:
            report["checks"][name] = func(*params)
        except (ValueError, KeyError, IndexError, TypeError, subprocess.CalledProcessError) as exc:
            report["errors"][name] = str(exc)

    def check_manifest(package):
        for path in (fab_path, asm_path):
            need(digests[path.name] == manifest["archives"][path.name], f"{path.name} differs from manifest")
        need(manifest["usb_pinout_sha256"] == sha256(package.read("Atelier65-USB-pinout.pdf")).hexdigest(),
             "J1 contact drawing differs from package manifest")
        need(manifest["pcb_sha256"] == digests[args.board.name], "Board differs from package manifest")
        need(manifest["firmware_sha256"] == digests[args.firmware.name] == sha256(member(package, ".bin")).hexdigest(),
             "Flash image differs from repository or order manifest")
        return {"source_board_and_archives_match": True, "packaged_flash_image_matches": True}

    with ZipFile(fab_path) as fab, ZipFile(asm_path) as asm:
        def check_population():
            refs = switch_population(board, key_map)
            need(manifest["switch_references"] == refs and manifest["leaded_switches"] == len(refs)
                 and manifest["key_pin_map_sha256"] == sha256(key_map.read_bytes()).hexdigest(), "Wrong key population in manifest")
            actual = nc_order(fab.read(NC_FILE))
            expected = schematic_nc(args.kicad_cli, args.schematic or args.board.with_suffix(".kicad_sch"))
            need(actual == expected and len(actual) == manifest["declared_no_connects"],
                 "Fabrication NC declarations differ from the native schematic")
            return {"switch_references": refs, "switch_count": len(refs), "schematic_no_connects": len(actual)}

        check("manifest", check_manifest, asm)
        check("insulation_patterns", insulation, asm, manifest, args.insulation_dir, digests[args.board.name])
        check("declared_population", check_population)
        check("gerber_and_outline", plots, args, board, fab, asm)
        check("excellon", drills, board, fab)
        ipc_data = member(fab, ".d356").decode()
        check("ipc_d356", ipc, board, ipc_data, nc_order(fab.read(NC_FILE)))
        check("cam_connectivity", connectivity, fab, ipc_data)
        check("selective_fill", fill, board, fab)
        check("metal_seats", mounting_seats, board, {k: member(fab, v) for k, v in SEAT_LAYERS.items()})
        check("stencil", inspect_stencil, board, member(asm, ".gtp"), member(fab, ".gtl"), member(fab, ".gts"),
              {row["Ref"] for row in csv_rows(member(asm, "-pos.csv"))}, asm.read("Assembly-notes.txt").decode())
        check("assembly", assembly_data, board, asm, source)
        check("order_instructions", package_notes, board, fab, asm, source.parent, args.usb_soldering, args.usb_pinout)
    assembly = report["checks"].get("assembly", {})
    if assembly.get("designators_without_fixed_mpn_or_manufacturer"):
        report["open_items"].append("PCB BOM contains parts specified by value and package without a named manufacturer/MPN.")
    if assembly.get("probe_label_net_mismatches"):
        report["open_items"].append("Board test-point labels differ from their electrical net names; reconcile fixture instructions.")
    report["file_comparison_passed"] = not report["errors"]
    report["scope"] = "Digital PCBA release comparison. Vendor process capability, physical first article and complete keyboard procurement are separate."
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(args.output), "errors": report["errors"], "open_items": report["open_items"]}, ensure_ascii=False))
    return int(bool(report["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
