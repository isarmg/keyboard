"""Check the USB13-specific YWF solder lands, four anchor slots and two round guide holes."""
import csv
from io import StringIO
from math import isclose

import pcbnew as pcb
from gerbonara import GerberFile
from gerbonara.graphic_objects import Flash
from gerbonara.utils import MM
from shapely.geometry import Point

from cam_connectivity import CHORD_ERROR, holes, image, paint, polygon
from inspect_cam import need


def inspect(board, fabrication, assembly, member):
    socket = board.FindFootprintByReference("J1")
    need(socket.GetValue() == "PTCFW-H22A-132" and socket.GetFieldText("LCSC") == "C55338454",
         "USB13 socket and purchasing identity do not match")
    table = list(csv.DictReader(StringIO(assembly.read("YWF-PTCFW-H22A-132-pinout.csv").decode("utf-8-sig"))))
    lands = sorted((p for p in socket.Pads() if p.GetAttribute() == pcb.PAD_ATTRIB_SMD),
                   key=lambda p: p.GetPosition().x, reverse=True)
    need(len(lands) == len(table) == 12 and sum(len(r["contacts"].split("/")) for r in table) == 16,
         "YWF must have sixteen solder tails on twelve electrical lands")
    for pad, row in zip(lands, table, strict=True):
        name = pad.GetNetname()
        need(pad.GetNumber() == row["kicad_pad"] and
             row["board_connection"] == ("NC" if name.startswith("unconnected-(") else name)
             and all(pad.IsOnLayer(l) for l in (pcb.F_Cu, pcb.F_Mask, pcb.F_Paste))
             and not pad.IsOnLayer(pcb.B_Cu), f"Wrong land, net or face: {row['reference_pad']}")
    sites = {"SH1":(129.85,10,.55,1.90), "SH2":(141.15,10,.55,1.90),
             "SH3":(130.15,8.075,.50,1.55), "SH4":(140.85,8.075,.50,1.55),
             "P1":(131.40,10.30,.50,.50), "P2":(139.60,10.30,.50,.50)}
    bores = holes(fabrication)
    edge = image(member(fabrication, ".gm1"))
    faces = {face: GerberFile.from_string(member(fabrication, ext).decode())
             for face, ext in (("F.Cu",".gtl"), ("B.Cu",".gbl"))}
    out = {}
    for label, (x,y,diameter,length) in sites.items():
        guide = label.startswith("P")
        pin = "" if guide else label
        pad, = [p for p in socket.Pads() if p.GetNumber() == pin and
                tuple(p.GetPosition()) == (round(x*1e6), round(y*1e6))]
        size = pad.GetDrillSize()
        need(sorted((size.x,size.y)) == [round(diameter*1e6),round(length*1e6)] and
             pad.GetAttribute() == pcb.PAD_ATTRIB_PTH and pad.GetNetname() == ("" if guide else "GND"),
             f"Incorrect {label} plating, hole size or net")
        bore, = [area for site, area, layers, plated in bores if plated and tuple(layers) == (1,2,3,4)
                 and site.distance(Point(x,-y)) <= .001]
        rings = {}
        for face, plot in faces.items():
            flash, = [obj for obj in plot.objects if isinstance(obj,Flash) and
                      obj.attrs.get(".P") == ("J1",pin) and
                      isclose(obj.unit.convert_to(MM,obj.x),x,abs_tol=.001) and
                      isclose(obj.unit.convert_to(MM,obj.y),-y,abs_tol=.001)]
            copper = paint((p.polarity_dark, polygon(p)) for p in flash.to_primitives(MM))
            need(copper.covers(bore), f"{face} copper does not surround {label}")
            rings[face] = round(min(bore.distance(copper.boundary), bore.distance(edge)) - 2*CHORD_ERROR, 5)
            need(rings[face] > 0, f"{face} copper breakout at {label}")
            if guide:
                bounds = copper.bounds
                need(abs(bounds[2]-bounds[0]-.8) < .001 and abs(bounds[3]-bounds[1]-.8) < .001,
                     f"Expected Ø0.80 copper land around the floating guide {label} on {face}")
        out[label] = {"coordinate_mm": [x,y], "finished_nominal_mm": [diameter,length],
                      "geometry_lower_bound_for_nominal_ring_mm": rings}
        if guide:
            out[label]["nominal_copper_diameter_mm"] = .8
            out[label]["nominal_radius_difference_mm"] = .15
    return {"socket": socket.GetValue(), "solder_tails": 16, "top_lands": 12,
            "two_isolated_guides_and_four_plated_anchors": out, "physical_first_article": "pending"}
