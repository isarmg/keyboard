"""Build a separate KiCad candidate by simplifying ordinary outer-layer signal paths.

Uses KiCad 10's pcbnew and Shapely 2. By default the Atelier65 key, indicator,
enable and reset signals are eligible. Repeat --net with shell-style patterns
to choose other ordinary signals. Keep timing-constrained nets out of the
selection. The project and its custom rules are used while refilling zones.
"""

import argparse
from collections import defaultdict
from dataclasses import dataclass
from fnmatch import fnmatchcase
from itertools import pairwise
import json
import math
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

import pcbnew as k
from shapely import STRtree, union_all
from shapely.geometry import LineString, Point, Polygon, box


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from progress.tools.routing_metrics import line_interval


DEFAULT_NETS = ('KEY_[0-9][0-9]', 'KEY_LED_A_[0-9][0-9]', 'CAPS_LED',
                'LED_A', 'BL_EN', 'NRST', 'BOOT0', 'SWDIO')
PROTECTED = re.compile(r'(^|_)(GND|VBUS|VCC|VDD|VSS|VIN|VOUT|VCAP\d*|'
                       r'\d+V\d*|USB|PORT|CC\d+|HSE|LSE|CLK|SWCLK|XTAL|D[PN]|'
                       r'DQS|DDR|LVDS|RF|ANT)(_|$)|(_[PN]|[+-])$', re.I)
OUTER = (k.F_Cu, k.B_Cu)
EPS = .00001


def mmxy(point):
    return (k.ToMM(point.x), k.ToMM(point.y))


def point(xy):
    return k.VECTOR2I(*(k.FromMM(v) for v in xy))


def polygon(contours):
    def ring(line):
        return [mmxy(line.CPoint(n)) for n in range(line.PointCount())]
    return union_all([Polygon(ring(contours.COutline(i)),
                              [ring(contours.CHole(i, j)) for j in range(contours.HoleCount(i))])
                      for i in range(contours.OutlineCount())])


def copper(item, layer):
    contours = k.SHAPE_POLY_SET()
    item.TransformShapeToPolygon(contours, layer, 0, k.FromMM(.001), k.ERROR_OUTSIDE)
    return polygon(contours)


@dataclass
class Obstacle:
    shape: object
    uid: str = ''
    net: str = ''
    ends: tuple = ()


class LayerIndex:
    def __init__(self, fixed):
        self.fixed = fixed
        self.tree = STRtree([ob.shape for ob in fixed])
        self.new = []

    def near(self, path, reach):
        yield from (self.fixed[i] for i in self.tree.query(path, predicate='dwithin', distance=reach))
        yield from (ob for ob in self.new if path.distance(ob.shape) <= reach)


def obstacle_index(board, layer, tracks):
    fixed = []
    for t in tracks:
        if not t.IsOnLayer(layer):
            continue
        straight = type(t) is k.PCB_TRACK
        ends = (mmxy(t.GetStart()), mmxy(t.GetEnd())) if straight else ()
        fixed.append(Obstacle(copper(t, layer), t.m_Uuid.AsString(), t.GetNetname(), ends))
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.IsOnLayer(layer):
                fixed.append(Obstacle(copper(pad, layer), net=pad.GetNetname()))
            if pad.HasDrilledHole():
                hole = pad.GetEffectiveHoleShape()
                seg = hole.GetSeg()
                a, b = mmxy(seg.A), mmxy(seg.B)
                axis = Point(a) if a == b else LineString((a, b))
                fixed.append(Obstacle(axis.buffer(k.ToMM(hole.GetWidth()) / 2 + .001)))
        if fp.GetPadCount() > 12:
            bb = fp.GetBoundingBox(False, False)
            fixed.append(Obstacle(box(*mmxy(bb.GetOrigin()), *mmxy(bb.GetEnd())).buffer(.35)))
        for graphic in fp.GraphicalItems():
            if graphic.IsOnLayer(layer):
                fixed.append(Obstacle(copper(graphic, layer)))
    for drawing in board.GetDrawings():
        if drawing.IsOnLayer(layer):
            fixed.append(Obstacle(copper(drawing, layer)))
    for zone in board.Zones():
        if zone.IsOnLayer(layer) and (zone.GetIsRuleArea() and zone.GetDoNotAllowTracks()
                                     or zone.IsTeardropArea()):
            fixed.append(Obstacle(polygon(zone.Outline())))
    perimeter = k.SHAPE_POLY_SET()
    if not board.GetBoardPolygonOutlines(perimeter, False):
        raise ValueError('A closed board outline is required')
    outline = polygon(perimeter)
    fixed.append(Obstacle(outline.boundary))
    return LayerIndex(fixed), outline


def paths(a, b):
    """The two shortest 45-degree routes between endpoints, in integer nanometres."""
    ax, ay = (k.FromMM(v) for v in a)
    bx, by = (k.FromMM(v) for v in b)
    dx, dy = bx - ax, by - ay
    diagonal = min(abs(dx), abs(dy))
    if diagonal == 0 or abs(dx) == abs(dy):
        yield (a, b)
        return
    sx = diagonal if dx > 0 else -diagonal
    sy = diagonal if dy > 0 else -diagonal
    for x, y in ((ax + sx, ay + sy), (bx - sx, by - sy)):
        yield (a, (k.ToMM(x), k.ToMM(y)), b)


def turn_ok(a, b, c):
    u, v = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
    return u[0]*v[0] + u[1]*v[1] >= .70710 * math.hypot(*u) * math.hypot(*v)


def chains(tracks):
    """Walk constant-width native segments between branches, width changes and path ends."""
    adjacent = defaultdict(list)
    for t in tracks:
        adjacent[mmxy(t.GetStart())].append(t)
        adjacent[mmxy(t.GetEnd())].append(t)
    anchors = [p for p, ts in adjacent.items()
               if len(ts) != 2 or ts[0].GetWidth() != ts[1].GetWidth()]
    visited = set()
    for start in sorted(anchors):
        for first in adjacent[start]:
            t, points, members = first, [start], []
            while t.m_Uuid.AsString() not in visited:
                visited.add(t.m_Uuid.AsString())
                a, b = mmxy(t.GetStart()), mmxy(t.GetEnd())
                end = b if a == points[-1] else a
                points.append(end)
                members.append(t)
                around = adjacent[end]
                if len(around) != 2 or around[0].GetWidth() != around[1].GetWidth():
                    break
                t = next((q for q in around if q.m_Uuid.AsString() != t.m_Uuid.AsString()), t)
            if len(members) >= 4:
                yield points, members


def feasible(old, new, omitted, index, outline, width, net, reach):
    # The old and new paths share endpoints and width. A new connection to an
    # interior crossing or SMT land, or loss of one, invalidates the replacement.
    a, b = new.coords[0], new.coords[-1]
    margin = width / 2 + .004
    if not outline.covers(new):
        return False
    neighbourhood = old.union(new)
    for ob in index.near(neighbourhood, reach + margin):
        if ob.uid in omitted:
            continue
        prev, after = old.distance(ob.shape), new.distance(ob.shape)
        if min(prev, after) <= margin:
            if ob.net != net or not ({a, b} & set(ob.ends)):
                return False
            # The exception is just the junction. No new overlap with the
            # remote portion of an already attached lead is permissible.
            joins = [Point(p).buffer(2*width+.015) for p in ob.ends if p in (a, b)]
            remainder = ob.shape.difference(union_all(joins))
            if not remainder.is_empty and min(old.distance(remainder), new.distance(remainder)) <= margin:
                return False
        elif after + EPS < min(prev, reach + margin):
            return False
    return True


def simplify(board, layer, net, tracks, index, outline, reach):
    removed = added = 0
    saved = 0.
    # Build every chain before removing native objects from KiCad's ownership.
    for points, members in list(chains(tracks)):
        # Leave both original terminal segments in place, including pad/via
        # escapes. Also leave an original segment between independent changes.
        i = 1
        while i + 2 < len(members):
            best = None
            for j in range(min(i + 9, len(members) - 1), i + 1, -1):
                old = LineString(points[i:j+1])
                if not old.is_simple or points[i] == points[j]:
                    continue
                for path in paths(points[i], points[j]):
                    line = LineString(path)
                    saving = old.length - line.length
                    fewer = j-i - (len(path)-1)
                    if fewer < 0 or saving < -EPS or (saving < .05 and fewer == 0):
                        continue
                    if not turn_ok(points[i-1], path[0], path[1]) or not turn_ok(path[-2], path[-1], points[j+1]):
                        continue
                    score = saving + .025 * fewer
                    if best and score <= best[0]:
                        continue
                    group = members[i:j]
                    ids = {t.m_Uuid.AsString() for t in group}
                    width = k.ToMM(group[0].GetWidth())
                    if feasible(old, line, ids, index, outline, width, net, reach):
                        best = score, j, path, saving
            if not best:
                i += 1
                continue
            _, end, path, saving = best
            for a, b in pairwise(path):
                t = k.PCB_TRACK(board)
                t.SetLayer(layer)
                t.SetWidth(members[i].GetWidth())
                t.SetNetCode(members[i].GetNetCode())
                t.SetStart(point(a))
                t.SetEnd(point(b))
                board.Add(t)
                index.new.append(Obstacle(copper(t, layer), t.m_Uuid.AsString(), net, (a,b)))
                added += 1
            for t in members[i:end]:
                board.RemoveNative(t)
                removed += 1
            saved += saving
            i = end + 1
    return removed, added, saved


def overlapping_runs(tracks):
    """Separate positive-length overlaps from ordinary endpoint-to-endpoint routing."""
    run = []
    frontier = None
    for lo, hi, track in sorted(tracks, key=lambda row: row[:2]):
        if frontier is not None and lo >= frontier:
            if len(run) > 1:
                yield run
            run = []
            frontier = None
        run.append((lo, hi, track))
        frontier = hi if frontier is None else max(frontier, hi)
    if len(run) > 1:
        yield run


def deduplicate(board, patterns):
    """Maintain maximum existing width and all original junction coordinates."""
    groups = defaultdict(list)
    report = {}
    for t in board.GetTracks():
        if (type(t) is not k.PCB_TRACK or t.IsLocked() or t.GetParentGroup() or t.HasSolderMask()
                or t.GetTeardropsEnabled() or not t.GetNetname() or not any(fnmatchcase(t.GetNetname(), p) for p in patterns)):
            continue
        interval = line_interval(tuple(t.GetStart()), tuple(t.GetEnd()))
        if interval:
            line, (lo, hi) = interval
            groups[t.GetNetname(), t.GetLayer(), line].append((lo, hi, t))

    for (net, _, _), items in groups.items():
        for run in overlapping_runs(items):
            positions, originals = {}, {}
            for lo, hi, t in run:
                a, b = sorted((tuple(t.GetStart()), tuple(t.GetEnd())))
                positions[lo], positions[hi] = a, b
                originals[t.m_Uuid.AsString()] = t
            old_length = sum(math.dist(positions[lo], positions[hi]) for lo, hi, _ in run)
            unique_length = 0
            added = 0
            for lo, hi in pairwise(sorted(positions)):
                covering = [(a, b, t) for a, b, t in run if a <= lo and b >= hi]
                width = max(t.GetWidth() for _, _, t in covering)
                a, b = positions[lo], positions[hi]
                unique_length += math.dist(a, b)
                existing = next((t for x, y, t in covering
                                 if (x, y) == (lo, hi) and t.GetWidth() == width), None)
                if existing is not None:
                    del originals[existing.m_Uuid.AsString()]
                    continue
                template = next(t for _, _, t in covering if t.GetWidth() == width)
                t = template.Duplicate()
                t.SetStart(k.VECTOR2I(*a))
                t.SetEnd(k.VECTOR2I(*b))
                board.Add(t)
                added += 1
            for t in originals.values():
                board.RemoveNative(t)
            row = report.setdefault(net, {'removed_segments': 0, 'added_segments': 0, 'saved_mm': 0.})
            row['removed_segments'] += len(originals)
            row['added_segments'] += added
            row['saved_mm'] += (old_length - unique_length) / 1e6
    for row in report.values():
        row['saved_mm'] = round(row['saved_mm'], 6)
    return report


def design(board, patterns, reach):
    all_tracks = list(board.GetTracks())
    plane_nets = {z.GetNetname() for z in board.Zones() if not z.GetIsRuleArea()}
    report = {}
    # Index real copper on both sides before invalidating any native objects.
    indices = {l: obstacle_index(board, l, all_tracks) for l in OUTER}
    groups = defaultdict(list)
    for t in all_tracks:
        n, layer = t.GetNetname(), t.GetLayer()
        if (type(t) is k.PCB_TRACK and layer in OUTER and n and n not in plane_nets
                and not PROTECTED.search(n) and any(fnmatchcase(n, p) for p in patterns)
                and t.GetNetClassName() == 'Default' and not t.IsLocked() and not t.GetParentGroup()
                and not t.HasSolderMask() and t.GetWidth() >= k.FromMM(.12)):
            groups[layer, n].append(t)
    before = defaultdict(float)
    for t in all_tracks:
        if not isinstance(t, k.PCB_VIA):
            before[t.GetNetname()] += k.ToMM(t.GetLength())
    for (layer, net), tracks in sorted(groups.items()):
        removed, added, saving = simplify(board, layer, net, tracks, *indices[layer], reach)
        if removed:
            row = report.setdefault(net, {'before_mm': round(before[net], 6), 'removed_segments': 0,
                                          'added_segments': 0, 'saved_mm': 0.})
            row['removed_segments'] += removed
            row['added_segments'] += added
            row['saved_mm'] = round(row['saved_mm'] + saving, 6)
            row['after_mm'] = round(row['before_mm'] - row['saved_mm'], 6)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('board', type=Path)
    parser.add_argument('--output', type=Path, help='new .kicad_pcb file; defaults to a sibling named -optimized')
    parser.add_argument('--net', action='append', help='eligible ordinary digital signal pattern (repeatable)')
    parser.add_argument('--deduplicate', action='store_true',
                        help='only remove coincident centerlines on matched nets on any copper layer; '
                             'retain the existing copper width profile and all segment endpoints')
    parser.add_argument('--interactive', action='store_true',
                        help='choose which matching signal nets to optimize before writing the separate candidate')
    args = parser.parse_args()
    src = args.board.resolve()
    out = (args.output or src.with_stem(src.stem + '-optimized')).resolve()
    if not src.is_file() or src.suffix != '.kicad_pcb' or out.suffix != '.kicad_pcb' or out == src:
        parser.error('supply an existing .kicad_pcb and a distinct candidate filename')
    board = k.LoadBoard(str(src))
    # Preserve the existing distance to each nearby object up to the local
    # constraint envelope. Include literal upper bounds from custom design rules.
    units = {'mm': 1, 'mil': .0254, 'in': 25.4, 'um': .001}
    rules = src.with_suffix('.kicad_dru')
    lengths = re.findall(r'(\d*\.?\d+)\s*(mm|mil|in|um)\b', rules.read_text() if rules.exists() else '')
    reach = max(3.0, k.ToMM(board.GetDesignSettings().GetBiggestClearanceValue()),
                *(float(n)*units[u] for n,u in lengths))
    out.parent.mkdir(parents=True, exist_ok=True)
    report_path = out.with_suffix('.routing.json')
    outputs = {out, report_path}
    companions = []
    for ext in ('.kicad_pro', '.kicad_dru'):
        source = src.with_suffix(ext)
        if source.is_file():
            companions.append((source, out.with_suffix(ext)))
            outputs.add(out.with_suffix(ext))
    if any(p.exists() for p in outputs):
        parser.error('a candidate or companion output already exists; choose a new filename')
    patterns = args.net or DEFAULT_NETS
    if args.interactive:
        lengths = defaultdict(float)
        for t in board.GetTracks():
            n = t.GetNetname()
            if (type(t) is k.PCB_TRACK and n and any(fnmatchcase(n, p) for p in patterns)
                    and (args.deduplicate or (t.GetLayer() in OUTER and not PROTECTED.search(n)))):
                lengths[n] += k.ToMM(t.GetLength())
        for n in sorted(lengths):
            print(f'{n:24} {lengths[n]:10.3f} mm')
        selected = input('Nets, separated by commas (Enter = all listed, q = cancel): ').strip()
        if selected.lower() == 'q':
            return
        if selected:
            names = [n.strip() for n in selected.split(',')]
            unknown = set(names) - lengths.keys()
            if unknown:
                parser.error('unknown or ineligible nets: ' + ', '.join(sorted(unknown)))
            patterns = names
    report = deduplicate(board, patterns) if args.deduplicate else design(board, patterns, reach)
    # Fill with the source project still attached, so its net classes and rules apply.
    with TemporaryDirectory(dir=out.parent) as temporary:
        stage = Path(temporary)
        k.ZONE_FILLER(board).Fill(board.Zones())
        if not k.SaveBoard(str(stage/out.name), board):
            raise OSError('KiCad could not write the candidate PCB')
        (stage/report_path.name).write_text(json.dumps({'source':src.name, 'width_units':'mm',
            'mode': 'coincident-centerlines' if args.deduplicate else 'simplify',
            'obstacle_distance_ceiling_mm':reach, 'nets':report},indent=2)+'\n')
        for source, dest in companions:
            (stage/dest.name).write_bytes(source.read_bytes())
        # Publish the board last; an interrupted write cannot expose a partial PCB.
        published = []
        try:
            for p in sorted(outputs, key=lambda p: p == out):
                os.link(stage/p.name, p)
                published.append(p)
        except OSError:
            for p in published:
                p.unlink(missing_ok=True)
            raise
    print(f'{out}   {len(report)} nets   {sum(d["saved_mm"] for d in report.values()):.3f} mm saved')


if __name__ == '__main__':
    main()
