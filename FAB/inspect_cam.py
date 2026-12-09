"""Read the actual KiCad Excellon, Gerber X2 and IPC-D-356A files shipped in an order."""
from collections import Counter
from typing import NamedTuple
import math
import re



def need(condition, message):
    if not condition:
        raise ValueError(message)


def equal_rows(actual, expected, description):
    if actual != expected:
        raise ValueError(f"{description}: unexpected {list((actual - expected).items())[:4]}, "
                         f"missing {list((expected - actual).items())[:4]}")


def xy(point):
    """Board nanometres in the bottom-up plotting coordinate system."""
    return point.x, -point.y


def quantized(number, step):
    return (1 if number >= 0 else -1) * math.floor(abs(number) / step + 0.5)


def drills(board, archive):
    import pcbnew as pcb

    span = {pcb.F_Cu: 1, pcb.In1_Cu: 2, pcb.In2_Cu: 3, pcb.B_Cu: 4}
    expected, actual = Counter(), Counter()
    via_tools = {}

    def hit(function, point, diameter):
        x, y = xy(point)
        return function, x, y, diameter

    for via in board.GetTracks():
        if not isinstance(via, pcb.PCB_VIA):
            continue
        ends = span[via.TopLayer()], span[via.BottomLayer()]
        kind = "PTH" if ends == (1, 4) else "Blind"
        function = f"Plated,{ends[0]},{ends[1]},{kind}"
        diameter = via.GetDrillValue()
        ring = min((via.GetWidth(layer) - diameter) / 2e6 for layer in span if via.IsOnLayer(layer))
        tool = via_tools.setdefault((function, diameter), {"hits": 0, "smallest_nominal_ring_mm": ring})
        tool["hits"] += 1
        tool["smallest_nominal_ring_mm"] = min(tool["smallest_nominal_ring_mm"], ring)
        expected[hit(function, via.GetPosition(), diameter)] += 1
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            drill = pad.GetDrillSize()
            if drill.x:
                need(drill.x == drill.y, "Oval drills require a routed-slot comparison")
                function = "NonPlated,1,4,NPTH" if pad.GetAttribute() == pcb.PAD_ATTRIB_NPTH else "Plated,1,4,PTH"
                expected[hit(function, pad.GetPosition(), drill.x)] += 1

    counts = {}
    for name in sorted(n for n in archive.namelist() if n.endswith(".drl")):
        lines = archive.read(name).decode().splitlines()
        need("METRIC" in lines and "G90" in lines and "M30" in lines, f"{name} units or format")
        function, = [s.split("TF.FileFunction,")[1] for s in lines if "TF.FileFunction," in s]
        need(function not in counts, f"Duplicate drill file for {function}")
        tools = {}
        count = 0
        for line in lines:
            tool = re.fullmatch(r"T(\d+)C([\d.]+)", line)
            if tool:
                tools[tool[1]] = round(1000 * float(tool[2]))
            elif re.fullmatch(r"T\d+", line):
                selected = line[1:]
            elif line.startswith("X"):
                point = re.fullmatch(r"X(-?[\d.]+)Y(-?[\d.]+)", line)
                need(point, f"Unsupported drill hit {line}")
                actual[function, round(1000 * float(point[1])), round(1000 * float(point[2])), tools[selected]] += 1
                count += 1
            elif line.startswith(("G", "M")):
                need(line in {"G05", "G90", "M30", "M48", "METRIC"}, f"Unsupported drill mode {line}")
        counts[function] = count
    remaining = actual.copy()
    for (function, x, y, diameter), count in expected.items():
        # KiCad formats millimetres to three decimals. At exact half-micron ties either grid
        # neighbour is valid; match every hit once, including duplicate coordinates across spans.
        candidates = [(function, a, b, quantized(diameter, 1000))
                      for a in {x // 1000, -(-x // 1000)}
                      for b in {y // 1000, -(-y // 1000)}
                      if abs(a * 1000 - x) <= 500 and abs(b * 1000 - y) <= 500]
        found = [k for k in candidates if remaining[k] >= count]
        need(len(found) == 1, f"Missing or ambiguous drill at {(function, x, y, diameter)}")
        remaining[found[0]] -= count
    need(not +remaining, f"Unexpected drill coordinates: {list((+remaining).items())[:4]}")
    return {"hits_by_file_function": counts, "total": actual.total(), "coordinate_resolution_mm": .001,
            "routing_via_tools": [{"span": span_name, "bore_mm": dia / 1e6, **tool} for (span_name, dia), tool
                                  in sorted(via_tools.items())]}


class IpcRecord(NamedTuple):
    code: str
    net: str
    ref: str
    pin: str
    x: int
    y: int
    drill: int
    access: str
    span: str


def ipc_records(data):
    """IPC-D-356A coordinates and drills in ten-thousandths of an inch."""
    lines = data.splitlines()
    need(any(s.startswith("P  UNITS CUST 0") for s in lines) and lines[-1].startswith("999"), "IPC units or EOF")
    aliases = {}
    for line in lines:
        if line.startswith("P  NNAME"):
            short, long = line[8:].split(None, 1)
            long = long.rstrip()
            need(short not in aliases and long not in aliases.values(), f"Duplicate IPC net-name alias: {short} / {long}")
            aliases[short] = long
    for s in lines:
        if s.startswith(("P  ", "999")):
            continue
        code, net, ref, pin = s[:3], s[3:17].strip(), s[20:26].strip(), s[27:31].strip()
        point = re.search(r"A(\d{2})X([+-]\d{6})Y([+-]\d{6})", s)
        need(point and code in {"027", "307", "317", "327", "367"}, f"Unsupported IPC record: {s}")
        diameter = int(s[33:37]) if s[32] == "D" else 0
        link = re.search(r"L\d{2}L\d{2}", s)
        yield IpcRecord(code, aliases.get(net, net), ref, pin, int(point[2]), int(point[3]), diameter, point[1], link[0] if link else "")


def ipc(board, data, no_connects):
    """Match all terminals, via spans and accessibility records at the IPC file's own precision."""
    import pcbnew as pcb

    expected = Counter()
    access = {pcb.F_Cu: "01", pcb.B_Cu: "04"}
    layer = {pcb.F_Cu: "01", pcb.In1_Cu: "02", pcb.In2_Cu: "03", pcb.B_Cu: "04"}

    def site(obj):
        x, y = xy(obj.GetPosition())
        return quantized(x, 2540), quantized(y, 2540)

    for fp in board.GetFootprints():
        for pad in fp.Pads():
            drill = pad.GetDrillSize().x
            code = "367" if pad.GetAttribute() == pcb.PAD_ATTRIB_NPTH else ("317" if drill else "327")
            face = "00" if drill else ("01" if pad.IsOnLayer(pcb.F_Cu) else "04")
            expected[code, pad.GetNetname() or "N/C", fp.GetReference(), pad.GetNumber()[:4], *site(pad),
                     quantized(drill, 2540), face, ""] += 1
    for via in board.GetTracks():
        if not isinstance(via, pcb.PCB_VIA):
            continue
        ends = (via.TopLayer(), via.BottomLayer())
        blind = ends != (pcb.F_Cu, pcb.B_Cu)
        face = next(access[l] for l in ends if l in access) if blind else "00"
        link = "".join("L" + layer[l] for l in ends) if blind else ""
        expected["307" if blind else "317", via.GetNetname(), "VIA", "", *site(via),
                 quantized(via.GetDrillValue(), 2540), face, link] += 1
        if blind:
            expected["027", via.GetNetname(), "VIA", "", *site(via), 0, face, ""] += 1

    actual = Counter(ipc_records(data))
    equal_rows(actual, expected, "IPC net, terminal, XY, drill, access or span")
    expected_nc = set(no_connects.values())
    terminal_ids = {(site.ref, site.pin): site.net for site in actual if site.code in {"317", "327"} and site.ref != "VIA"}
    for pin, name in no_connects.items():
        need(terminal_ids.get(pin) == name, f"IPC does not reproduce explicit schematic NC {pin}: {name}")
    return {"records": actual.total(), "records_by_type": dict(sorted(Counter(k[0] for k in actual.elements()).items())),
            "named_nets": len({k[1] for k in actual} - {"N/C"} - expected_nc), "declared_no_connects": len(expected_nc), "coordinate_resolution_mm": .00254}


def outline(board, data):
    """Compare actual routing centerlines, including the two rear-notch arcs and their handedness."""
    import pcbnew as pcb

    actual, expected, ref_points = Counter(), Counter(), Counter()
    need("%FSLAX46Y46*%" in data and "%MOMM*%" in data, "Unsupported outline Gerber units")
    for item in board.GetDrawings():
        if item.GetLayer() != pcb.Edge_Cuts:
            continue
        a, b = xy(item.GetStart()), xy(item.GetEnd())
        ref_points.update((a, b))
        ends = tuple(sorted((a, b)))
        if item.GetShapeStr() == "Line":
            expected["line", *ends] += 1
        else:
            need(item.GetShapeStr() == "Arc", "Unsupported board-edge primitive")
            center = xy(item.GetCenter())
            orient = item.GetArcAngle().AsDegrees()
            # The board Y axis points down. Positive CAD sweep is clockwise after Y inversion.
            expected["arc", *ends, center, (orient > 0) == (a == ends[0])] += 1
    mode, pos = "line", None
    for line in data.splitlines():
        if line in ("G01*", "G02*", "G03*"):
            mode = {"G01*": "line", "G02*": "cw", "G03*": "ccw"}[line]
        elif line.startswith("X"):
            m = re.fullmatch(r"X(-?\d+)Y(-?\d+)(?:I(-?\d+)J(-?\d+))?D0([12])\*", line)
            need(m, f"Unrecognized outline coordinate: {line}")
            point = int(m[1]), int(m[2])
            if m[5] == "1":
                ends = tuple(sorted((pos, point)))
                if mode == "line":
                    actual["line", *ends] += 1
                else:
                    center = pos[0] + int(m[3]), pos[1] + int(m[4])
                    actual["arc", *ends, center, (mode == "cw") == (pos == ends[0])] += 1
            pos = point
    equal_rows(actual, expected, "Board edge centerline")
    need(all(degree == 2 for degree in ref_points.values()), "Board profile has open or branched vertices")
    neighbors = {}
    for key in actual:
        a, b = key[1:3]
        neighbors.setdefault(a, []).append(b)
        neighbors.setdefault(b, []).append(a)
    connected, todo = set(), [next(iter(neighbors))]
    while todo:
        vertex = todo.pop()
        if vertex not in connected:
            connected.add(vertex)
            todo.extend(neighbors[vertex])
    need(len(connected) == len(neighbors), "Board profile has multiple loops")
    xs, ys = zip(*ref_points)
    return {"closed_loops": 1, "lines": sum(v for k, v in actual.items() if k[0] == "line"),
            "arcs": sum(v for k, v in actual.items() if k[0] == "arc"),
            "centerline_bounds_mm": [min(xs) / 1e6, min(ys) / 1e6, max(xs) / 1e6, max(ys) / 1e6]}
