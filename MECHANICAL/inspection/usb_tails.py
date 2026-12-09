"""Trace each physical TCR31-16121602-01 conductor from the mating face to its KiCad land."""

import cadquery as cq
import pcbnew

import hardware_design as design
from ..model.step import exact_bounds
from .geometry import require, volume


# KRCONN TCR31-16121602-01 Rev. B, front view. A1 is upper left and B12
# lower left to an observer facing the port (looking along assembly -Y).
# The page's horizontal right direction is therefore the keyboard's -X.
# Column positions and USB 2.0 pin numbers follow the Type-C 0.50 mm grid.
TOP = ((2.75,"A1"), (1.25,"A4"), (.75,"A5"), (.25,"A6"),
       (-.25,"A7"), (-.75,"A8"), (-1.25,"A9"), (-2.75,"A12"))
BOTTOM = ((2.75,"B12"), (1.25,"B9"), (.75,"B8"), (.25,"B7"),
          (-.25,"B6"), (-.75,"B5"), (-1.25,"B4"), (-2.75,"B1"))
SHARED = {"A1":"A1_B12","B12":"A1_B12","A4":"A4_B9","B9":"A4_B9",
          "A9":"A9_B4","B4":"A9_B4","A12":"A12_B1","B1":"A12_B1"}
NET = {"A1_B12":"GND", "A12_B1":"GND", "A4_B9":"VBUS", "A9_B4":"VBUS",
       "A5":"CC1", "B5":"CC2", "A6":"PORT_DP", "B6":"PORT_DP",
       "A7":"PORT_DN", "B7":"PORT_DN",
       "A8":"unconnected-(J1-SBU1-PadA8)", "B8":"unconnected-(J1-SBU2-PadB8)"}


# Component-side factory footprint, rotated into case coordinates (-X to +X).
LAND_ORDER = ("A12_B1", "A9_B4", "B5", "B6", "B7", "B8",
              "A8", "A7", "A6", "A5", "A4_B9", "A1_B12")


def solder_lands(board_path, contacts, tongue):
    board = pcbnew.LoadBoard(str(board_path))
    footprint = board.FindFootprintByReference("J1")
    # Both long and short mating contacts appear 1.25 mm behind the stock tongue tip.
    tongue_tip_y = exact_bounds(tongue).ymax
    sample_y = tongue_tip_y - 1.25
    z = design.BOARD_TOP_Z + design.USB.mount_standoff
    thickness = .03
    lands = {}
    for pad in footprint.Pads():
        if pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD or pad.GetNumber() not in NET:
            continue
        polygon = pad.GetEffectivePolygon(pcbnew.F_Cu)
        require(pad.IsOnLayer(pcbnew.F_Cu) and polygon.OutlineCount() == 1 and polygon.HoleCount(0) == 0,
                f"Invalid front copper for J1 pad {pad.GetNumber()}")
        chain = polygon.COutline(0)
        xy = [design.pcb_to_case(pcbnew.ToMM(v.x), pcbnew.ToMM(v.y))
              for v in (chain.CPoint(i) for i in range(chain.PointCount()))]
        witness = cq.Workplane("XY", origin=(0,0,z)).polyline(xy).close().extrude(thickness).val()
        lands[pad.GetNumber()] = (witness,pad.GetNetname())
    require(set(lands) == set(NET), "The half-shell receptacle requires exactly twelve front copper lands")
    ordered = sorted(lands, key=lambda name: lands[name][0].Center().x)
    require(tuple(ordered) == LAND_ORDER, "Front copper order differs from the KRCONN footprint")
    traces = {}
    for conductor in contacts.Solids():
        section = (cq.Workplane("XZ", origin=(0, sample_y, 0))
                   .newObject([conductor]).section().val())
        require(len(section.Faces()) == 1, "A USB conductor must cross the mating station once")
        centre = section.BoundingBox().center
        dx, dz = centre.x-design.USB.x, centre.z-design.USB.center_z
        require(abs(dz) > .1, "The KRCONN tongue face is ambiguous")
        column, pin = min(TOP if dz > 0 else BOTTOM, key=lambda position: abs(position[0]-dx))
        require(abs(dx-column) < .025 and pin not in traces, f"Ambiguous KRCONN mating contact {pin}")
        expected = SHARED.get(pin, pin)
        bb = conductor.BoundingBox()
        hits = {}
        for name, (witness, net) in lands.items():
            land = witness.BoundingBox()
            if land.xmax < bb.xmin or land.xmin > bb.xmax:
                continue
            overlap = volume(conductor.intersect(witness))
            if overlap > 1e-7:
                hits[name] = overlap/thickness
        require(set(hits) == {expected} and lands[expected][1] == NET[expected],
                f"{pin} must connect to {expected} ({NET[expected]}), found {list(hits)}")
        traces[pin] = {"land": expected, "net": NET[expected],
                       "mating_contact_xz_offset_mm": [round(dx,6), round(dz,6)],
                       "mean_area_on_land_mm2": round(hits[expected],6)}
    require(set(traces) == {p for _,p in TOP+BOTTOM}, "Missing copper conductor in assembled connector STEP")
    return {"drawing": "KRCONN TCR31-16121602-01, Rev. B, mating-end view and component-side PCB layout",
            "mating_section_behind_tongue_tip_mm": round(tongue_tip_y-sample_y,6),
            "mating_section_y_mm": round(sample_y,6), "projected_land_witness_height_mm": thickness,
            "witness_bottom_above_front_copper_mm": design.USB.mount_standoff,
            "contact_count": len(traces), "land_count": len(lands),
            "interpretation": "Each continuous conductor crosses its specified tongue face and the copper land's projection at the solder-tail datum. Area is overlap volume divided by witness height. The SMT seating plane is coplanar with front copper. Actual solder wetting requires first-article inspection.",
            "land_order_along_positive_case_x": ordered, "pins": dict(sorted(traces.items()))}
