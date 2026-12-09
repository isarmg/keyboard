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


def note(fig, x, y, lines, spacing=.038):
    for i, line in enumerate(lines):
        fig.text(x, y-i*spacing, line, size=10, color=INK)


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
    ax = panel(fig, (.05,.50,.90,.36), (-2,273,-3,102), "上壳顶面  ·  SW1–SW70")
    draw_face(ax, top)
    for ref, x, y, direction in design.key_sites():
        ax.text(x, y, ref, ha="center", va="center", size=6, color=BOARD if direction=="X" else SECONDARY)
    ax = panel(fig, (.06,.10,.38,.32), (134.5,155.5,39.5,60.5), "SW36 轴孔与四段相切圆弧")
    draw_face(ax, top)
    dimension(ax, (137.9,41.3), (152.1,41.3), "14.20 ±0.02", (145,41.45))
    callout(ax, "R1.00 ±0.03", (151.81,56.81), (147,59.25), ACCENT)
    switch = design.SWITCH
    overall, margin = clip_lengths()
    note(fig, .52, .385, ["轴孔对边 14.20 ±0.02，四角 R1.00 ±0.03。", f"轴卡扣处板厚 {design.STOCK_TOP - design.CLIP_SEAT_Z:.2f} ±0.03，底面 Z={design.CLIP_SEAT_Z:.2f}。",
                           f"凯华图 KHA-PG1353S-001 同侧两凸耳外跨 {switch.plate_lug_span:.2f}，单耳宽 {switch.plate_lug_width:.2f}。",
                           f"70 轴全深平直段 {switch.clip_land_length:.2f}，相对两凸耳每端名义余量 {margin:.2f}。",
                           f"单侧退让 {switch.clip_relief:.2f}，含两端 R{switch.shoulder_radius:.2f} 过渡总长约 {overall:.2f}。",
                           "成品表面处理后检验。首件逐轴核对卡入、回弹与拔出。"])
    return fig


def chassis_page(upper, base, pcb):
    fig = sheet("Atelier65  /  合壳、侧壁与指示灯", f"成品机壳高 {design.STOCK_TOP:.2f} mm，以外底面为 Z0。灰色为上下壳 STEP 截面，绿色为主板。")
    ax = panel(fig, (.05,.54,.90,.30), (-2,273,-2,101), "底板沉头孔")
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
    from MECHANICAL.model import base as base_spec
    from MECHANICAL.model.upper import CLAMP_BORE, PILOT_DEPTH, PILOT_FLOOR_Z
    usb = design.USB
    note(fig,.052,.195,["M1.6 × 0.35–6H，完整牙深 2.55–2.58。",
                        f"Ø1.25 平底盲孔深 {PILOT_DEPTH:.2f}，底面 Z={PILOT_FLOOR_Z:.2f}。",
                        f"底壳 Ø{base_spec.BORE_DIAMETER:.2f} 通孔，Ø{base_spec.COUNTERSINK_DIAMETER:.2f} × 90° 沉头。",
                        f"螺钉孔无下圆台；PCB 背面名义 Z={design.PCB_SEAT_Z:.2f}。",
                        f"上环光孔 Ø{CLAMP_BORE:.2f}（+0.05/0），螺牙入口 Z={design.PCB_POCKET_Z:.2f}。",
                        "上壳外圈下基准至已锁钉尖 5.95–6.25。",
                        "锁紧扭矩按首件试验确定。"],spacing=.026)
    note(fig,.365,.195,[f"导向孔 {usb.opening_width:.2f} × {usb.opening_height:.2f}，R{usb.opening_radius:.2f}，深 {usb.guide_depth:.2f}。",
                        f"导向中心 Z={usb.center_z:.2f}，内缘 Y={usb.guide_end_y:.2f}。",
                        f"罩前缘 Y={usb.shroud_y:.2f}，与导向内缘相距 {usb.guide_end_y-usb.shroud_y:.2f}。",
                        f"成品导向孔加工面允许偏差 ±{usb.machined_profile_tolerance:.2f}。",
                        "侧壁截面提供插头导向，四个原件壳脚焊入主板。",
                        f"母座下方保留完整平底，内面 Z={design.BASE_TOP:.2f}。",
                        f"两侧壳脚及导片的板背焊锡峰高不超过 {usb.finished_stake_solder_height:.2f}。"],spacing=.026)
    note(fig,.675,.195,["外侧出光孔 Ø2.00，内侧同心沉孔 Ø2.60。",
                        f"孔肩 Z={design.INDICATOR.ceiling_z:.2f}，基面 Z={design.PCB_POCKET_Z:.2f}。",
                        "灯孔轴 X=21.50、Y=59.50。",
                        f"平底厚 {design.BASE_TOP:.2f}，周圈止口 Z={design.BASE_RECESS_Z:.2f}。",
                        f"止口名义余量 {design.BASE_RECESS_Z-design.BASE_TOP:.2f}。",
                        "开关及焊点的 210 处底板浅槽见第 4 页。"],spacing=.026)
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
    cut_z = spec.inspection_z
    fig = sheet("Atelier65  /  主控腔与四个轴座",
                f"Z={cut_z:.2f} 平面切过上壳。第二图按同一整机坐标叠加 KiCad 原生正面焊盘，橙色标出 C1、C26 和 C102。")
    limits = (106.5,156.5,58.,98.)
    picks = {ref:(x,y) for ref,x,y,_ in design.key_sites() if ref in spec.switches}
    for pos, title, draw_pads in [((.058,.407,.413,.427), "上壳实际开口与四个轴心",False),
                                  ((.538,.407,.413,.427), "同一截面与主板正面焊盘",True)]:
        ax = panel(fig,pos,limits,title,grid=True)
        section(ax,solid,"XY",cut_z)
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
    cut_z = design.CLIP_SEAT_Z - .12
    fig = sheet("Atelier65  /  轴卡扣槽与 USB 侧壁",
                "灰色区域取自本版上壳 STEP。卡扣槽的平直段、单侧退让及肩部半径适用于全部 70 个轴位。")
    ax = panel(fig,(.07,.50,.44,.275),(cx-8.1,cx+8.1,wall-1.5,outer+1.8),
               f"SW36 卡扣槽  ·  Z={cut_z:.2f}",grid=True)
    section(ax,solid,"XY",cut_z)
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
    section(ax,solid,"XY",cut_z)
    ax.plot([cx+half-.55,cx+half+1.45],[wall,wall],color=BOARD,lw=.75,ls="--")
    dimension(ax,(cx+half-.32,wall),(cx+half-.32,outer),f"{switch.clip_relief:.2f}",(cx+half-.14,wall+.16))
    callout(ax,"R0.50 / R0.50",(cx+half+.43,wall+.25),(cx+half+.55,outer+.30),ACCENT)
    ax = panel(fig,(.08,.13,.38,.22),(cy+4,cy+11,4.0,8.15),"卡台轴向剖面  ·  X=145.00","YZ",True)
    section(ax,solid,"YZ",cx)
    callout(ax,f"卡台底面 Z={design.CLIP_SEAT_Z:.2f}",(outer-.20,design.CLIP_SEAT_Z),(outer+.70,design.CLIP_SEAT_Z+.65))
    ax = panel(fig,(.55,.13,.40,.22),(129.5,141.5,1.5,7.9),"USB-C 后侧壁通孔  ·  Y=97.00","XZ",True)
    section(ax,upper,"XZ",97.)
    port = design.USB
    corner_offset = port.opening_radius * (1 - 1 / math.sqrt(2))
    leader = (port.x + port.opening_width/2 - corner_offset, port.center_z + port.opening_height/2 - corner_offset)
    callout(ax,f"R{port.opening_radius:.2f}",leader,(138.10,port.center_z+2.91),ACCENT)
    note(fig,.07,.063,[f"绿色标线为凯华 KHA-PG1353S-001 图纸中的凸耳宽度 {switch.plate_lug_width:.2f}。平直段每端留 {margin:.2f}，含两端相切过渡总长约 {overall:.2f}。",
                       f"卡台成品厚度 1.20 ±0.03，USB-C 侧壁通孔 {design.USB.opening_width:.2f} × {design.USB.opening_height:.2f}。"])
    return fig


def bottom_row_page(upper, base, pcb, films):
    keys = {ref: (x, y) for ref, x, y, _ in design.key_sites()}
    refs = (("SW69", "Space"), ("SW61", "PgUp"), ("SW70", "PgDn"))
    centers = [keys[ref] for ref, _ in refs]
    cy = centers[0][1]
    left, right = centers[0][0] - 11, centers[-1][0] + 11
    limits = (left, right, cy-10, cy+10)
    fig = sheet("Atelier65  /  底排三个轴位与底壳避让",
                "上壳、裸板、底壳和两层绝缘膜取同一组装配坐标。单位 mm。")
    for (position, title, shape, color, z) in (
            ((.065,.56,.425,.24),"上壳轴孔与轴心",upper,METAL,design.STOCK_TOP-.01),
            ((.55,.56,.39,.24),"主板焊孔与定位孔",pcb,BOARD,design.PCB_SEAT_Z+.40),
            ((.065,.234,.425,.23),"底板浅槽开口  ·  顶面下 0.04",base,BASE,design.BASE_TOP-.04)):
        ax = panel(fig,position,limits,title,grid=True)
        section(ax,shape,"XY",z,color)
        if shape is upper:
            for (ref,label),(x,y) in zip(refs,centers):
                ax.plot(x,y,"+",color=BOARD,ms=5)
                ax.text(x,y+2.5,f"{ref} {label}",ha="center",size=7,color=INK)

    cut = panel(fig,(.55,.25,.39,.20),(left,right,-.5,8.1),
                f"底板、膜与主板的横剖  ·  Y={cy:.2f}","XZ",True)
    section(cut,base,"XZ",cy,BASE)
    section(cut,pcb,"XZ",cy,BOARD)
    for name, color in (("Top insulation film","#d3a53c"),("Bottom insulation film","#52a4b8")):
        section(cut,films[name],"XZ",cy,color,stroke=color,width=.3)
    section(cut,upper,"XZ",cy)
    relief = design.BASE_RELIEFS
    note(fig,.065,.175,[f"70 个中心柱避让 Ø{relief.post_diameter:.2f}，140 个焊点避让 Ø{relief.solder_diameter:.2f}。",
                         f"均由底板内面 Z={design.BASE_TOP:.2f} 铣深 {relief.depth:.2f}，槽底 Z={relief.floor_z:.2f}，槽底不另倒圆。"])
    note(fig,.55,.175,[f"主板背面 Z={design.PCB_SEAT_Z:.2f}，正面 Z={design.BOARD_TOP_Z:.2f}。",
                        "两膜各厚 0.10（含胶）。黄色为正面、蓝色为背面，膜孔为实际裁切轮廓。"])
    note(fig,.065,.050,[f"空格、PgUp、PgDn 的轴心 X={centers[0][0]:.2f}、{centers[1][0]:.2f}、{centers[2][0]:.2f}。底板外面连续。"])
    return fig


def placed_usb(board):
    from MECHANICAL.model.assembly import located_usb_parts

    return dict(located_usb_parts(board.FindFootprintByReference("J1"),Path(board.GetFileName())))


def usb_assembly_detail(upper, base, pcb, board):
    """Section the housing and native connector STEP at the port and solder joints."""
    from MECHANICAL.model.step import exact_bounds

    usb = design.USB
    footprint = board.FindFootprintByReference("J1")
    socket = placed_usb(board)
    colors = {"J1_shell":"#a9b6c1", "J1_outer_shell":"#6e8290",
              "J1_fork_left":"#bd6641", "J1_fork_right":"#bd6641",
              "J1_front_left":"#9870a1", "J1_front_right":"#9870a1",
              "J1_housing":"#394755", "J1_midplate":"#b9a99b", "J1_contacts":"#d3a647",
              "J1_emi":"#617b88", "J1_locator_left":"#557967", "J1_locator_right":"#557967"}
    local = [(region(upper,127,144,85,100), METAL), (region(base,127,144,85,100), BASE),
             (region(pcb,127,144,85,100), BOARD)]
    solids = local + [(shape,colors[name]) for name,shape in socket.items()]
    lip_y = exact_bounds(socket["J1_shell"]).ymax
    tongue_y = exact_bounds(socket["J1_housing"]).ymax
    if not lip_y < tongue_y < usb.outer_y:
        raise ValueError("The exposed tongue and both housing datums must be behind the aluminum exterior")
    stop_faces = [face for face in socket["J1_housing"].Faces()
                  if exact_bounds(face).ylen < 1e-5 and abs(face.Center().y-usb.stop_y) < .01]
    if not stop_faces:
        raise ValueError("Cannot locate the half-shell mating stop on the actual receptacle model")
    stop_y = max(stop_faces,key=lambda face:face.Area()).Center().y
    nose = (tongue_y + lip_y) / 2
    covered = lip_y - .20
    fig = sheet("Atelier65  /  手机式半包 USB-C 装配剖面",
                f"{usb.mpn}   ·   机壳、主板和按厂图重构的 16 触点母座的同位实体剖切   ·   单位 mm")
    ax = panel(fig,(.055,.548,.43,.292),(86.0,100.5,-.6,8.1),
               f"穿过舌心的纵剖  ·  X={usb.x:.2f}", "YZ", True)
    for shape, color in solids:
        section(ax,shape,"YZ",usb.x,color)
    ax.axvline(usb.outer_y,ls="--",lw=.7,c=ACCENT)
    callout(ax,"机壳入口",(usb.outer_y,5.1),(97.2,7.45),ACCENT)
    callout(ax,"舌尖",(tongue_y,usb.center_z),(94.8,6.65),"#394755")
    callout(ax,"内罩前缘",(lip_y,exact_bounds(socket["J1_shell"]).zmin+.07),(91.2,.4))
    callout(ax,"插合止面",(stop_y,usb.center_z+.83),(88.05,6.65))
    for bounds, y, title in [
        ((.515,.548,.43,.292),nose,"裸露舌片与铝孔"),
        ((.055,.158,.43,.272),covered,"内罩、增强罩与舌片")]:
        ax = panel(fig,bounds,(129.0,142.,-.6,8.1),f"{title}  ·  Y={y:.2f}","XZ",True)
        for shape, color in solids:
            section(ax,shape,"XZ",y,color)
        ax.plot(usb.x,usb.center_z,"+",ms=5,c=ACCENT)
    foot_bounds = exact_bounds(cq.Compound.makeCompound(
        [socket[name] for name in ("J1_front_left","J1_front_right","J1_fork_left","J1_fork_right")]))
    contact_bounds = exact_bounds(socket["J1_contacts"])
    pad_bounds=(foot_bounds.xmin-1.1,foot_bounds.xmax+1.1,contact_bounds.ymin-1.3,foot_bounds.ymax+1.2)
    ax = panel(fig,(.515,.158,.43,.272),pad_bounds,
               "焊端俯视  ·  16 焊尾、12 铜盘、4 壳脚、2 导片","XY",True)
    board_top = design.BOARD_TOP_Z
    section(ax,local[2][0],"XY",board_top-.02,BOARD)
    pcb_pads(ax,board,pad_bounds,include_ref="J1")
    for name,shape in socket.items():
        section(ax,shape,"XY",board_top+usb.mount_standoff+.03,colors[name])
    note(fig,.06,.101,[f"外壁 Y={usb.outer_y:.2f}。舌尖退入 {usb.outer_y-tongue_y:.2f}，内罩前缘退入 {usb.outer_y-lip_y:.2f}，插合中心 Z={usb.center_z:.2f}。",
                        f"厂图舌尖至止面 4.45，壳外面至硬止面 {usb.outer_y-stop_y:.2f}。首件记录两面实际就位深度与锁扣接合。",
                        "灰蓝为双层金属罩，深灰为舌片，金色为端子，青绿为 PCB，棕色为后壳脚，紫色为前壳脚，深绿为小导片。"])
    return fig


def usb_edge_view(upper, pcb, board):
    """Project the mounted part over an actual cross-section of its routed PCB."""
    from matplotlib.patches import Rectangle
    from MECHANICAL.usb_solder_drawing import upper_projection, fill
    from MECHANICAL.model.step import exact_bounds

    u = design.USB
    parts = placed_usb(board)
    tip = exact_bounds(parts['J1_housing']).ymax
    rim = exact_bounds(parts['J1_shell']).ymax
    metal = cq.Compound.makeCompound([parts[n] for n in parts if n.startswith(('J1_front_', 'J1_fork_'))])
    roots = exact_bounds(metal)
    face = exact_bounds(upper).ymax
    fig, ax = plt.subplots(figsize=(10.4, 6.9), facecolor=BACKGROUND)
    fig.subplots_adjust(left=.08, right=.95, bottom=.14, top=.87)
    ax.set_facecolor(BACKGROUND)
    ax.set_aspect('equal')
    ax.set(xlim=(u.x-10.5, u.x+11), ylim=(face+1.4, rim-5.0))
    substrate = pcb.intersect(cq.Solid.makeBox(23, 12, 2, (u.x-11,rim-5.1,design.PCB_SEAT_Z-.1)))
    section(ax, substrate, 'XY', (design.PCB_SEAT_Z+design.BOARD_TOP_Z)/2, BOARD)
    pcb_pads(ax, board, (u.x-8,u.x+8,rim-5,face+1), include_ref='J1')
    for name, color in (('J1_housing','#383f47'), ('J1_contacts','#d5a847'), ('J1_shell','#b7c4cc'),
                        ('J1_outer_shell','#8999a5'), ('J1_emi','#a8b5be')):
        fill(ax, upper_projection(parts[name]), color)
    for key, shape in parts.items():
        if key.startswith(('J1_fork_','J1_front_','J1_locator_')):
            fill(ax, upper_projection(shape), '#806f65')
    ax.add_patch(Rectangle((roots.xmin-.24,rim), roots.xlen+.48,-(rim-roots.ymin)-.27,
                           fill=False, lw=1.6, ls='--', ec='#b83c32'))
    ax.axhline(face, color='#555e64', lw=1.3)
    ax.plot([u.x-4.45,u.x+4.45],[tip,tip],color='#2956ad',lw=2)
    ax.annotate('', (u.x+4.05,tip), (u.x+4.05,face), arrowprops={'arrowstyle':'<->','color':'#2956ad'})
    ax.text(u.x+4.35,(tip+face)/2, f'{face-tip:.2f} mm', va='center', color='#254c93')
    ax.text(u.x-10.2,face+.35, '后壳外表面', va='top', color='#434e55')
    ax.text(u.x-4.4,tip-.22, '舌尖', va='bottom', ha='right', color='#254c93')
    ax.set(xlabel='装配 X (mm)', ylabel='装配 Y (mm)')
    ax.tick_params(labelsize=8)
    fig.suptitle('宇文发 USB-C  /  裸舌片与 PCB 板边', x=.08, ha='left', y=.98, size=18, color=INK)
    fig.text(.08,.035,'青绿为主板实体截面，红框为根部焊接固定区，蓝线为舌尖。图形取自本版 PCB 与装配 STEP。',size=10,color=INK)
    return fig


def render(output, upper, base, pcb, board):
    from MECHANICAL.model.insulation import build_films
    films = build_films(Path(board.GetFileName()))
    pages = (
        (switches_page, (upper,), None),
        (chassis_page, (upper, base, pcb), None),
        (controller_page, (upper, pcb, board), "controller-pocket"),
        (bottom_row_page, (upper, base, pcb, films), "bottom-row"),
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
    fig = usb_edge_view(upper,pcb,board)
    fig.savefig(output / "Atelier65-USB-edge.png", dpi=160)
    plt.close(fig)
    from MECHANICAL.detail_drawing import export_details
    export_details(upper, output)
    from MECHANICAL.usb_solder_drawing import export_soldering
    export_soldering(pcb, board, output)
    from MECHANICAL.usb_pin_drawing import export_pinout
    export_pinout(board, output)
    fig = clip_detail(upper)
    fig.savefig(output / "Atelier65-usb-and-clip-detail.png", dpi=153)
    plt.close(fig)


def keycap_drawing(cap_dir, destination):
    from MECHANICAL.keycaps import TRAVEL, cap_path
    from MECHANICAL.inspection.keycap_outline import read_outlines
    from MECHANICAL.model import components

    cap = cq.importers.importStep(str(cap_path(cap_dir, 1))).val()
    artwork = read_outlines(design.FRONT_LAYOUT)
    ivory, slider, fixed = "#e8d7b2", "#68aba3", "#aebfc4"
    fig = sheet("Atelier65  /  1u iOS G4 键帽",
                "70 个轴位共用的成品 STEP。米色为键帽，青色为活动轴心，灰色为固定轴壳。单位 mm。")
    ax = panel(fig, (.07,.46,.36,.37), (-10.2,10.2,-10.2,10.2), "冠顶外形  ·  虚线为原稿轮廓")
    top = max(cap.Faces(), key=lambda f: f.Center().z)
    draw_face(ax, top, color=ivory, width=1.0)
    xy = artwork[1].points
    ax.plot(xy[:,0], xy[:,1], color=ACCENT, dashes=(4,3), linewidth=.8)
    bounds = cap.BoundingBox()
    ax.text(0,0,f"{bounds.xlen:.2f} × {bounds.ylen:.2f}",ha="center",va="center",color=INK)
    ax = panel(fig, (.54,.46,.39,.37), (-10.2,10.2,-1.5,4.8),
               "独立键帽中心剖面  ·  裙边为 Z0", "XZ", True)
    section(ax, cap, "XZ", 0, color=ivory)
    for i,(travel,label) in enumerate(((0,"释放"),(TRAVEL,"全按下"))):
        ax = panel(fig,(.075+.47*i,.12,.38,.23),(-10.4,10.4,-2.8,9),
                   f"凯华 PG1353 轴心横剖  ·  {label}  {travel:.2f}", "XZ", True)
        for body,dz,color in ((components.switch_housing(),0,fixed),(components.stem(),-travel,slider),
                              (cap,components.KEYCAP_SKIRT_Z-travel,ivory)):
            section(ax,body.translate((0,0,dz)),"XZ",0,color=color)
    fig.savefig(destination, dpi=170, facecolor=BACKGROUND)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upper", type=Path, default=HERE / "STP/ATELIER65_UPPER.stp")
    parser.add_argument("--base", type=Path, default=HERE / "STP/ATELIER65_BASE.stp")
    parser.add_argument("--board", type=Path, default=HERE.parent / "PCB/Atelier65-F446-1k.kicad_pcb")
    parser.add_argument("--bare-board", type=Path, default=HERE / "review/Atelier65-Bare-PCB.step")
    parser.add_argument("--keycap-dir", type=Path, help="Include the inspection view of the finished 1u keycap STEP file.")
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
