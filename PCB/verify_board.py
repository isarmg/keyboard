"""Check the manufactured keyboard interface, channel wiring, firmware map and dated DRC evidence."""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

import pcbnew as k

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import hardware_design as design
from PCB.controller_circuit import check_controller_balls, check_controller_support, no_connect_name

FIRMWARE = HERE.parent / "FIRMWARE" / "atelier65_f446_1k_backlight" / "keyboard.json"
LAYERS = (k.F_Cu, k.In1_Cu, k.In2_Cu, k.B_Cu)


def check(condition, description):
    if not condition:
        raise ValueError(description)


def xy(position):
    return position.x, position.y


def mm_point(x, y):
    return round(x * 1_000_000), round(y * 1_000_000)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def outline(board):
    edges = Counter()
    for drawing in board.GetDrawings():
        if drawing.GetLayer() == k.Edge_Cuts:
            shape = drawing.GetShape()
            check(shape in (k.SHAPE_T_SEGMENT, k.SHAPE_T_ARC), "Unexpected PCB profile primitive")
            ends = sorted((xy(drawing.GetStart()), xy(drawing.GetEnd())))
            mid = xy(drawing.GetArcMid()) if shape == k.SHAPE_T_ARC else None
            edges[(int(shape), *ends, mid)] += 1
    return edges


def has_straight_edge(edges, axis, fixed, first, last):
    """A straight edge may be split into any number of abutting KiCad segments."""
    intervals = []
    for (kind, a, b, _), count in edges.items():
        if kind == k.SHAPE_T_SEGMENT and a[axis] == b[axis] == round(fixed * 1_000_000):
            intervals.append(sorted((a[1-axis], b[1-axis])))
    end = round(first * 1_000_000)
    for low, high in sorted(intervals):
        if low <= end + 3 and high >= end:
            end = high
    return end >= round(last * 1_000_000) - 3


def profile(board):
    polygon = k.SHAPE_POLY_SET()
    check(board.GetBoardPolygonOutlines(polygon, False), "Open or invalid Edge.Cuts")
    check(polygon.OutlineCount() == 1 and polygon.HoleCount(0) == 0
          and not polygon.IsSelfIntersecting(), "Expected one simple outer PCB contour")
    bounds = polygon.BBox()
    check(math.dist((bounds.GetLeft(), bounds.GetTop()), mm_point(5.20, 5.20)) <= 3
          and math.dist((bounds.GetRight(), bounds.GetBottom()), mm_point(265.80, 94.40)) <= 3,
          "Board extents disagree with the case")
    edges = outline(board)
    usb = design.USB
    left, right = usb.x-usb.slot_width/2, usb.x+usb.slot_width/2
    # The case/PCB XY reflection is its own inverse.
    _, rear = design.pcb_to_case(usb.x, usb.slot_root_y)
    _, edge = design.pcb_to_case(usb.x, usb.board_edge_y)
    radius = usb.neck_radius
    support_half = usb.mouth_width / 2 + usb.stake_side_clearance
    for x in (5.20, 265.80):
        check(has_straight_edge(edges, 0, x, 8.20, 91.40), "Side rail differs from the case")
    for y, lo, hi in ((edge, 8.32, left), (edge, right, 262.68), (94.40, 8.32, 262.68)):
        check(has_straight_edge(edges, 1, y, lo, hi), "Front or rear perimeter rail differs")

    # The two shoulders carry the forward shield slots. The full-width mouth
    # opens onto a narrower central notch, with a constant tool radius.
    front = usb.support_front_board_y
    wide = usb.front_relief_width / 2
    corners = [(usb.x - wide, edge), (usb.x - wide, front), (usb.x - support_half, front),
               (usb.x - support_half, rear), (usb.x + support_half, rear), (usb.x + support_half, front),
               (usb.x + wide, front), (usb.x + wide, edge)]
    path = [(left - 1, edge), *corners, (right + 1, edge)]
    arcs = {(start, end): mid for kind, start, end, mid in edges if kind == k.SHAPE_T_ARC}
    prior = None
    for a, c, b in zip(path, path[1:], path[2:]):
        inward = tuple((t - f) / math.dist(a, c) for f, t in zip(a, c))
        onward = tuple((t - f) / math.dist(c, b) for f, t in zip(c, b))
        start = tuple(v - d * radius for v, d in zip(c, inward))
        end = tuple(v + d * radius for v, d in zip(c, onward))
        centre = tuple(v + d * radius for v, d in zip(start, onward))
        midpoint = tuple(v + (i - o) * radius / math.sqrt(2) for v, i, o in zip(centre, inward, onward))
        key = tuple(sorted((mm_point(*start), mm_point(*end))))
        check(key in arcs and math.dist(arcs[key], mm_point(*midpoint)) <= 3,
              f"USB support corner at {c} must be a tangent R{radius} arc")
        if prior is not None:
            axis = 0 if prior[0] == start[0] else 1
            ends = sorted((prior[1-axis], start[1-axis]))
            check(prior[axis] == start[axis] and has_straight_edge(edges, axis, start[axis], *ends),
                  f"Missing straight USB support edge between {prior} and {start}")
        prior = end
    return {"bounds_mm": [5.20, 5.20, 265.80, 94.40], "stabilizer_slots": 0,
            "slot_width_at_outer_edge_mm": usb.slot_width, "slot_root_y_pcb_mm": round(rear, 6),
            "support_front_y_pcb_mm": front, "board_edge_setback_beside_front_stakes_mm": round(front-edge, 4),
            "slot_width_near_fixing_lands_mm": 2*support_half, "support_corner_radius_mm": radius}


def pads_of(footprint):
    pads = [pad for pad in footprint.Pads() if pad.GetNumber()]
    result = {pad.GetNumber(): pad for pad in pads}
    check(len(result) == len(pads), f"{footprint.GetReference()} has duplicate pad numbers")
    return result


def fixture_points(parts):
    """Record the front-side probe coordinates and check the printed references against the electrical map."""
    nets = ("3V3", "GND", "SWDIO", "SWCLK", "NRST", "BOOT0", "VBUS", "3V3", "GND")
    points = {}
    for index, net in enumerate(nets, start=1):
        ref = f"TP{index}"
        footprint = parts[ref]
        pads = pads_of(footprint)
        check(set(pads) == {"1"}, f"{ref} must have one probe land")
        pad = pads["1"]
        check(footprint.GetValue() == pad.GetNetname() == net, f"{ref} label or net differs from the fixture")
        check(pad.IsOnLayer(k.F_Cu) and pad.IsOnLayer(k.F_Mask) and not pad.IsOnLayer(k.F_Paste)
              and pad.GetShape() == k.PAD_SHAPE_CIRCLE and xy(pad.GetSize()) == mm_point(1, 1),
              f"{ref} requires an exposed 1 mm front probe land without paste")
        check(footprint.Reference().IsVisible() and footprint.Reference().GetLayer() == k.F_SilkS,
              f"{ref} is missing its front legend")
        points[ref] = {"net": net, "pcb_xy_mm": [k.ToMM(n) for n in xy(pad.GetPosition())]}
    return points


def drilling(footprint):
    return sorted((pad.GetNumber(), xy(pad.GetPosition()), xy(pad.GetDrillSize()))
                  for pad in footprint.Pads() if pad.GetDrillSize().x)


def mechanical_sites(parts, pin_map):
    for ref, case_x, case_y, clip_axis in design.key_sites(pin_map):
        switch = parts[ref]
        x, y = design.pcb_to_case(case_x, case_y)
        check(xy(switch.GetPosition()) == mm_point(x, y), f"{ref} switch center differs")
        angle = math.radians(switch.GetOrientationDegrees())
        pads = {pad.GetNumber(): pad for pad in switch.Pads() if pad.GetDrillSize().x}
        check(set(pads) == {"", "1", "2"} and len(drilling(switch)) == 3, f"{ref} drill count differs")
        for number, dx, dy, diameter in (("", 0, 0, 5.0), ("1", -3.8, -5., 1.2), ("2", -5.9, 0, 1.2)):
            px = x + dx*math.cos(angle) + dy*math.sin(angle)
            py = y - dx*math.sin(angle) + dy*math.cos(angle)
            pad = pads[number]
            expected_type = k.PAD_ATTRIB_PTH if number else k.PAD_ATTRIB_NPTH
            check(pad.GetAttribute() == expected_type and xy(pad.GetDrillSize()) == mm_point(diameter, diameter)
                  and xy(pad.GetPosition()) == mm_point(px, py), f"{ref} drill {number or 'locator'} differs")
        actual_axis = "X" if pads["2"].GetPosition().x == switch.GetPosition().x else "Y"
        check(actual_axis == clip_axis, f"{ref} switch drilling does not match the case clips")
    expected = {mm_point(*design.pcb_to_case(x, y)) for x, y in design.screw_sites()}
    mounts = [f for ref,f in parts.items() if re.fullmatch(r"H\d+", ref)]
    check(len(mounts) == len(expected) and {xy(f.GetPosition()) for f in mounts} == expected,
          "Mounting centers do not align with the case")
    for mount in mounts:
        holes = [p for p in mount.Pads() if p.GetDrillSize().x]
        check(len(holes) == 1 and holes[0].GetAttribute() == k.PAD_ATTRIB_NPTH
              and xy(holes[0].GetDrillSize()) == mm_point(2.2, 2.2)
              and xy(holes[0].GetPosition()) == xy(mount.GetPosition()), f"{mount.GetReference()} drill differs")


def compare_source(board, parts, source_path):
    previous = k.LoadBoard(str(source_path))
    for fp in previous.GetFootprints():
        ref = fp.GetReference()
        if re.fullmatch(r"(SW|H)\d+", ref):
            check(ref in parts and xy(parts[ref].GetPosition()) == xy(fp.GetPosition())
                  and drilling(parts[ref]) == drilling(fp), f"{ref} differs from historical drilling")
    old, new = outline(previous), outline(board)
    return {"file": source_path.name, "source_pcb_sha256": digest(source_path),
            "outline_edges_removed": (old-new).total(), "outline_edges_added": (new-old).total(),
            "switch_and_mount_drills_match": True}


def routing_stack(board):
    count = Counter()
    filled = 0
    pairs = {(k.F_Cu,k.B_Cu): "through", (k.F_Cu,k.In1_Cu): "L1-L2", (k.In2_Cu,k.B_Cu): "L3-L4"}
    for via in board.GetTracks():
        if not isinstance(via, k.PCB_VIA):
            continue
        pair = via.TopLayer(), via.BottomLayer()
        check(pair in pairs, f"Unsupported via span {pair}")
        if pair == (k.F_Cu,k.B_Cu):
            check(via.GetViaType() == k.VIATYPE_THROUGH, "Expected through-drilled via")
        else:
            check(via.GetViaType() == k.VIATYPE_MICROVIA and via.GetDrillValue() == k.FromMM(.125)
                  and all(via.GetWidth(layer) >= k.FromMM(.325) for layer in pair),
                  "Invalid outer-layer laser via")
        filled += via.GetFillingMode() == k.FILLING_MODE_FILLED
        count[pairs[pair]] += 1
    return {"vias_by_span": dict(count), "filled_routing_vias": filled}


def check_port(footprint, parts, pinout_path):
    usb = design.USB
    check(footprint.GetValue() == usb.mpn, "Wrong edge receptacle")
    mouth = mm_point(*design.pcb_to_case(usb.x, usb.footprint_case_y))
    check(xy(footprint.GetPosition()) == mouth and footprint.GetOrientationDegrees() == 0,
          "Wrong USB mating-face datum")
    # P-TCF-200 sheet 2 faces the board edge downward. The first board
    # column in increasing native X is therefore reference pad 12.
    offsets = (-3.27, -2.42, -1.75, -1.25, -.75, -.25,
                .25, .75, 1.25, 1.75, 2.42, 3.27)
    with pinout_path.open(newline="", encoding="utf-8") as stream:
        order = list(csv.DictReader(stream))
    check([int(row["reference_pad"]) for row in order] == list(range(1, 13)),
          "USB pinout must specify reference pads 1 through 12 in drawing order")
    contacts = pads_of(footprint)
    _, footprint_y = design.pcb_to_case(usb.x, usb.footprint_case_y)
    anchors = {"SH1": (-5.65, 8.60, .55, 1.90), "SH2": (5.65, 8.60, .55, 1.90),
               "SH3": (-5.35, 6.675, .50, 1.55), "SH4": (5.35, 6.675, .50, 1.55)}
    check(set(contacts) == {row["kicad_pad"] for row in order} | anchors.keys(),
          "Unexpected YWF contact or shield land")
    for offset, row in zip(offsets, reversed(order), strict=True):
        pin = row["kicad_pad"]
        pad = contacts[pin]
        net = row["board_connection"]
        if net == "NC":
            net = no_connect_name("J1", pin, row["usb_signal"])
        width = .65 if "/" in row["contacts"] else .30
        check(pad.GetNetname() == net and xy(pad.GetPosition()) == mm_point(usb.x + offset, footprint_y + 8.85)
              and xy(pad.GetSize()) == mm_point(width, .80) and pad.GetAttribute() == k.PAD_ATTRIB_SMD
              and pad.IsOnLayer(k.F_Cu) and pad.IsOnLayer(k.F_Paste) and not pad.IsOnLayer(k.B_Cu),
              f"YWF reference pad {row['reference_pad']} ({pin}) differs from the specified connection or land")
    for pin, (offset, y, width, length) in anchors.items():
        pad = contacts[pin]
        check(pad.GetNetname() == "GND" and xy(pad.GetPosition()) == mm_point(usb.x + offset, footprint_y + y)
              and pad.GetAttribute() == k.PAD_ATTRIB_PTH and pad.GetDrillShape() == k.PAD_DRILL_SHAPE_OBLONG
              and xy(pad.GetDrillSize()) == mm_point(width, length)
              and all(pad.IsOnLayer(layer) for layer in LAYERS) and not pad.IsOnLayer(k.F_Paste),
              f"YWF shell mounting land {pin} differs")
    guides = [pad for pad in footprint.Pads() if not pad.GetNumber()]
    check({xy(pad.GetPosition()) for pad in guides} == {mm_point(usb.x+x, footprint_y + 8.90) for x in (-4.10, 4.10)}
          and len(guides) == 2 and all(pad.GetAttribute() == k.PAD_ATTRIB_PTH and pad.GetNetCode() == 0
                                      and xy(pad.GetDrillSize()) == mm_point(.52, .52) for pad in guides),
          "The two plated YWF guide holes must be isolated")
    for ref, cc in (("R1", "CC1"), ("R2", "CC2")):
        resistor = parts[ref]
        value = resistor.GetValue().lower().replace(" ", "").removesuffix("ω")
        check(value in ("5.1k", "5k1") and {pad.GetNetname() for pad in resistor.Pads()} == {cc, "GND"},
              f"Missing separate Rd on {cc}")
    esd = pads_of(parts["U4"])
    for pin, net in {"6": "PORT_DP", "4": "PORT_DN", "1": "USB_DP", "3": "USB_DN", "2": "GND", "5": "VBUS"}.items():
        check(esd[pin].GetNetname() == net, f"USB ESD data mapping at U4 pin {pin} differs")
    return {"mpn": footprint.GetValue(), "electrical_lands": len(order), "metal_terminals": 16,
            "pinout_sha256": digest(pinout_path), "isolated_guide_holes": 2,
            "rear_shell_mount_sites": 2, "front_shell_mount_sites": 2, "slot_width_mm": usb.slot_width,
            "front_support_y_pcb_mm": usb.support_front_board_y,
            "nominal_each_side_at_stakes_mm": usb.stake_side_clearance, "nominal_root_gap_mm": usb.root_clearance}


def direct_keys(footprints, by_net, pin_map_path, firmware_path):
    expected_refs = {ref for ref in footprints if re.fullmatch(r"SW\d+", ref)}
    balls = pads_of(footprints["U1"])
    firmware = json.loads(firmware_path.read_text(encoding="utf-8-sig"))
    direct = firmware["matrix_pins"]["direct"]
    positions = {(r, c): pin for r, values in enumerate(direct) for c, pin in enumerate(values)
                 if pin is not None}
    with pin_map_path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    check(len(rows) == design.KEY_COUNT and {row["switch"] for row in rows} == expected_refs, "Incomplete switch map")
    for column in ("gpio", "ball", "net"):
        check(len({row[column] for row in rows}) == design.KEY_COUNT, f"Duplicate {column} in switch map")
    for row in rows:
        position = (int(row["matrix_row"]), int(row["matrix_col"]))
        check(positions.pop(position, None) == row["gpio"].removeprefix("P"),
              f"{row['switch']} does not match the firmware GPIO at {position}")
        ref, net, ball = row["switch"], row["net"], row["ball"]
        check(balls[ball].GetNetname() == net, f"U1 {ball} does not match {ref}")
        pads = pads_of(footprints[ref])
        check(pads[row["signal_pad"]].GetNetname() == net, f"{ref} signal net differs")
        check(pads[row["ground_pad"]].GetNetname() == "GND", f"{ref} ground net differs")
        check(by_net[net] == {("U1", ball), (ref, row["signal_pad"])}, f"{net} is not point to point")

    check(not positions, "QMK contains direct key positions absent from the board map")
    controller = check_controller_balls({name: pad.GetNetname() for name, pad in balls.items()}, rows)
    check(firmware["indicators"]["caps_lock"] == "C2", "QMK Caps Lock indicator must use PC2")
    return len(rows), controller


def check_lights(footprints, by_net):
    driver = pads_of(footprints["U5"])
    for pin, expected in {"1": "VBUS", "2": "GND", "3": "BL_EN", "5": "LED_5V_SW", "6": "LED_5V_SW"}.items():
        check(driver[pin].GetNetname() == expected, f"U5 pin {pin} must connect to {expected}")
    check(driver["4"].GetNetname() == no_connect_name("U5", "4", "NC"), "The load switch NC pin must remain unconnected")
    for ref, value, expected_nets in (
        ("C101", "1uF", {"VBUS", "GND"}),
        ("C102", "100nF", {"LED_5V_SW", "GND"}),
        ("R10", "2.2k", {"BL_EN", "GND"}),
    ):
        part = footprints[ref]
        check(part.GetValue() == value, f"{ref} value differs from the backlight supply design")
        check({p.GetNetname() for p in part.Pads()} == expected_nets, f"{ref} has unexpected nets")

    channels = set()
    for index in range(1, design.KEY_COUNT + 1):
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
    indicator = pads_of(footprints["LED1"])
    resistor = pads_of(footprints["R9"])
    check(xy(footprints["LED1"].GetPosition()) ==
          mm_point(*design.pcb_to_case(design.INDICATOR.x, design.INDICATOR.y)),
          "Caps Lock LED is not aligned to the case light bore")
    check(indicator["1"].GetNetname() == "GND" and indicator["2"].GetNetname() == "LED_A",
          "Caps Lock LED polarity or net assignment differs")
    check({p.GetNetname() for p in resistor.values()} == {"LED_A", "CAPS_LED"}
          and by_net["LED_A"] == {("R9", "2"), ("LED1", "2")}
          and by_net["CAPS_LED"] == {("U1", "H3"), ("R9", "1")}, "Caps Lock LED series connection differs")
    return len(channels)


def write_placements(placement_path, footprints):
    with placement_path.open("w", encoding="utf-8", newline="") as stream:
        csv_writer = csv.writer(stream)
        csv_writer.writerow(("reference", "value", "footprint", "side", "kicad_x_mm",
                             "kicad_y_mm", "kicad_angle_deg"))
        references = [ref for i in range(101, 101 + design.KEY_COUNT) for ref in (f"LED{i}", f"R{i}")]
        for ref in references + ["U5", "C101", "C102", "R10"]:
            part = footprints[ref]
            x, y = (k.ToMM(axis) for axis in xy(part.GetPosition()))
            csv_writer.writerow((ref, part.GetValue(), part.GetFPID().GetLibItemName(),
                                 "F", x, y, part.GetOrientationDegrees()))


def inner_ground_areas(board, switches):
    # Each key has a central drilled hole. Intersect its surrounding 14.2 mm aperture
    # with actual filled ground polygons, including their voids, on each inner layer.
    windows = []
    for switch in switches:
        x, y = xy(switch.GetPosition())
        half = k.FromMM(design.SWITCH.opening / 2)
        window = k.SHAPE_POLY_SET()
        window.NewOutline()
        for dx, dy in ((-half, -half), (half, -half), (half, half), (-half, half)):
            window.Append(x + dx, y + dy)
        windows.append((switch.GetReference(), window))
    areas = {}
    for layer in (k.In1_Cu, k.In2_Cu):
        name = board.GetLayerName(layer)
        fills = [zone.GetFilledPolysList(layer) for zone in board.Zones()
                 if not zone.GetIsRuleArea() and zone.GetNetname() == "GND"
                 and zone.IsOnLayer(layer) and zone.IsFilled()]
        for ref, window in windows:
            for fill in fills:
                overlap = k.SHAPE_POLY_SET(window)
                overlap.BooleanIntersection(fill)
                if overlap.Area() > 0:
                    break
            else:
                raise ValueError(f"{name} contains no filled GND under {ref}")
        areas[name] = round(sum(fill.Area() for fill in fills) / k.FromMM(1)**2, 3)
    return areas


def audit(board_path, pin_map_path, source_path=None, placement_path=None, *,
          source_is_checkpoint=False, firmware_path=FIRMWARE):
    board_hash = digest(board_path)
    board = k.LoadBoard(str(board_path))
    settings = board.GetDesignSettings()
    check(board.GetCopperLayerCount() == len(LAYERS), "Expected four copper layers")
    check(settings.GetBoardThickness() == k.FromMM(design.BOARD_THICKNESS), "Board thickness differs")
    parts = {fp.GetReference(): fp for fp in board.GetFootprints()}
    check(len(parts) == len(list(board.GetFootprints())), "Duplicate footprint references")
    back = sorted(ref for ref, fp in parts.items() if fp.GetLayer() == k.B_Cu)
    check(not back, f"Unexpected backside placements: {back}")
    expected = {f"SW{i}" for i in range(1, design.KEY_COUNT + 1)}
    check({r for r in parts if re.fullmatch(r"SW\d+", r)} == expected, "Expected SW1 to SW70")
    check(not any(re.fullmatch(r"D\d+", ref) for ref in parts),
          "Legacy matrix diodes are incompatible with direct inputs")
    check("STM32F446" in parts["U1"].GetValue(), "Unexpected controller")
    c2 = parts["C2"]
    check(c2.GetFPID().GetLibItemName() == "C_0603_1608Metric"
          and c2.GetFieldText("MPN") == "GRM188Z71A475KE15D" and c2.GetValue() == "4.7 µF",
          "Incorrect low-profile capacitor beneath SW21")
    by_net = defaultdict(set)
    for ref, footprint in parts.items():
        for pad in footprint.Pads():
            if pad.GetNetname():
                by_net[pad.GetNetname()].add((ref, pad.GetNumber()))
    result = {"pcb_sha256": board_hash, "board_thickness_mm": k.ToMM(settings.GetBoardThickness()),
              "copper_layers": board.GetCopperLayerCount(), "routing_items": len(list(board.GetTracks())),
              "backside_footprints": len(back), "profile": profile(board), "drilling": routing_stack(board),
              "capacitor_beneath_sw21": {"reference": "C2", "mpn": str(c2.GetFieldText("MPN")),
                                         "footprint": str(c2.GetFPID().GetLibItemName()), "value": c2.GetValue()}}
    mechanical_sites(parts, pin_map_path)
    result["direct_switches"], result["controller"] = direct_keys(parts, by_net, pin_map_path, firmware_path)
    result["controller"]["verified_support_components"] = check_controller_support(parts)
    # An explicit KiCad NC marker assigns a separate logical net to its own pad.
    # Functional GPIO/supply pad names are independently checked against the MCU pinout.
    isolated = {name: pads for name, pads in by_net.items() if name.startswith("unconnected-(")}
    routed = {t.GetNetname() for t in board.GetTracks()} | {
        z.GetNetname() for z in board.Zones() if not z.GetIsRuleArea()}
    expected_nc = result["controller"]["unused_balls"] + 4  # U3, U5 and both J1 sideband pins.
    check(len(isolated) == expected_nc and all(len(pads) == 1 for pads in isolated.values())
          and not isolated.keys() & routed, "No-connect pads must be isolated, named singletons")
    result["netlist"] = {"functional_nets": len(by_net) - len(isolated), "isolated_no_connect_pads": len(isolated)}
    result["j1"] = check_port(parts["J1"], parts, board_path.with_name("YWF-PTCFW-H22A-132-pinout.csv"))
    result["front_fixture_points"] = fixture_points(parts)
    result["individual_backlight_emitters"] = check_lights(parts, by_net)
    result["inner_ground_pour_mm2"] = inner_ground_areas(board, (parts[ref] for ref in expected))
    if source_path:
        result["historical_comparison"] = compare_source(board, parts, source_path)
        result["source_pcb_sha256"] = result["historical_comparison"]["source_pcb_sha256"]
        result["reference_board"] = "checkpoint" if source_is_checkpoint else "source"
        result["switch_and_case_mount_drills_match_source"] = True
    check(digest(board_path) == board_hash, "Board changed during the geometry audit")
    if placement_path:
        write_placements(placement_path, parts)
    return result


def drc_inputs(board):
    """The native DRC JSON identifies a board by name only. Bind all local design inputs by content."""
    names = [board.name, board.with_suffix(".kicad_pro").name, board.with_suffix(".kicad_dru").name,
             board.with_suffix(".kicad_sch").name, "controller.kicad_sch", "keys-01-34.kicad_sch",
             "keys-35-70.kicad_sch", "Atelier.kicad_sym", "sym-lib-table", "fp-lib-table"]
    return {name: digest(board.parent / name) for name in names}



def drc_evidence(board, report_path, generate=False, cli="kicad-cli"):
    stamp = report_path.with_name(report_path.name + ".provenance.json")
    inputs = drc_inputs(board)
    if generate:
        check(report_path.suffix.lower() == ".json" and report_path.resolve() != board.resolve(),
              "A separate JSON output path is required")
        with TemporaryDirectory(dir=report_path.parent) as temp:
            path = Path(temp) / "report.json"
            subprocess.run([cli, "pcb", "drc", "--schematic-parity", "--format", "json", "--severity-all",
                            "--output", str(path), str(board)], check=True)
            check(inputs == drc_inputs(board), "DRC inputs changed during the run")
            provenance = {"schematic_parity_enabled": True, "input_sha256": inputs, "report_sha256": digest(path)}
            temporary_stamp = Path(temp) / "provenance.json"
            temporary_stamp.write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
            path.replace(report_path)
            temporary_stamp.replace(stamp)
    check(stamp.is_file(), f"Missing {stamp.name}. Use --generate-drc to create a bound DRC report")
    provenance = json.loads(stamp.read_text(encoding="utf-8"))
    report_bytes = report_path.read_bytes()
    check(provenance.get("schematic_parity_enabled") is True and provenance["input_sha256"] == inputs
          and provenance["report_sha256"] == hashlib.sha256(report_bytes).hexdigest(),
          "DRC provenance does not match the board, project rules or report")
    report = json.loads(report_bytes)
    check({"error", "warning"} <= set(report["included_severities"]), "DRC omitted errors or warnings")
    check(Path(report["source"]).name == board.name, "DRC source filename differs")
    return {"drc_severities": dict(Counter(item["severity"] for item in report["violations"])),
            "drc_unconnected": len(report["unconnected_items"]), "drc_schematic_parity": len(report["schematic_parity"]), "drc_source": provenance,
            "drc_kicad_version": report["kicad_version"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", type=Path, default=HERE / "Atelier65-F446-1k.kicad_pcb")
    parser.add_argument("--pin-map", type=Path, default=design.PIN_MAP)
    parser.add_argument("--firmware", type=Path, default=FIRMWARE, help="QMK keyboard definition")
    reference = parser.add_mutually_exclusive_group()
    reference.add_argument("--source", type=Path, help="Compare fixed drill patterns and count outline differences")
    reference.add_argument("--checkpoint", type=Path, help="Historical PCB for the same optional comparison")
    drc = parser.add_mutually_exclusive_group()
    drc.add_argument("--drc", type=Path, help="Consume DRC JSON with its adjacent provenance file")
    drc.add_argument("--generate-drc", type=Path, metavar="JSON", help="Generate KiCad DRC JSON and its provenance")
    parser.add_argument("--kicad-cli", default="kicad-cli")
    parser.add_argument("--backlight-placement", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    drc_file = args.drc or args.generate_drc
    if args.output and drc_file:
        check(args.output.resolve() not in (drc_file.resolve(),
              drc_file.with_name(drc_file.name + ".provenance.json").resolve()),
              "The board audit and DRC evidence need separate output files")
    result = audit(args.board, args.pin_map, args.checkpoint or args.source, args.backlight_placement,
                   source_is_checkpoint=args.checkpoint is not None, firmware_path=args.firmware)
    if args.drc or args.generate_drc:
        result.update(drc_evidence(args.board, args.drc or args.generate_drc,
                                   generate=args.generate_drc is not None, cli=args.kicad_cli))
        check(result["pcb_sha256"] == digest(args.board), "Board changed during the audit")
    else:
        result["drc_status"] = "not supplied"
    report = json.dumps(result, indent=2)
    if args.output:
        args.output.write_text(report + "\n", encoding="utf-8")
    print(report)
    return int(bool(result.get("drc_unconnected") or result.get("drc_schematic_parity") or result.get("drc_severities", {}).get("error")))


if __name__ == "__main__":
    raise SystemExit(main())
