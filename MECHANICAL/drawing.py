"""Export Atelier65 CNC drawing sheets from housing STEP, drilled PCB STEP and KiCad copper."""
import argparse
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import cadquery as cq
import matplotlib
matplotlib.use("Agg")
from matplotlib import font_manager
from matplotlib import pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.path import Path as PlotPath
from matplotlib.patches import PathPatch
import pcbnew as k
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import hardware_design as design

INK = "#213946"
SECONDARY = "#506670"
METAL = "#aebfc4"
BASE = "#8399a2"
BOARD = "#347e6c"
COPPER = "#99712b"
ACCENT = "#b45432"
BACKGROUND = "#fafbf9"


def configure_font(path):
    if path:
        font_manager.fontManager.addfont(str(path))
        family = font_manager.FontProperties(fname=str(path)).get_name()
    else:
        candidates = ["Noto Sans CJK SC", "Noto Sans SC", "Noto Sans CJK JP", "Microsoft YaHei", "PingFang SC"]
        available = {f.name for f in font_manager.fontManager.ttflist}
        family = next((name for name in candidates if name in available), None)
        if not family:
            raise ValueError("Install a Chinese font or supply --font PATH")
    plt.rcParams.update({"font.family": family, "pdf.fonttype": 42, "axes.unicode_minus": False})


def sheet(title, sub):
    fig = plt.figure(figsize=(16.54, 11.69), facecolor=BACKGROUND)
    fig.text(.052, .947, title, size=24, weight="bold", color=INK)
    fig.text(.053, .907, sub, size=11, color=SECONDARY)
    return fig


def panel(fig, box, limits, title, plane="XY", grid=False):
    ax = fig.add_axes(box, facecolor=BACKGROUND)
    ax.set_xlim(*limits[:2])
    ax.set_ylim(*limits[2:])
    ax.set_aspect("equal")
    ax.set_title(title, loc="left", pad=10, color=INK, size=12, weight="bold")
    if grid:
        ax.set_xlabel(f"{plane[0]}  (mm)", color=SECONDARY, fontsize=8)
        ax.set_ylabel(f"{plane[1]}  (mm)", color=SECONDARY, fontsize=8)
        ax.tick_params(labelsize=7, colors=SECONDARY)
        ax.set_axisbelow(True)
        ax.grid(color="#d8dfdb", lw=.5)
        for sp in ax.spines.values():
            sp.set_color("#bfcbc9")
    else:
        ax.axis("off")
    return ax


def note(fig, x, y, lines):
    for i, line in enumerate(lines):
        fig.text(x, y-i*.038, line, size=10, color=INK)


def shape_patch(ax, outside, holes, color, stroke=INK, width=.55, opacity=1):
    polygon = orient(Polygon(outside, holes), sign=1.)
    points, codes = [], []
    for ring in (polygon.exterior, *polygon.interiors):
        coords = list(ring.coords)
        points.extend(coords)
        codes.extend([PlotPath.MOVETO] + [PlotPath.LINETO]*(len(coords)-2) + [PlotPath.CLOSEPOLY])
    ax.add_patch(PathPatch(PlotPath(points, codes), facecolor=color, edgecolor=stroke,
                           lw=width, alpha=opacity))


PLANES = {"XY": ((0,0,1), (1,0,0), (0,1)), "XZ": ((0,1,0), (1,0,0), (0,2)),
          "YZ": ((1,0,0), (0,1,0), (1,2))}


def draw_face(ax, face, plane="XY", color=METAL, stroke=INK, width=.55):
    i, j = PLANES[plane][2]

    def ring(wire):
        points, _ = wire.sample(.007)
        return [(p.toTuple()[i], p.toTuple()[j]) for p in points]

    outside = ring(face.outerWire())
    if len(set(outside)) >= 3:
        holes = [p for w in face.innerWires() if len(set(p := ring(w))) >= 3]
        shape_patch(ax, outside, holes, color, stroke, width)


def section(ax, shape, plane, position, color=METAL, stroke=INK, width=.55):
    normal, xd, _ = PLANES[plane]
    origin = tuple(n*position for n in normal)
    cut = cq.Workplane(cq.Plane(origin=origin, xDir=xd, normal=normal)).newObject([shape]).section().val()
    for face in cut.Faces():
        draw_face(ax, face, plane, color, stroke, width)


def region(shape, x0, x1, y0, y1):
    return shape.intersect(cq.Solid.makeBox(x1-x0, y1-y0, 12, (x0, y0, -1)))


def callout(ax, label, at, to, color=INK):
    ax.annotate(label, at, to, fontsize=8, color=color, ha="left", va="center",
                arrowprops={"arrowstyle": "-", "lw": .7, "color": color}, zorder=5)


def dimension(ax, a, b, label, text):
    ax.annotate("", b, a, arrowprops={"arrowstyle": "<->", "color": ACCENT, "lw": .85, "shrinkA": 0, "shrinkB": 0})
    ax.text(*text, label, fontsize=8, ha="center", va="bottom", color=ACCENT)


def clip_lengths():
    switch = design.SWITCH
    # Each S-shaped shoulder has two equal arcs; each arc accounts for half the depth.
    half_depth = switch.clip_relief / 2
    arc_run = math.sqrt(half_depth * (2 * switch.shoulder_radius - half_depth))
    overall = switch.clip_land_length + 4 * arc_run
    end_margin = (switch.clip_land_length - switch.plate_lug_span) / 2
    return overall, end_margin


def switches_page(upper):
    fig = sheet("Atelier65  /  轴孔定位板", "上壳成品尺寸，单位 mm。后壁朝 +Y。青色轴号的卡扣沿 X，其余沿 Y。")
    top = max((f for f in upper.Faces() if abs(f.BoundingBox().zmin-design.STOCK_TOP) < 1e-5
               and f.BoundingBox().zlen < 1e-5), key=lambda f:f.Area())
    ax = panel(fig, (.05,.50,.90,.36), (-2,273,-3,102), "上壳顶面  ·  SW1–SW68")
    draw_face(ax, top)
    for ref, x, y, direction in design.key_sites():
        ax.text(x, y, ref, ha="center", va="center", size=6, color=BOARD if direction=="X" else SECONDARY)
    ax = panel(fig, (.06,.10,.38,.32), (134.5,155.5,39.5,60.5), "SW36 轴孔与四段相切圆弧")
    draw_face(ax, top)
    dimension(ax, (137.9,41.3), (152.1,41.3), "14.20 ±0.02", (145,41.45))
    callout(ax, "R1.00 ±0.03", (151.81,56.81), (147,59.25), ACCENT)
    switch = design.SWITCH
    overall, margin = clip_lengths()
    note(fig, .52, .385, ["轴孔对边 14.20 ±0.02，四角 R1.00 ±0.03。", "轴卡扣处板厚 1.20 ±0.03，底面 Z=6.50。",
                           f"凯华图 KHA-PG1353S-001 同侧两凸耳外跨 {switch.plate_lug_span:.2f}，单耳宽 {switch.plate_lug_width:.2f}。",
                           f"68 轴全深平直段 {switch.clip_land_length:.2f}，相对两凸耳每端名义余量 {margin:.2f}。",
                           f"单侧退让 {switch.clip_relief:.2f}，含两端 R{switch.shoulder_radius:.2f} 过渡总长约 {overall:.2f}。",
                           "成品表面处理后检验。首件逐轴核对卡入、回弹与拔出。"])
    return fig


def chassis_page(upper, base, pcb):
    fig = sheet("Atelier65  /  合壳、侧壁与指示灯", "装配剖面采用上下壳和裸 PCB 的 STEP 实体。灰色为机壳，绿色为主板。")
    ax = panel(fig, (.05,.54,.90,.30), (-2,273,-2,101), "底板沉头孔与支承台")
    section(ax, base, "XY", .03, BASE)
    for i,(x,y) in enumerate(design.screw_sites(), 1):
        ax.text(x+2.5,y+.8,f"H{i}",fontsize=7,color="white")
    for box, limits, plane, position, title in [
        ((.05,.22,.28,.24), (73,84,-.6,8.2), "YZ", 21.50, "H1  ·  X=21.50"),
        ((.365,.22,.27,.24), (129.7,141.3,-.6,8.2), "XZ", 97., "USB-C 后侧壁  ·  Y=97.00"),
        ((.675,.22,.27,.24), (17,26,-.6,8.2), "XZ", design.INDICATOR.y, "出光孔与沉孔  ·  Y=59.50")]:
        ax = panel(fig, box, limits, title, plane)
        for item, color in ((upper,METAL), (base,BASE), (pcb,BOARD)):
            section(ax, item, plane, position, color)
    note(fig,.052,.166,["M1.6 × 0.35，上壳底孔 Ø1.25。","底壳通孔 Ø1.90，90° 沉头 Ø3.15。","支承台 Ø3.70，顶面 Z=3.30。"])
    usb = design.USB
    note(fig,.365,.166,[f"成品最小通孔 {usb.opening_width:.2f} × {usb.opening_height:.2f}，R{usb.opening_radius:.2f}。",
                        "Ø2.50 刀具精铣，去毛刺；轮廓法向向外 0 至 0.03。","PCB 两侧各留 0.50；口面与外壁齐平。"])
    note(fig,.675,.166,["外侧出光孔 Ø2.00，内侧同心沉孔 Ø2.60。","孔肩 Z=5.50，基面 Z=4.20。","孔轴 X=21.50、Y=59.50。"])
    return fig


def pcb_pads(ax, board, bounds, *, include_ref=None):
    x0,x1,y0,y1 = bounds
    parts = {}
    for fp in board.GetFootprints():
        p = fp.GetPosition()
        x,y = design.pcb_to_case(k.ToMM(p.x),k.ToMM(p.y))
        ref = fp.GetReference()
        if ref != include_ref and (not (x0-2<x<x1+2 and y0-2<y<y1+2) or ref.startswith(("SW","H"))):
            continue
        parts[ref] = (x,y)
        for pad in fp.Pads():
            if not pad.IsOnLayer(k.F_Cu) or pad.GetAttribute() == k.PAD_ATTRIB_NPTH:
                continue
            poly = pad.GetEffectivePolygon(k.F_Cu)
            for i in range(poly.OutlineCount()):
                def coords(chain):
                    return [design.pcb_to_case(k.ToMM(chain.CPoint(j).x), k.ToMM(chain.CPoint(j).y))
                            for j in range(chain.PointCount())]
                outside = coords(poly.COutline(i))
                holes = [coords(poly.CHole(i,j)) for j in range(poly.HoleCount(i))]
                shape_patch(ax,outside,holes,ACCENT if ref in ("C1","C26","C102") else COPPER, "none", 0)
    offsets = {"C1": (-3.3,2.1), "C26": (-2.4,-2.2), "C102": (-4.0,-2.2), "U1": (3.,2.5), "U3": (-1.,3.1),
               "U4": (1.8,2.2), "U5": (-3.4,1.4), "Y1": (1.4,-2.4)}
    for ref, (dx,dy) in offsets.items():
        if ref in parts:
            x,y = parts[ref]
            callout(ax, ref, (x,y), (x+dx,y+dy), ACCENT if ref in ("C1","C26","C102") else INK)
    return parts


def controller_page(upper, pcb, board):
    spec = design.CONTROLLER
    x0,x1,y0,y1 = spec.bounds()
    cx,cy = (x0+x1)/2, (y0+y1)/2
    solid = region(upper,106,158,57,99)
    board_local = region(pcb,106,158,57,99)
    fig = sheet("Atelier65  /  主控腔与四个轴座",
                "Z=5.70 平面切过上壳。第二图按同一整机坐标叠加 KiCad 原生正面焊盘，橙色标出 C1、C26 和 C102。")
    limits = (106.5,156.5,58.,98.)
    picks = {ref:(x,y) for ref,x,y,_ in design.key_sites() if ref in spec.switches}
    for pos, title, draw_pads in [((.058,.407,.413,.427), "上壳实际开口与四个轴心",False),
                                  ((.538,.407,.413,.427), "同一截面与主板正面焊盘",True)]:
        ax = panel(fig,pos,limits,title,grid=True)
        section(ax,solid,"XY",5.70)
        if draw_pads:
            parts = pcb_pads(ax,board,limits)
        else:
            for ref,(x,y) in picks.items():
                ax.plot(x,y,"+",color=BOARD,ms=6)
                ax.text(x+.75,y+.45,ref,color=BOARD,fontsize=8)
            dimension(ax,(x0,cy),(x1,cy),f"{x1-x0:.2f}",(cx,cy+.35))
            dimension(ax,(cx,y0),(cx,y1),f"{y1-y0:.2f}",(cx+2.15,cy-5.2))
    for pos, plane, height, limits2, title in [
        ((.055,.155,.414,.14), "XZ", cy, (113.,156.,2.4,8.2), f"左右剖面  ·  Y={cy:.2f}"),
        ((.536,.155,.414,.14), "YZ", cx, (58.,97.,2.4,8.2), f"前后剖面  ·  X={cx:.2f}")]:
        ax = panel(fig,pos,limits2,title,plane,True)
        section(ax,solid,plane,height)
        section(ax,board_local,plane,height,BOARD)
    coords = "    ".join(f"{n}  ({parts[n][0]:.2f}, {parts[n][1]:.2f})" for n in ("C1","C26","C102") if n in parts)
    note(fig,.055,.078,[f"腔中心 ({cx:.2f}, {cy:.2f})，刀路 {x1-x0:.2f} × {y1-y0:.2f}、四角 R{spec.radius:.2f}。基面 Z={design.PCB_POCKET_Z:.2f}，腔顶 Z={spec.ceiling_z:.2f}。",
                        f"器件中心采用整机坐标。{coords}"])
    return fig


def clip_detail(upper):
    switch = design.SWITCH
    _, cx, cy, _ = next(s for s in design.key_sites() if s[0] == "SW36")
    wall = cy + switch.opening/2
    outer = wall + switch.clip_relief
    half = switch.plateau_half_length
    lug_half = switch.plate_lug_span / 2
    overall, margin = clip_lengths()
    solid = region(upper,cx-10,cx+10,cy-10,cy+10)
    fig = sheet("Atelier65  /  轴卡扣槽与 USB 侧壁",
                "灰色区域取自本版上壳 STEP。卡扣槽的平直段、单侧退让及肩部半径适用于全部 68 个轴位。")
    ax = panel(fig,(.07,.50,.44,.275),(cx-8.1,cx+8.1,wall-1.5,outer+1.8),
               "SW36 卡扣槽  ·  Z=6.38",grid=True)
    section(ax,solid,"XY",6.38)
    dimension(ax,(cx-half,outer+.66),(cx+half,outer+.66),f"全深段 {switch.clip_land_length:.2f}",(cx,outer+.70))
    ax.plot([cx-half,cx-half],[outer,outer+.68],color=ACCENT,lw=.6)
    ax.plot([cx+half,cx+half],[outer,outer+.68],color=ACCENT,lw=.6)
    dimension(ax,(cx-lug_half,wall-1.03),(cx+lug_half,wall-1.03),
              f"凸耳外跨 {switch.plate_lug_span:.2f}",(cx,wall-.98))
    for sign in (-1, 1):
        endpoint = cx + sign * lug_half
        ax.plot([endpoint, endpoint-sign*switch.plate_lug_width], [wall-.35]*2,
                lw=2, color=BOARD, solid_capstyle="butt")
        ax.plot([endpoint, endpoint], [wall-.35,wall-1.03], lw=.6, color=BOARD)
    ax = panel(fig,(.59,.50,.32,.275),(cx+half-.60,cx+half+1.55,wall-.4,outer+.48),
               "右肩放大  ·  两段相切圆弧",grid=True)
    section(ax,solid,"XY",6.38)
    ax.plot([cx+half-.55,cx+half+1.45],[wall,wall],color=BOARD,lw=.75,ls="--")
    dimension(ax,(cx+half-.32,wall),(cx+half-.32,outer),f"{switch.clip_relief:.2f}",(cx+half-.14,wall+.16))
    callout(ax,"R0.50 / R0.50",(cx+half+.43,wall+.25),(cx+half+.55,outer+.30),ACCENT)
    ax = panel(fig,(.08,.13,.38,.22),(cy+4,cy+11,4.0,8.15),"卡台轴向剖面  ·  X=145.00","YZ",True)
    section(ax,solid,"YZ",cx)
    callout(ax,"卡台底面 Z=6.50",(outer-.20,design.CLIP_SEAT_Z),(outer+.70,7.15))
    ax = panel(fig,(.55,.13,.40,.22),(129.5,141.5,1.5,7.9),"USB-C 后侧壁通孔  ·  Y=97.00","XZ",True)
    section(ax,upper,"XZ",97.)
    callout(ax,f"R{design.USB.opening_radius:.2f}",(139.75,4.86),(138.10,6.61),ACCENT)
    note(fig,.07,.063,[f"绿色标线为凯华 KHA-PG1353S-001 图纸中的凸耳宽度 {switch.plate_lug_width:.2f}。平直段每端留 {margin:.2f}，含两端相切过渡总长约 {overall:.2f}。",
                       f"卡台成品厚度 1.20 ±0.03，USB-C 侧壁通孔 {design.USB.opening_width:.2f} × {design.USB.opening_height:.2f}。"])
    return fig


def stabilizer_page(upper):
    g = design.STABILIZER
    fig = sheet("Atelier65  /  空格键平衡器窗口", "从主板侧到键帽侧依次剖切左侧窗口。右侧窗口在相同高度使用同一轮廓。")
    x = g.centers_x[0]
    lim = (x-5.0,x+5.0,3.1,21.0)
    local = region(upper,x-6,x+6,2.5,22.)
    layers = [(4.70,"下入口"),((g.guide_bottom_z+g.guide_top_z)/2,"T 形导向壁"),(7.00,"上插入口")]
    for i,(z,label) in enumerate(layers):
        ax = panel(fig,(.08+i*.31,.33,.22,.48),lim,f"{label}  ·  Z={z:.2f}",grid=True)
        section(ax,local,"XY",z)
    note(fig,.066,.21,["下入口 7.50 × 14.90。","四角 R0.50，起铣面 Z=4.20。"])
    note(fig,.38,.21,[f"主体 {g.guide_width:.2f} × {g.guide_length:.2f}，八角 R{g.corner_radius:.2f}。",
                       f"+Y 单级短端宽 {g.tongue_width:.2f}、伸出 {g.tongue_extension:.2f}。",
                       f"导向壁从 Z={g.guide_bottom_z:.2f} 延伸到 {g.guide_top_z:.2f}。"])
    note(fig,.69,.21,[f"上口 {g.top_width:.2f} × {g.top_length:.2f}。","中心 Y=12.00，四角 R0.40。"])
    return fig


def stabilizer_ends(upper):
    g = design.STABILIZER
    z = (g.guide_bottom_z+g.guide_top_z)/2
    fig = sheet("Atelier65  /  两个导向窗口的短端",f"上壳 STEP 同高截面 Z={z:.2f} mm。两个短端都朝 +Y，灰色为金属，空白为开口。")
    for i,x in enumerate(g.centers_x):
        solid = region(upper,x-5.5,x+5.5,14.0,21.5)
        ax = panel(fig,(.080+i*.48,.29,.365,.43),(x-4.5,x+4.5,15.1,20.6),f"窗口中心 X={x:.2f}",grid=True)
        section(ax,solid,"XY",z)
        dimension(ax,(x-g.tongue_width/2,19.9),(x+g.tongue_width/2,19.9),f"{g.tongue_width:.2f}",(x,19.94))
    note(fig,.08,.16,[f"主体宽 {g.guide_width:.2f}、长 {g.guide_length:.2f}。短端总伸出 {g.tongue_extension:.2f}，每个转角 R{g.corner_radius:.2f}。"])
    return fig


def usb_assembly_detail(upper, base, pcb, board):
    """Section the housing and native connector STEP at the port and solder joints."""
    from MECHANICAL.model.assembly import add_usb
    from MECHANICAL.model.step import model_leaves

    usb = design.USB
    j1 = cq.Assembly(name="USB")
    footprint = board.FindFootprintByReference("J1")
    add_usb(j1, footprint, Path(board.GetFileName()))
    socket = dict(model_leaves(j1))
    colors = {"J1_shell":"#8c9caa", "J1_fork_left":"#bd6641", "J1_fork_right":"#bd6641",
              "J1_insert":"#394755", "J1_tongue":"#394755", "J1_contacts":"#d3a647"}
    local = [(region(upper,127,144,85,100), METAL), (region(base,127,144,85,100), BASE),
             (region(pcb,127,144,85,100), BOARD)]
    solids = local + [(shape,colors[name]) for name,shape in socket.items()]
    fig = sheet("Atelier65  /  USB-C 装配剖面",
                f"{usb.mpn}   ·   机壳、主板和母座 STEP 的同位剖切   ·   单位 mm")
    ax = panel(fig,(.06,.49,.42,.30),(86.0,100.4,-.8,8.6),
               f"沿插接方向  ·  X={usb.x:.2f}", "YZ", True)
    for shape, color in solids:
        section(ax,shape,"YZ",usb.x,color)
    ax.axvline(usb.outer_y,ls="--",lw=.72,c=ACCENT)
    callout(ax,"口面齐平",(usb.outer_y,usb.center_z),(96.4,7.9),ACCENT)
    callout(ax,"平底板后缘",(usb.base_edge_y,1.30),(90.0,.45))
    # Cut inside the tunnel where both the metal shell and the contact tongue are present.
    middle_y = (2*usb.inner_y+usb.outer_y)/3
    ax = panel(fig,(.55,.49,.40,.30),(129.0,142.,-.8,8.6),
               f"成品侧壁孔  ·  Y={middle_y:.2f}","XZ",True)
    for shape, color in solids:
        section(ax,shape,"XZ",middle_y,color)
    # The indicated point is on the upper-right quarter circle of the cut.
    r = usb.opening_radius
    dx = usb.opening_width/2 - r + r/math.sqrt(2)
    dz = usb.opening_height/2 - r + r/math.sqrt(2)
    callout(ax,f"R{r:.2f}",(usb.x+dx,usb.center_z+dz),(138.3,7.25),ACCENT)
    ax = panel(fig,(.065,.10,.41,.29),(129.0,142.,86.6,94.3),
               "焊端俯视  ·  F.Cu 焊盘与 J1 端子","XY",True)
    board_top = design.PCB_SEAT_Z+design.BOARD_THICKNESS
    section(ax,local[2][0],"XY",board_top-.02,BOARD)
    pcb_pads(ax,board,(129.0,142.,86.6,94.3),include_ref="J1")
    for name,shape in socket.items():
        section(ax,shape,"XY",board_top+.05,colors[name])
    for name, offset in (("J1_fork_left",-1.4),("J1_fork_right",.34)):
        b = socket[name].BoundingBox()
        callout(ax,"固定耳",((b.xmin+b.xmax)/2,b.ymin+.70),(b.xmin+offset,87.1),"white")
    note(fig,.55,.365,[f"成品最小孔 {usb.opening_width:.2f} × {usb.opening_height:.2f}，孔角 R{r:.2f}。",
                       "Ø2.50 刀具精铣，去毛刺后全孔法向向外 0 至 0.03。",
                       "灰蓝为金属壳，深灰为绝缘体，黄色为端子。",
                       "绿色为主板，棕色为接地固定耳。",
                       f"PCB 侧壁单边留 {usb.side_clearance:.2f}，根部留 {usb.root_clearance:.2f}。"])
    return fig


def render(output, upper, base, pcb, board):
    pages = (
        (switches_page, (upper,), None),
        (chassis_page, (upper, base, pcb), None),
        (controller_page, (upper, pcb, board), "controller-pocket"),
        (stabilizer_page, (upper,), "stabilizer-window"),
        (stabilizer_ends, (upper,), "stabilizer-slots"),
    )
    with PdfPages(output / "Atelier65-case-machining.pdf") as document:
        for make_figure, args, image in pages:
            fig = make_figure(*args)
            document.savefig(fig)
            if image:
                fig.savefig(output / f"Atelier65-{image}.png", dpi=153)
            plt.close(fig)
    fig = usb_assembly_detail(upper,base,pcb,board)
    fig.savefig(output / "Atelier65-USB-port-section.png", dpi=153)
    plt.close(fig)
    fig = clip_detail(upper)
    fig.savefig(output / "Atelier65-usb-and-clip-detail.png", dpi=153)
    plt.close(fig)


def keycap_drawing(cap_dir, destination):
    from MECHANICAL.keycaps import TRAVEL, cap_path
    from MECHANICAL.inspection.keycap_outline import read_outlines
    from MECHANICAL.model import components

    caps = {u: cq.importers.importStep(str(cap_path(cap_dir, u))).val() for u in (1, 3)}
    artwork = read_outlines(design.FRONT_LAYOUT)
    ivory, slider, fixed = "#e8d7b2", "#68aba3", "#aebfc4"
    fig = plt.figure(figsize=(11.8, 8), facecolor=BACKGROUND)
    fig.text(.07, .94, "Atelier65   /   iOS G4 键帽", size=24, weight="bold", color=INK)
    fig.text(.07, .895, "成品 STEP 顶视与轴心剖面　·　单位 mm", size=11, color=SECONDARY)
    ax = panel(fig, (.07,.54,.86,.30), (-12,77,-11,12), "顶视　／　虚线为原稿 G4 轮廓")
    for units, x in ((1, 0), (3, 45)):
        body = caps[units].translate((x,0,0))
        top = max(body.Faces(), key=lambda f: f.Center().z)
        draw_face(ax, top, color=ivory, width=1.0)
        xy = artwork[units].points
        ax.plot(x + xy[:,0], xy[:,1], color=ACCENT, dashes=(4, 3), linewidth=.8)
        bounds = body.BoundingBox()
        ax.text(x, 0, f"{units}u   {bounds.xlen:.2f} × {bounds.ylen:.2f}",
                ha="center", va="center", size=10, color=INK)

    ax = panel(fig, (.07,.265,.86,.215), (-12,46,-2.7,8.7), "1u 轴心横剖　／　装在 PG1353 上")
    for x, travel, label in ((0,0,"释放"), (29,TRAVEL,"全按下")):
        for body, dz, color in ((components.switch_housing(),0,fixed), (components.stem(),-travel,slider),
                                (caps[1],components.KEYCAP_SKIRT_Z-travel,ivory)):
            section(ax, body.translate((x,0,dz)), "XZ", 0, color=color)
        ax.text(x + 10, 3.0, label, fontsize=9, color=SECONDARY)
    skirt_length = caps[3].BoundingBox().zmax  # Standalone parts use the skirt lip as Z0.
    ax = panel(fig, (.07,.085,.86,.12), (-30,30,-.9,skirt_length+1),
               f"3u 长向中心剖面　／　垂直裙边 {skirt_length:.2f} mm")
    section(ax, caps[3], "XZ", 0, color=ivory, width=.85)
    fig.text(.07,.047, "米色　键帽　　 青色　活动轴心　　 灰色　固定轴壳", size=10, color=SECONDARY)
    fig.savefig(destination, dpi=170, facecolor=BACKGROUND)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upper", type=Path, default=HERE / "STP/ATELIER65_UPPER.stp")
    parser.add_argument("--base", type=Path, default=HERE / "STP/ATELIER65_BASE.stp")
    parser.add_argument("--board", type=Path, default=HERE.parent / "PCB/Atelier65-F446-1k.kicad_pcb")
    parser.add_argument("--bare-board", type=Path, default=HERE / "review/Atelier65-Bare-PCB.step")
    parser.add_argument("--keycap-dir", type=Path, help="Include the inspection view of both finished keycap STEP files.")
    parser.add_argument("--output", type=Path, default=HERE / "review")
    parser.add_argument("--font", type=Path)
    args = parser.parse_args()
    configure_font(args.font)
    upper, base, bare = (cq.importers.importStep(str(path)).val() for path in
                         (args.upper, args.base, args.bare_board))
    pcb = bare.translate((0, design.CASE_Y_DATUM, design.PCB_SEAT_Z))
    board = k.LoadBoard(str(args.board))
    args.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output) as directory:
        temporary = Path(directory)
        render(temporary, upper, base, pcb, board)
        if args.keycap_dir:
            keycap_drawing(args.keycap_dir, temporary / "Atelier65-keycap-geometry.png")
        for file in temporary.iterdir():
            file.replace(args.output / file.name)


if __name__ == "__main__":
    main()
