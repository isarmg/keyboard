"""Read the exposed YWF tongue contacts and solder tails independently of the native copper."""
import csv
from collections import Counter
from pathlib import Path

import cadquery as cq
import pcbnew
from shapely.geometry import Polygon, box

import hardware_design as design
from ..model.step import exact_bounds
from .geometry import near, require, section_at


# Case +X is at the left of the mating face, viewed looking into the keyboard.
TOP = ((2.75, "A1"), (1.25, "A4"), (.75, "A5"), (.25, "A6"),
       (-.25, "A7"), (-.75, "A8"), (-1.25, "A9"), (-2.75, "A12"))
BOTTOM = ((2.75, "B12"), (1.25, "B9"), (.75, "B8"), (.25, "B7"),
          (-.25, "B6"), (-.75, "B5"), (-1.25, "B4"), (-2.75, "B1"))
SHARED = {"A1": "A1_B12", "B12": "A1_B12", "A4": "A4_B9", "B9": "A4_B9",
          "A9": "A9_B4", "B4": "A9_B4", "A12": "A12_B1", "B1": "A12_B1"}
NET = {"A1_B12": "GND", "A12_B1": "GND", "A4_B9": "VBUS", "A9_B4": "VBUS",
       "A5": "CC1", "B5": "CC2", "A6": "PORT_DP", "B6": "PORT_DP",
       "A7": "PORT_DN", "B7": "PORT_DN",
       "A8": "unconnected-(J1-SBU1-PadA8)", "B8": "unconnected-(J1-SBU2-PadB8)"}

# PCB component side, port facing up, left to right. The customer's numbered
# view has its port facing down, so reference positions run from 12 to 1 here.
LAND_ORDER = ("A12_B1", "A9_B4", "A8", "B5", "A7", "B6",
              "A6", "B7", "B8", "A5", "A4_B9", "A1_B12")
TAIL_CENTRES = (-3.47, -3.07, -2.62, -2.22, -1.75, -1.25, -.75, -.25,
                 .25, .75, 1.25, 1.75, 2.22, 2.62, 3.07, 3.47)


def copper_lands(footprint):
    lands = {}
    for pad in footprint.Pads():
        if pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
            continue
        name = pad.GetNumber()
        require(name in NET and name not in lands and pad.IsOnLayer(pcbnew.F_Cu)
                and pad.GetNetname() == NET[name], f"Wrong or duplicate YWF signal land {name}")
        polygon = pad.GetEffectivePolygon(pcbnew.F_Cu)
        require(polygon.OutlineCount() == 1 and polygon.HoleCount(0) == 0, f"Invalid signal land {name}")
        chain = polygon.COutline(0)
        xy = [design.pcb_to_case(pcbnew.ToMM(vertex.x), pcbnew.ToMM(vertex.y))
              for vertex in (chain.CPoint(i) for i in range(chain.PointCount()))]
        lands[name] = Polygon(xy)
    require(set(lands) == set(NET), "Expected twelve signal lands on front copper")
    require(tuple(sorted(lands, key=lambda n: lands[n].centroid.x)) == LAND_ORDER,
            "Native signal-land order differs from the customer pinout")
    return lands


def customer_pinout(board_path):
    path = Path(board_path).parent / "YWF-PTCFW-H22A-132-pinout.csv"
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = sorted(csv.DictReader(stream), key=lambda r: int(r["reference_pad"]))
    require([int(row["reference_pad"]) for row in rows] == list(range(1, 13))
            and [row["kicad_pad"] for row in rows] == list(reversed(LAND_ORDER)),
            "Reference-pad table differs from the installed land order")
    for row in rows:
        name = row["kicad_pad"]
        contacts = row["contacts"].split("/")
        expected_net = NET[name]
        require(set(contacts) == set(name.split("_")) and row["board_connection"] ==
                ("NC" if expected_net.startswith("unconnected-") else expected_net),
                f"Customer mapping to board connection is inconsistent at {name}")
    return {row["kicad_pad"]: int(row["reference_pad"]) for row in rows}


def solder_lands(board_path, contacts, tongue):
    board = pcbnew.LoadBoard(str(board_path))
    lands = copper_lands(board.FindFootprintByReference("J1"))
    numbers = customer_pinout(board_path)
    tip_y = exact_bounds(tongue).ymax
    sample_y = tip_y - 1.25
    plane = design.BOARD_TOP_Z
    mating, tails = {}, []
    for part in contacts.Solids():
        bounds = exact_bounds(part)
        if bounds.ymin < sample_y < bounds.ymax:
            cut = cq.Workplane("XZ", origin=(0, sample_y, 0)).newObject([part]).section().val()
            shape = exact_bounds(cut)
            dx, dz = shape.center.x - design.USB.x, shape.center.z - design.USB.center_z
            row = TOP if dz > 0 else BOTTOM
            x, pin = min(row, key=lambda column: abs(column[0] - dx))
            require(len(cut.Faces()) == 1 and abs(dx - x) < .025 and abs(dz) > .25
                    and pin not in mating and near(shape.xlen, .25), f"Invalid tongue contact {pin}")
            land = SHARED.get(pin, pin)
            mating[pin] = {"mating_contact_xz_offset_mm": [round(dx, 6), round(dz, 6)],
                           "reference_pad": numbers[land], "land": land, "net": NET[land]}
        else:
            require(near(bounds.zmin, plane) and near(tip_y - bounds.ymin, 7.29),
                    "A solder tail does not seat on the specified plane or terminate at its factory station")
            faces = section_at(part, plane + .005).Faces()
            require(len(faces) == 1 and not faces[0].innerWires(), "Invalid conductor near the solder plane")
            foot = Polygon([(p.x, p.y) for p in faces[0].outerWire().sample(.0001)[0]])
            hits = [(land, poly.intersection(foot)) for land, poly in lands.items() if poly.intersects(foot)]
            require(len(hits) == 1, "A physical solder tail must overlap a single native land")
            land, overlap = hits[0]
            lx, ly, rx, uy = overlap.bounds
            width = foot.bounds[2] - foot.bounds[0]
            require(near(rx - lx, width) and near(uy - ly, .59) and near(overlap.area, width * .59),
                    f"Unexpected exposed tail overlap at {land}")
            # Incoming/assembly screening limits for this board. Inspect actual
            # tail width/reach and edge registration; these are not vendor tolerances.
            min_width = .20 if width > .23 else .15
            cx = (foot.bounds[0] + foot.bounds[2]) / 2
            envelopes = [box(cx + dx - min_width/2, bounds.ymin + .15 + dy,
                             cx + dx + min_width/2, foot.bounds[3] + dy)
                         for dx in (-.05, .05) for dy in (-.05, .05)]
            overlaps = [lands[land].intersection(e).bounds for e in envelopes]
            min_span = [min(r[i+2] - r[i] for r in overlaps) for i in (0, 1)]
            require(min_span[0] >= min_width - 1e-6 and min_span[1] >= .39 - 1e-6,
                    f"Screened tail on {land} falls short of the design overlap budget")
            tails.append({"center_x_mm": round(bounds.center.x - design.USB.x, 5),
                          "reference_pad": numbers[land], "land": land, "net": NET[land],
                          "width_mm": round(width, 5), "tip_to_tail_end_mm": round(tip_y - bounds.ymin, 5),
                          "bottom_above_front_copper_mm": round(bounds.zmin - plane, 5),
                          "nominal_contact_overlap_xy_mm": [round(rx - lx, 5), round(uy - ly, 5)],
                          "projected_wettable_area_on_land_mm2": round(overlap.area, 6),
                          "overlap_at_incoming_and_placement_limits_xy_mm": [round(s, 5) for s in min_span]})
    tails.sort(key=lambda row: row["center_x_mm"])
    require(set(mating) == {pin for _, pin in TOP + BOTTOM}
            and len(tails) == 16 and all(near(t["center_x_mm"], x) for t, x in zip(tails, TAIL_CENTRES)),
            "Incomplete or displaced 16 mating contacts / 16 solder tails")
    require(Counter(t["land"] for t in tails) == Counter(r["land"] for r in mating.values()),
            "Native lands must receive two tails at each common land and one at each isolated land")
    return {"contact_count": len(mating), "tail_count": len(tails), "land_count": len(lands),
            "drawing": "YUWENFA P-TCF-200 A0, sheets 1 and 2; customer 12-position assignment",
            "land_order_along_positive_case_x": list(LAND_ORDER),
            "mating_section_behind_tongue_tip_mm": 1.25, "mating_section_y_mm": round(sample_y, 5),
            "mating_contacts": dict(sorted(mating.items())), "solder_tails": tails,
            "concealed_conductor_continuity_verified": False,
            "incoming_tail_screen_mm": {"minimum_narrow_land_tail_width": .20,
                "minimum_individual_tail_width_on_shared_land": .15, "minimum_reach_from_tongue_tip": 7.14,
                "maximum_relative_placement_error_per_axis": .05},
            "interpretation": "Measured exposed ends and native land overlap. Contact-to-land assignments follow the customer pinout. Test each mating contact to the assigned land on a production sample; two tails share each of the four wide lands."}
