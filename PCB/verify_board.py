"""Verify the F446 board against the source mechanics and its firmware pin map."""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import re

import pcbnew as k


HERE = Path(__file__).resolve().parent
SOURCE = (
    HERE.parent.parent
    / "Atelier65-USB-C-Grid190-iOSG4-68-Kailh-149-M2-CNC-USB-Z6-Grouped"
    / "PCB"
    / "Atelier65-Matrix.kicad_pcb"
)
TRIM_START = (265_800_000, 85_500_000)
TRIM_END = (265_800_000, 90_500_000)
TRIM_ORIGINAL_PEAK_X = 266_200_000


def check(condition, description):
    if not condition:
        raise ValueError(description)


def xy(position):
    return position.x, position.y


def outline(board):
    geometry = []
    for drawing in board.GetDrawings():
        if drawing.GetLayer() != k.Edge_Cuts:
            continue
        ends = sorted((xy(drawing.GetStart()), xy(drawing.GetEnd())))
        mid = xy(drawing.GetArcMid()) if drawing.GetShape() == k.SHAPE_T_ARC else None
        geometry.append((int(drawing.GetShape()), *ends, mid))
    return Counter(geometry)


def trim_segment(shape, start, end):
    return shape == int(k.SHAPE_T_SEGMENT) and all(
        TRIM_START[0] <= x <= TRIM_ORIGINAL_PEAK_X and TRIM_START[1] <= y <= TRIM_END[1]
        for x, y in (start, end)
    )


def trimmed_outline(source):
    original = outline(source)
    removed = Counter({edge: count for edge, count in original.items()
                       if trim_segment(*edge[:3])})
    check(removed.total() == 21, "Unexpected original right-edge protrusion")
    visits = Counter(point for (_, start, end, _), copies in removed.items()
                     for point in (start, end) for _ in range(copies))
    check({point for point, count in visits.items() if count == 1} == {TRIM_START, TRIM_END}
          and all(count in (1, 2) for count in visits.values())
          and max(point[0] for point in visits) == TRIM_ORIGINAL_PEAK_X,
          "Original right-edge protrusion endpoints differ")
    straight = (int(k.SHAPE_T_SEGMENT), TRIM_START, TRIM_END, None)
    return original - removed + Counter({straight: 1})


def port_outline(left, right, rear):
    """Two rear-edge lines and the R0.50 corners of the connector opening."""
    def point(x, y):
        return (round(x * 1_000_000), round(y * 1_000_000))
    def item(a, b, mid=None):
        kind = k.SHAPE_T_ARC if mid else k.SHAPE_T_SEGMENT
        return (int(kind), *sorted((a,b)), mid)
    y = rear - 0.50
    d = 0.50 - 0.50 / math.sqrt(2)
    return Counter([
        item((8_311_621, 5_200_000), point(left, 5.20)),
        item(point(left,5.20),point(left,y)),
        item(point(left,y), point(left+.50,rear), point(left+d,rear-d)),
        item(point(left+.50,rear),point(right-.50,rear)),
        item(point(right-.50,rear),point(right,y),point(right-d,rear-d)),
        item(point(right,y),point(right,5.20)),
        item(point(right,5.20),(262_688_379,5_200_000)),
    ])


def check_port(footprint, parts):
    check(footprint.GetValue() == "HK-TYCF-J7C-0165B", "Wrong edge receptacle")
    check(xy(footprint.GetPosition()) == (135_500_000, 1_500_000)
          and footprint.GetOrientationDegrees() == 0, "Wrong USB mating-face datum")
    contacts = pads_of(footprint)
    dual = {"A12_B1":(-2.73,"GND"), "A9_B4":(-1.82,"VBUS"),
            "A6_B6":(0,"PORT_DP"), "A4_B9":(1.82,"VBUS"), "A1_B12":(2.73,"GND"),
            "SH1":(-4.33,"GND"), "SH2":(4.33,"GND")}
    single = {"A7":(-.91,k.F_Cu,"PORT_DN"), "A5":(.91,k.F_Cu,"CC1"),
              "B5":(-.91,k.B_Cu,"CC2"), "B7":(.91,k.B_Cu,"PORT_DN")}
    check(set(contacts) == set(dual) | set(single), "USB contact count or names differ")
    for num, (dx, net) in dual.items():
        pad = contacts[num]
        check(pad.GetNetname()==net and xy(pad.GetPosition())==(round((135.5+dx)*1_000_000),k.FromMM(11.45))
              and xy(pad.GetDrillSize())==(200_000,200_000)
              and all(pad.IsOnLayer(layer) for layer in [k.F_Cu,k.B_Cu]), f"Shared land {num} differs")
    for num, (dx, layer, net) in single.items():
        pad = contacts[num]
        check(pad.GetNetname()==net and xy(pad.GetPosition())==(round((135.5+dx)*1_000_000),k.FromMM(11.59))
              and not pad.GetDrillSize().x and pad.IsOnLayer(layer)
              and not pad.IsOnLayer(k.B_Cu if layer==k.F_Cu else k.F_Cu), f"Single-sided USB land {num} differs")
    for ref, cc in [("R1","CC1"),("R2","CC2")]:
        check(parts[ref].GetValue().lower().replace(" ", "").removesuffix("ω") in ("5.1k", "5k1")
              and {p.GetNetname() for p in parts[ref].Pads()} == {cc,"GND"}, f"Missing separate Rd on {cc}")
    esd=pads_of(parts["U4"])
    check(all(esd[n].GetNetname()==target for n,target in
              {"6":"PORT_DP","4":"PORT_DN","1":"USB_DP","3":"USB_DN"}.items()), "USB ESD data mapping")



def pads_of(footprint):
    return {pad.GetNumber(): pad for pad in footprint.Pads() if pad.GetNumber()}


def drilling(footprint):
    drilled = []
    for pad in footprint.Pads():
        drill = xy(pad.GetDrillSize())
        if any(drill):
            drilled.append((pad.GetNumber(), xy(pad.GetPosition()), drill))
    return sorted(drilled)


def inner_ground_areas(board, switches):
    centers = [switch.GetPosition() for switch in switches]
    areas = {}
    for layer in (k.In1_Cu, k.In2_Cu):
        name = board.GetLayerName(layer)
        fills = [zone.GetFilledPolysList(layer) for zone in board.Zones()
                 if not zone.GetIsRuleArea() and zone.GetNetname() == "GND"
                 and zone.IsOnLayer(layer) and zone.IsFilled()]
        check(any(fill.OutlineCount() and all(fill.BBox().Contains(p) for p in centers)
                  for fill in fills), f"{name} has no filled GND zone spanning the switch array")
        areas[name] = round(sum(fill.Area() for fill in fills) / k.FromMM(1)**2, 3)
    return areas


def audit(board_path, pin_map_path, source_path, placement_path=None, *, source_is_checkpoint=False):
    board = k.LoadBoard(str(board_path))
    source = k.LoadBoard(str(source_path))
    check(board.GetCopperLayerCount() == 4, "Expected four copper layers")
    check(board.GetDesignSettings().GetBoardThickness() == k.FromMM(0.80), "Expected 0.80 mm board")
    reference_outline = outline(source) if source_is_checkpoint else trimmed_outline(source)
    old_port = port_outline(130.88,140.12,11.35)
    new_port = port_outline(130.52, 140.48, 10.40)
    check(old_port <= reference_outline, "Unexpected reference USB port")
    reference_outline = reference_outline - old_port + new_port
    check(outline(board) == reference_outline, "Edge.Cuts differ from the validated mechanical outline")
    footprints = {fp.GetReference(): fp for fp in board.GetFootprints()}
    check_port(footprints["J1"], footprints)
    c2 = footprints["C2"]
    check(c2.GetFPID().GetLibItemName() == "C_0603_1608Metric"
          and c2.GetFieldText("MPN") == "GRM188Z71A475KE15D"
          and c2.GetValue() == "4.7 µF", "Incorrect low-profile capacitor beneath SW21")
    backside_footprints = sorted(ref for ref, fp in footprints.items() if fp.GetLayer() == k.B_Cu)
    check(not backside_footprints, f"Backside component placements: {', '.join(backside_footprints)}")
    source_footprints = {fp.GetReference(): fp for fp in source.GetFootprints()}
    for ref, original in source_footprints.items():
        keep = re.fullmatch(r"SW\d+", ref) or any(
            pad.GetAttribute() == k.PAD_ATTRIB_NPTH and pad.GetDrillSize().x > 0
            for pad in original.Pads()
        )
        if keep:
            check(ref in footprints, f"{ref} is missing")
            current = footprints[ref]
            check(xy(current.GetPosition()) == xy(original.GetPosition()), f"{ref} moved")
            check(drilling(current) == drilling(original), f"{ref} drill pattern changed")

    switch_refs = {ref for ref in footprints if re.fullmatch(r"SW\d+", ref)}
    expected_refs = {f"SW{i}" for i in range(1, 69)}
    check(switch_refs == expected_refs, "Expected exactly SW1 to SW68")
    check(not any(re.fullmatch(r"D(?:[1-9]|[1-5]\d|6[0-8])", ref) for ref in footprints),
          "An original switch diode reference is still on the board")
    controller = footprints.get("U1")
    check(controller is not None and "STM32F446" in controller.GetValue(), "Unexpected controller")
    balls = pads_of(controller)
    by_net = defaultdict(set)
    for ref, footprint in footprints.items():
        for pad in footprint.Pads():
            if pad.GetNetname():
                by_net[pad.GetNetname()].add((ref, pad.GetNumber()))

    with pin_map_path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    check(len(rows) == 68 and {row["switch"] for row in rows} == expected_refs, "Incomplete switch map")
    for column in ("gpio", "ball", "net"):
        check(len({row[column] for row in rows}) == 68, f"Duplicate {column} in switch map")
    for row in rows:
        ref, net, ball = row["switch"], row["net"], row["ball"]
        check(balls[ball].GetNetname() == net, f"U1 {ball} does not match {ref}")
        pads = pads_of(footprints[ref])
        check(pads[row["signal_pad"]].GetNetname() == net, f"{ref} signal net differs")
        check(pads[row["ground_pad"]].GetNetname() == "GND", f"{ref} ground net differs")
        check(by_net[net] == {("U1", ball), (ref, row["signal_pad"])}, f"{net} is not point to point")
    check(balls["C12"].GetNetname() != balls["B12"].GetNetname(), "USB data nets are shorted in the netlist")
    check(all(balls[ball].GetNetname() for ball in ("C12", "B12", "H7", "G9")), "Missing USB FS or VCAP nets")
    check(balls["B11"].GetNetname() == "BL_EN", "PC10 must control the backlight supply")
    check(balls["H3"].GetNetname() == "CAPS_LED", "PC2 must remain the Caps Lock output")
    driver = pads_of(footprints["U5"])
    for pin, expected in {"1": "VBUS", "2": "GND", "3": "BL_EN", "5": "LED_5V_SW", "6": "LED_5V_SW"}.items():
        check(driver[pin].GetNetname() == expected, f"U5 pin {pin} must connect to {expected}")
    check(not driver["4"].GetNetname(), "The load switch NC pin must remain unconnected")
    for ref, value, expected_nets in (
        ("C101", "1uF", {"VBUS", "GND"}),
        ("C102", "100nF", {"LED_5V_SW", "GND"}),
        ("R169", "2.2k", {"BL_EN", "GND"}),
    ):
        part = footprints[ref]
        check(part.GetValue() == value, f"{ref} value differs from the backlight supply design")
        check({p.GetNetname() for p in part.Pads()} == expected_nets, f"{ref} has unexpected nets")

    channels = set()
    for index in range(1, 69):
        led_ref, resistor_ref = f"LED{100+index}", f"R{100+index}"
        led = footprints[led_ref]
        led_pads = pads_of(led)
        resistor = pads_of(footprints[resistor_ref])
        check(led.GetValue() == "LTW-C191DS5", f"{led_ref} has the wrong emitter")
        check(footprints[resistor_ref].GetValue() == "2.7k", f"{resistor_ref} has the wrong current limit")
        anode = led_pads["2"].GetNetname()
        check(anode and anode not in channels, f"{led_ref} must have its own current-limiting branch")
        channels.add(anode)
        check(led_pads["1"].GetNetname() == "GND", f"{led_ref} cathode is not on GND")
        check({pad.GetNetname() for pad in resistor.values()} == {anode, "LED_5V_SW"},
              f"{resistor_ref} must supply its own LED through the switched rail")
        check(len(by_net[anode]) == 2, f"{anode} must terminate only at its LED and resistor")
        switch = footprints[f"SW{index}"]
        sx, sy = (k.ToMM(axis) for axis in xy(switch.GetPosition()))
        lx, ly = (k.ToMM(axis) for axis in xy(led.GetPosition()))
        angle = math.radians(switch.GetOrientationDegrees())
        radial = (lx - sx) * math.cos(angle) - (ly - sy) * math.sin(angle)
        lateral = (lx - sx) * math.sin(angle) + (ly - sy) * math.cos(angle)
        check(abs(radial - 4.93) <= 1.0 and abs(lateral) <= 1.75,
              f"{led_ref} is outside the expected footprint of SW{index}'s LED recess")

    if placement_path:
        with placement_path.open("w", encoding="utf-8", newline="") as stream:
            csv_writer = csv.writer(stream)
            csv_writer.writerow(("reference", "value", "footprint", "side", "kicad_x_mm",
                                 "kicad_y_mm", "kicad_angle_deg"))
            references = [ref for i in range(101, 169) for ref in (f"LED{i}", f"R{i}")]
            for ref in references + ["U5", "C101", "C102", "R169"]:
                part = footprints[ref]
                x, y = (k.ToMM(axis) for axis in xy(part.GetPosition()))
                csv_writer.writerow((ref, part.GetValue(), part.GetFPID().GetLibItemName(),
                                     "F", x, y, part.GetOrientationDegrees()))

    return {
        "pcb_sha256": hashlib.sha256(board_path.read_bytes()).hexdigest(),
        "source_pcb_sha256": hashlib.sha256(source_path.read_bytes()).hexdigest(),
        "reference_board": "trimmed checkpoint" if source_is_checkpoint else "original matrix PCB",
        "board_thickness_mm": k.ToMM(board.GetDesignSettings().GetBoardThickness()),
        "copper_layers": board.GetCopperLayerCount(),
        "inner_ground_pour_mm2": inner_ground_areas(board, (footprints[ref] for ref in switch_refs)),
        "routing_items": len(list(board.GetTracks())),
        "direct_switches": len(rows),
        "individual_backlight_emitters": len(channels),
        "edge_cuts_match_led166_trim_and_straddle_port": True,
        "switch_and_case_mount_drills_match_source": True,
        "j1": {"mpn":"HK-TYCF-J7C-0165B","electrical_lands":9,
               "metal_terminals":14,"rear_shell_mount_sites":2,
               "slot_width_mm":9.96,"nominal_each_side_mm":0.50,"nominal_root_gap_mm":0.30,
               "filled_plated_interconnects_in_dual_face_lands":7},
        "capacitor_beneath_sw21": {"reference": "C2", "mpn": str(c2.GetFieldText("MPN")),
                                  "footprint": str(c2.GetFPID().GetLibItemName()),
                                  "value": str(c2.GetValue())},
        "right_edge_trim": {"x_mm": 265.8, "y_mm": [85.5, 90.5], "removed_peak_mm": 0.4},
        "backside_footprints": len(backside_footprints),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", type=Path, default=HERE / "Atelier65-F446-1k.kicad_pcb")
    parser.add_argument("--pin-map", type=Path, default=HERE / "key-pin-map.csv")
    reference = parser.add_mutually_exclusive_group()
    reference.add_argument("--source", type=Path)
    reference.add_argument("--checkpoint", type=Path,
                           help="Previously trimmed PCB used to check the outline and fixed drills")
    parser.add_argument("--drc", type=Path)
    parser.add_argument("--backlight-placement", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    checkpoint = args.checkpoint
    if not checkpoint and not args.source and not SOURCE.exists():
        checkpoint = HERE.parent / "progress" / "second.kicad_pcb"
    result = audit(args.board, args.pin_map, checkpoint or args.source or SOURCE, args.backlight_placement,
                   source_is_checkpoint=checkpoint is not None)
    if args.drc:
        report = json.loads(args.drc.read_text(encoding="utf-8-sig"))
        result["drc_severities"] = dict(Counter(item["severity"] for item in report["violations"]))
        result["drc_unconnected"] = len(report["unconnected_items"])
    report = json.dumps(result, indent=2)
    if args.output:
        args.output.write_text(report + "\n", encoding="utf-8")
    print(report)
    return int(bool(result.get("drc_unconnected") or result.get("drc_severities", {}).get("error")))


if __name__ == "__main__":
    raise SystemExit(main())

