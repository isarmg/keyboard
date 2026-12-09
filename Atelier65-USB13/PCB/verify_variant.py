"""Cross-check the 12-key routed board against its own QMK configuration."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import heapq
import json
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def xy_mm(vector):
    return [round(pcbnew.ToMM(vector.x), 6), round(pcbnew.ToMM(vector.y), 6)]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def route_geometry(board, net):
    result = []
    for t in board.GetTracks():
        if t.GetNetname() != net:
            continue
        ends = sorted([xy_mm(t.GetStart()), xy_mm(t.GetEnd())])
        if isinstance(t, pcbnew.PCB_VIA):
            layers = (t.TopLayer(), t.BottomLayer())
            result.append(("via", ends, layers, t.GetWidth(t.TopLayer()), t.GetDrillValue()))
        else:
            require(isinstance(t, pcbnew.PCB_TRACK) and not isinstance(t, pcbnew.PCB_ARC),
                    f"{net}: unexpected routing primitive")
            result.append(("segment", ends, (t.GetLayer(),), t.GetWidth(), 0))
    return sorted(result)


def path_length(board, parts, net, a, b):
    # Centre-line artwork, with vertical barrels counted separately. Coordinates
    # rounded to 1 micrometre only for joining KiCad's 1 nm pad-centre variation.
    def endpoint(position, layer):
        return round(position.x / 1000), round(position.y / 1000), layer
    def pad(spec):
        return endpoint(parts[spec[0]].FindPadByNumber(spec[1]).GetPosition(), pcbnew.F_Cu)
    neighbors = {}
    for t in board.GetTracks():
        if t.GetNetname() != net:
            continue
        via = isinstance(t, pcbnew.PCB_VIA)
        top, bot = (t.TopLayer(), t.BottomLayer()) if via else (t.GetLayer(), t.GetLayer())
        start, end = endpoint(t.GetStart(),top), endpoint(t.GetEnd(),bot)
        distance = 0.0 if via else pcbnew.ToMM(t.GetLength())
        neighbors.setdefault(start, []).append((end, distance, int(via)))
        neighbors.setdefault(end, []).append((start, distance, int(via)))
    seen = set()
    queue = [(0.0, 0, pad(a))]
    while queue:
        distance, vias, point = heapq.heappop(queue)
        if point in seen:
            continue
        seen.add(point)
        if point == pad(b):
            return {"planar_mm":round(distance,4), "vertical_vias":vias}
        for node,d,n in neighbors.get(point, []):
            if node not in seen:
                heapq.heappush(queue,(distance+d,vias+n,node))
    raise ValueError(f"No continuous {net} path: {a} -> {b}")


def profile(board, parts):
    shape = pcbnew.SHAPE_POLY_SET()
    require(board.GetBoardPolygonOutlines(shape, False) and shape.OutlineCount() == 1
            and shape.HoleCount(0) == 0 and not shape.IsSelfIntersecting(), "Invalid PCB contour")
    box = shape.BBox()
    require([box.GetWidth(), box.GetHeight()] == [70940000, 51200000], "Board size changed")
    require(board.GetCopperLayerCount() == 4 and board.GetDesignSettings().GetBoardThickness() == 800000,
            "Expected a 0.80 mm four-layer board")
    holes = {}
    for ref in ("H1", "H2", "H3", "H4"):
        part = parts[ref]
        pad, = part.Pads()
        require(pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH and xy_mm(pad.GetDrillSize()) == [2.2, 2.2],
                f"{ref}: expected 2.20 mm non-plated mount")
        holes[ref] = xy_mm(pad.GetPosition())
    require(holes == dict(H1=[116.5,15.5], H2=[154.5,16.], H3=[111.5,40.5], H4=[162.,40.5]),
            "Mount centers changed")
    front = {tuple(sorted((tuple(xy_mm(e.GetStart())), tuple(xy_mm(e.GetEnd())))))
             for e in board.GetDrawings() if e.GetLayer() == pcbnew.Edge_Cuts
             and e.GetShape() == pcbnew.SHAPE_T_SEGMENT}
    require(((101.53,56.4),(169.47,56.4)) in front, "Expected the full-width straight front edge")
    # The SW20 ground drill stays in place. Its copper is offset inward.
    ref = 'SW20'
    pad=parts[ref].FindPadByNumber("2")
    copper=pcbnew.SHAPE_POLY_SET()
    pad.TransformShapeToPolygon(copper,pcbnew.F_Cu,0,1000,pcbnew.ERROR_OUTSIDE)
    limits=copper.BBox()
    centre=pad.GetPosition().x
    edge=limits.GetLeft()
    clearance=edge-box.GetLeft()
    annular=abs(centre-edge)-pad.GetDrillSize().x//2
    require(pad.GetNetname()=="GND" and xy_mm(pad.GetDrillSize())==[1.2,1.2] and
            clearance>=300000 and annular>=150000,
            f"{ref}: edge solder land no longer meets copper/drill clearances")
    return holes


def corner_land_clearance(board, parts, rows):
    outline = pcbnew.SHAPE_POLY_SET()
    require(board.GetBoardPolygonOutlines(outline, False), "Missing board contour")
    box = outline.BBox()
    refs = {row["switch"]: row for row in rows}
    gaps = {}
    for ref,angle,center in [("SW5",90,[164,12]),("SW18",-90,[107,50])]:
        part = parts[ref]
        require(refs[ref]["clip_axis"] == "X" and xy_mm(part.GetPosition()) == center
                and part.GetOrientationDegrees() == angle, f"{ref}: wrong corner switch orientation")
        for number in ("1","2"):
            pad = part.FindPadByNumber(number)
            copper = pcbnew.SHAPE_POLY_SET()
            pad.TransformShapeToPolygon(copper, pcbnew.F_Cu, 0, 1000, pcbnew.ERROR_OUTSIDE)
            limits = copper.BBox()
            gap = min(limits.GetLeft()-box.GetLeft(), box.GetRight()-limits.GetRight(),
                      limits.GetTop()-box.GetTop(), box.GetBottom()-limits.GetBottom())/1e6
            require(pad.GetOffset() == pcbnew.VECTOR2I(0,0) and gap >= 5.9,
                    f"{ref}/{number}: solder land must stay away from PCB edge")
            gaps[f"{ref}/{number}"] = round(gap,3)
    return gaps



def connector(part):
    require(part.GetValue() == "PTCFW-H22A-132" and xy_mm(part.GetPosition()) == [135.5,1.4],
            "Wrong connector or connector position")
    pads = list(part.Pads())
    guides = sorted((p for p in pads if not p.GetNumber()), key=lambda p:p.GetPosition().x)
    lands = [p for p in pads if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD]
    require(len(guides) == 2 and len(lands) == 12 and all(p.IsOnLayer(pcbnew.F_Cu) for p in lands),
            "Expected two guide holes and 12 top solder lands")
    gaps = []
    for g,x in zip(guides, [131.4,139.6]):
        require(g.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and g.GetNetCode() == 0
                and xy_mm(g.GetPosition()) == [x,10.3] and xy_mm(g.GetDrillSize()) == [.5,.5]
                and xy_mm(g.GetSize()) == [.8,.8], "Wrong plated guide geometry")
        clearance = min(p.GetEffectiveShape(pcbnew.F_Cu).Distance(g.GetPosition()) for p in lands) - g.GetSize().x / 2
        require(clearance >= 105000, "Guide to SMT land clearance below 0.105 mm")
        gaps.append(round(clearance / 1e6, 6))
    for ref,drill in {"SH1":[.55,1.90],"SH2":[.55,1.90],"SH3":[.50,1.55],"SH4":[.50,1.55]}.items():
        p = part.FindPadByNumber(ref)
        require(p.GetNetname() == "GND" and xy_mm(p.GetDrillSize()) == drill, f"{ref}: wrong shield slot")
    return gaps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--donor", type=Path, help="Independently compare USB/CC copper to the full main keyboard")
    parser.add_argument("--write", action="store_true", help="Refresh verification.json after all checks")
    parser.add_argument("--run-drc", action="store_true", help="Re-run KiCad DRC with schematic parity")
    args = parser.parse_args()
    board_path = ROOT / "PCB/Atelier65-USB13.kicad_pcb"
    board = pcbnew.LoadBoard(str(board_path))
    footprints = {part.GetReference(): part for part in board.GetFootprints()}
    qmk = json.loads((ROOT / "FIRMWARE/atelier65_usb13/keyboard.json").read_text())
    with (ROOT / "PCB/key-pin-map.csv").open(newline="") as src:
        rows = list(csv.DictReader(src))
    keys = {key["label"]: key for key in qmk["layouts"]["LAYOUT"]["layout"]}
    switches = {ref for ref in footprints if ref.startswith("SW")}
    leds = {ref for ref in footprints if ref.startswith("LED") and ref != "LED1"}
    require(len(rows) == len(keys) == len(switches) == len(leds) == 12,
            "Expected 12 switch, LED, pin-map and QMK entries")
    require({r["switch"] for r in rows} == switches, "Pin-map / board switch mismatch")
    require({r["base"] for r in rows} == keys.keys(), "Pin-map / QMK key-name mismatch")

    def net(ref, number):
        pad = footprints[ref].FindPadByNumber(number)
        require(pad is not None, f"Missing pad: {ref}/{number}")
        return pad.GetNetname()

    direct = qmk["matrix_pins"]["direct"]
    seen = set()
    for row in rows:
        ref, sig = row["switch"], row["net"]
        key = keys[row["base"]]
        r, c = (int(row[s]) for s in ("matrix_row", "matrix_col"))
        require(key["matrix"] == [r, c] and direct[r][c] == row["gpio"].removeprefix("P"),
                f"{ref}: QMK matrix or GPIO mismatch")
        require(key.get("w", 1) == float(row["width_u"]), f"{ref}: wrong key width")
        require(net(ref, row["signal_pad"]) == sig == net("U1", row["ball"]),
                f"{ref}: MCU ball and switch do not share {sig}")
        require(net(ref, row["ground_pad"]) == "GND", f"{ref}: missing ground")
        led = f"LED{100 + int(ref[2:])}"
        require(net(led, "2") == f"KEY_LED_A_{int(ref[2:]):02}" and net(led, "1") == "GND",
                f"{ref}: LED assignment mismatch")
        require((r, c) not in seen, f"{ref}: duplicate matrix cell")
        seen.add((r, c))
    require({(r, c) for r, row in enumerate(direct) for c, pin in enumerate(row) if pin}
            == seen, "Extra or missing QMK inputs")
    require(keys["Space"]["matrix"] == [2, 0] and keys["Space"]["x"] == 0 and all(key.get("w",1) == 1 for key in keys.values())
            and direct[2][0] == "D7", "Wrong 1U layout or SW18 input")
    for ref, signal in {"TP3": "SWDIO", "TP4": "SWCLK", "TP5": "NRST",
                        "TP6": "BOOT0", "TP8": "3V3", "TP9": "GND"}.items():
        require(net(ref, "1") == signal, f"{ref}: expected {signal}")
    for ref, signal in [("R1", "CC1"), ("R2", "CC2")]:
        require(net(ref, "1") == signal and net(ref, "2") == "GND",
                f"{signal}: incorrect pull-down nets")
    require(net("U1", "B11") == net("U5", "3") == "BL_EN", "Backlight control mismatch")
    require(net("U1", "H3") == net("R9", "1") == "CAPS_LED"
            and net("R9", "2") == net("LED1", "2") == "LED_A" and net("LED1", "1") == "GND",
            "The dedicated Caps indicator must be independent of the key backlights")
    require(xy_mm(footprints["LED1"].GetPosition()) == [116.5,40.5], "Light bore / Caps indicator alignment")
    require(net("U1", "J5") == net("R7", "1") == "BOOT1" and net("R7", "2") == "GND"
            and footprints["R7"].GetValue() == "10k", "Missing BOOT1 pull-down")
    holes = profile(board, footprints)
    corner_gaps = corner_land_clearance(board, footprints, rows)
    gaps = connector(footprints["J1"])
    nets = ("CC1", "CC2", "PORT_DP", "PORT_DN", "USB_DP", "USB_DN")
    routes = {n:route_geometry(board,n) for n in nets}
    require(all(routes.values()), "Missing USB route")
    paths = {f"J1.{pin}-U4.{pin2}":path_length(board,footprints,net,("J1",pin),("U4",pin2))
             for pin,pin2,net in (("A6","6","PORT_DP"),("B6","6","PORT_DP"),
                                  ("A7","4","PORT_DN"),("B7","4","PORT_DN"))}
    paths.update({f"U4.{p}-U1.{q}":path_length(board,footprints,n,("U4",p),("U1",q))
                  for p,q,n in (("1","B12","USB_DP"),("3","C12","USB_DN"))})

    if args.donor:
        donor = pcbnew.LoadBoard(str(args.donor))
        require(routes == {n:route_geometry(donor,n) for n in nets}, "USB/CC routes differ from donor")
    drc_file = ROOT / "PCB/drc.json"
    inputs = {p.name:digest(p) for p in sorted(board_path.parent.iterdir())
              if p.suffix in {".kicad_pcb",".kicad_pro",".kicad_dru",".kicad_sch",".kicad_sym"}
              or p.name in {"fp-lib-table", "sym-lib-table"}}
    if args.write:
        require(args.run_drc, "Use --write --run-drc together to bind the report to its inputs")
    if args.run_drc:
        with TemporaryDirectory() as work:
            check_file = Path(work)/"drc.json"
            subprocess.run(["kicad-cli","pcb","drc","--schematic-parity","--format","json",
                            "-o",str(check_file),str(board_path)],check=True)
            fresh = check_file.read_bytes()
        drc = json.loads(fresh)
    else:
        drc = json.loads(drc_file.read_bytes())
    require(not drc["unconnected_items"] and not drc["schematic_parity"], "Unconnected or schematic parity violation")
    require(all(v["severity"] == "warning" and v["type"] == "courtyards_overlap" for v in drc["violations"]),
            "Unexpected DRC violation")
    if args.write:
        drc_file.write_bytes(fresh)
    elif args.run_drc:
        stored = json.loads(drc_file.read_bytes())
        def violations(report):
            return Counter((v["type"],v["severity"],tuple(sorted(i["uuid"] for i in v["items"])))
                           for v in report["violations"])
        require(violations(drc) == violations(stored), "Live and recorded DRC violations differ")
    shapes = Counter(f"{board.GetLayerName(t.TopLayer())} to {board.GetLayerName(t.BottomLayer())}"
                     for t in board.GetTracks() if isinstance(t, pcbnew.PCB_VIA))
    report = {
        "design_input_sha256":inputs, "board_sha256":digest(board_path), "drc_json_sha256":digest(drc_file),
        "keys":len(switches), "white_backlights":len(leds), "dedicated_caps_indicator":"LED1 / PC2",
        "caps_indicator_pcb_xy_mm":xy_mm(footprints["LED1"].GetPosition()), "boot1_pull_down":"R7 / 10k",
        "physical_footprints":len(footprints),"copper_layers":board.GetCopperLayerCount(),
        "finished_thickness_mm":0.8,"outline_mm":[70.94,51.2],"mount_holes_native_xy_mm":holes,
        "corner_switch_copper_to_edge_mm":corner_gaps,
        "adopted_connector":footprints["J1"].GetValue(),"guide_drill_mm":0.50,"guide_copper_diameter_mm":0.80,
        "nominal_guide_copper_ring_mm":0.15,"guide_to_nearest_signal_land_mm":gaps,
        "usb_and_cc_copper_geometry_sha256":{n:sha256(json.dumps(data,separators=(",",":")).encode()).hexdigest() for n,data in routes.items()},
        "usb_copper_paths_excluding_barrels_and_ic_packages":paths,
        "usb_and_cc_routed_items":{n:len(data) for n,data in routes.items()},"via_counts":dict(sorted(shapes.items())),
        "drc":{"errors":0,"unconnected":0,"schematic_parity_violations":0,"courtyard_warnings":len(drc["violations"])},
        "physical_first_article":"pending"
    }
    dest = ROOT/"PCB/verification.json"
    if args.write:
        dest.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    else:
        require(report == json.loads(dest.read_bytes()), "Stored verification differs; investigate before using --write")
    print(f"12 switches, 12 backlights, dedicated Caps, BOOT1, all 1U, YWF and four-layer PCB: OK ({len(drc['violations'])} courtyard warnings).")
    if args.donor:
        print("Six USB/CC nets match the donor exactly (segment ends, widths, layers and via drills).")


if __name__ == "__main__":
    main()
