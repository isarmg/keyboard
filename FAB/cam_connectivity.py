"""Reconstruct electrical continuity from the delivered copper images and physical drill spans."""
from collections import defaultdict
from itertools import groupby
import math
import re
import warnings

from gerbonara import ExcellonFile, GerberFile
from gerbonara import graphic_primitives as gp
from gerbonara.utils import MM, approximate_arc
from shapely import STRtree, union_all
from shapely.geometry import GeometryCollection, LineString, Point, Polygon

if __package__:
    from .design_population import NC_FILE, nc_order
    from .inspect_cam import ipc_records, need, quantized
else:
    from design_population import NC_FILE, nc_order
    from inspect_cam import ipc_records, need, quantized

# Two independently floating locating holes in the YWF bare PCB. KiCad exports both
# with an empty pad number. Distinguish them by their actual plated-hole site.
LOCATOR_XY_MM = {"P1": (131.40, 10.40), "P2": (139.60, 10.40)}


# Millimetres. Arc chords stay inside the circular shape by at most 0.5 micrometre.
CHORD_ERROR = .0005


def disk_resolution(radius):
    return max(4, math.ceil(math.pi / (4 * math.acos(1 - min(CHORD_ERROR / radius, 1)))))


def polygon(primitive):
    if isinstance(primitive, gp.Circle):
        return Point(primitive.x, primitive.y).buffer(primitive.r, quad_segs=disk_resolution(primitive.r))
    if isinstance(primitive, gp.Line):
        trace = LineString([(primitive.x1, primitive.y1), (primitive.x2, primitive.y2)])
        return trace.buffer(primitive.width / 2, quad_segs=disk_resolution(primitive.width / 2))
    if isinstance(primitive, gp.Arc):
        # Gerbonara 1.5's outline conversion can collapse a round end cap at
        # cardinal angles. Stroke the actual arc centerline and its round ends.
        centerline = list(approximate_arc(primitive.cx, primitive.cy, primitive.x1, primitive.y1,
                                         primitive.x2, primitive.y2, primitive.clockwise,
                                         max_error=CHORD_ERROR / 2))
        radius = primitive.width / 2
        return LineString(centerline).buffer(radius, quad_segs=2 * disk_resolution(radius))
    outline = primitive.to_arc_poly()
    if not any(outline.arc_centers):
        vertices = outline.outline
    else:
        vertices = []
        for start, end, (cw, center) in outline.segments:
            if cw is None:
                vertices.append(start)
            else:
                vertices.extend(list(approximate_arc(*center, *start, *end, cw, max_error=CHORD_ERROR))[:-1])
    shape = Polygon(vertices)
    # KiCad Gerber regions use zero-width return paths to describe holes.
    return shape if shape.is_valid else shape.buffer(0)


def paint(operations):
    result = GeometryCollection()
    for dark, batch in groupby(operations, key=lambda op: op[0]):
        stamp = union_all([shape for _, shape in batch])
        result = result.union(stamp) if dark else result.difference(stamp)
    return result


def artwork_stamps(plot):
    for obj in plot.objects:
        features = list(obj.to_primitives(MM))
        if all(p.polarity_dark == obj.polarity_dark for p in features):
            for p in features:
                yield obj.polarity_dark, polygon(p)
        else:
            # Clear elements inside an aperture make holes in that stamp. They must
            # not erase copper drawn by an earlier, separate flash or trace.
            stamp = paint((p.polarity_dark == obj.polarity_dark, polygon(p)) for p in features)
            yield obj.polarity_dark, stamp


def image(data):
    return paint(artwork_stamps(GerberFile.from_string(data.decode())))


def holes(archive):
    rows = []
    for name in sorted(n for n in archive.namelist() if n.endswith(".drl")):
        text = archive.read(name).decode()
        function = re.search(r"TF\.FileFunction,(NonPlated|Plated),(\d+),(\d+),", text)
        need(function, f"Drill plating and span missing in {name}")
        layers = range(int(function[2]), int(function[3]) + 1)
        with warnings.catch_warnings():
            # KiCad explicitly selects absolute mode after the tool header, common in XNC.
            warnings.filterwarnings("ignore", message=r'.*"G90": G90 header statement found after end of header',
                                    category=SyntaxWarning, module="gerbonara.excellon")
            drill_file = ExcellonFile.from_string(text, filename=name)
        for obj in drill_file.objects:
            primitives = list(obj.to_primitives(MM))
            need(len(primitives) == 1 and isinstance(primitives[0], (gp.Circle, gp.Line)),
                 f"Unsupported drill or slot in {name}")
            primitive = primitives[0]
            if isinstance(primitive, gp.Circle):
                center = Point(primitive.x, primitive.y)
            else:
                center = Point((primitive.x1 + primitive.x2) / 2, (primitive.y1 + primitive.y2) / 2)
            rows.append((center, polygon(primitive), layers, function[1] == "Plated"))
    return rows


class Islands:
    """Merge planar copper components through the barrels of physical plated holes."""
    def __init__(self):
        self.parent = {}
        self.trees = {}

    def add_layer(self, layer, copper):
        pieces = [copper] if copper.geom_type == "Polygon" else list(copper.geoms)
        pieces = [p for p in pieces if p.geom_type == "Polygon" and p.area > 0]
        self.trees[layer] = STRtree(pieces)
        for i in range(len(pieces)):
            self.parent[layer, i] = layer, i

    def root(self, node):
        while self.parent[node] != node:
            self.parent[node] = self.parent[self.parent[node]]
            node = self.parent[node]
        return node

    def join_barrel(self, disk, span):
        touching = []
        for layer in span:
            tree = self.trees[layer]
            for index in tree.query(disk, predicate="intersects"):
                common = tree.geometries[index].boundary.intersection(disk.boundary)
                if common.length > CHORD_ERROR:
                    touching.append((layer, index))
        need(touching, f"Plated drill has no copper on its barrel near {disk.centroid.wkt}")
        first = self.root(touching[0])
        for node in touching[1:]:
            self.parent[self.root(node)] = first
        return touching[0]


def connectivity(fabrication, ipc_data):
    drilled = holes(fabrication)
    islands = Islands()
    counts = {}
    masks = {}
    for name in fabrication.namelist():
        if not name.startswith("Gerber/") or name.endswith(".gbrjob"):
            continue
        data = fabrication.read(name)
        copper = re.search(rb"%TF\.FileFunction,Copper,L(\d+),", data)
        mask = re.search(rb"%TF\.FileFunction,Soldermask,(Top|Bot)\*%", data)
        if copper:
            layer = int(copper[1])
            cuts = union_all([disk for _, disk, span, _ in drilled if layer in span])
            islands.add_layer(layer, image(data).difference(cuts))
            counts[layer] = len(islands.trees[layer].geometries)
        elif mask:
            masks[1 if mask[1] == b"Top" else 4] = image(data)
    need(set(counts) == {1, 2, 3, 4} and set(masks) == {1, 4}, "Missing copper or external mask images")
    barrels, centers, disks, spans = [], [], [], []
    for center, disk, span, plated in drilled:
        if plated:
            barrels.append(islands.join_barrel(disk, span))
            centers.append(center)
            disks.append(disk)
            spans.append(span)
    barrel_tree = STRtree(centers)
    drill_disks = STRtree(disks)

    declared_nc = nc_order(fabrication.read(NC_FILE))
    nc_names = set(declared_nc.values())
    observed_nc = set()
    expected_guides = {(quantized(round(x * 1e6), 2540), quantized(round(-y * 1e6), 2540)): name
                       for name, (x, y) in LOCATOR_XY_MM.items()}
    observed_guides = set()
    assigned = defaultdict(set)
    by_net = defaultdict(set)
    exposed = defaultdict(int)
    ipc_sites = 0
    for site in ipc_records(ipc_data):
        if site.code in {"027", "367"}:  # Secondary description of a blind via or a mechanical NPTH.
            continue
        point = Point(site.x * .00254, site.y * .00254)
        if site.drill:
            # IPC decimal-inches and Excellon metric XY have different rounding grids.
            required_span = (1, 2, 3, 4) if not site.span else tuple(range(int(site.span[1:3]), int(site.span[4:]) + 1))
            hits = [i for i in barrel_tree.query(point, predicate="dwithin", distance=.0026) if tuple(spans[i]) == required_span]
            need(len(hits) == 1, f"IPC terminal {site.ref}.{site.pin} has no unique plated barrel at {point.wkt} / {required_span}")
            node = barrels[hits[0]]
        else:
            layer = int(site.access)
            hits = islands.trees[layer].query(point, predicate="intersects")
            nodes = [(layer, i) for i in hits]
            # A surface terminal center can fall within a plated via-in-pad hole.
            for i in drill_disks.query(point, predicate="intersects"):
                if layer in spans[i]:
                    nodes.append(barrels[i])
            roots = {islands.root(n) for n in nodes}
            need(len(roots) == 1, f"Missing or ambiguous surface copper on L{layer} under {site.ref}.{site.pin} ({site.net})")
            node, = roots
        if site.ref != "VIA":
            for layer in ((1, 4) if site.drill else (int(site.access),)):
                need(masks[layer].covers(point), f"Mask blocks solderable terminal {site.ref}.{site.pin} on L{layer}")
                exposed[layer] += 1
        # A singleton is defined by its schematic flag and exact physical pad ID.
        # Its exported native net name must survive D-356 alias expansion.
        pin = site.ref, site.pin
        if pin == ("J1", "") and site.code == "317" and site.net == "N/C":
            locator = expected_guides.get((site.x, site.y))
            need(locator and locator not in observed_guides, f"Unknown or duplicate unassigned J1 guide at {point.wkt}")
            observed_guides.add(locator)
            net = ("J1 isolated guide", locator)
        elif pin in declared_nc:
            need(pin not in observed_nc and declared_nc[pin] == site.net, f"NC identity mismatch at {pin}: {site.net}")
            observed_nc.add(pin)
            net = ("N/C", *pin)
        else:
            need(site.net not in nc_names and site.net != "N/C" and not site.net.startswith("unconnected-("),
                 f"Unexpected electrical terminal or barrel on an NC net at {pin}: {site.net}")
            net = (site.net,)
        root = islands.root(node)
        assigned[root].add(net)
        by_net[net].add(root)
        ipc_sites += 1
    need(observed_guides == set(LOCATOR_XY_MM), "Missing independently isolated unassigned J1 guide")
    need(observed_nc == set(declared_nc), f"Missing declared NC terminals: {set(declared_nc) - observed_nc}")
    shorts = [sorted(netset) for netset in assigned.values() if len(netset) > 1]
    opens = {k[0]: len(v) for k, v in by_net.items() if len(v) > 1}
    need(not shorts and not opens, f"CAM copper vs IPC electrical mismatch: shorts {shorts[:5]}, open nets {opens}")
    return {"copper_components_after_drilling_by_layer": counts, "plated_barrels": len(barrels),
            "ipc_sites_mapped": ipc_sites, "named_nets": sum(k[0] not in {"N/C", "J1 isolated guide"} for k in by_net),
            "unassigned_isolated_plated_alignment_holes": sorted(observed_guides),
            "isolated_no_connect_terminals": len(observed_nc),
            "isolated_terminal_ids": sorted(f"{ref}.{pin}" for ref, pin in observed_nc),
            "open_nets": opens, "shorted_nets": shorts, "exposed_terminal_centers_by_layer": dict(exposed),
            "arc_chord_error_mm": CHORD_ERROR, "method": "Union Gerber artwork in draw order; subtract actual bores; connect islands only at plated hole walls within their Excellon spans; compare IPC terminals and solder-mask openings."}
