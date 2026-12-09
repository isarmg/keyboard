"""Draw the stock KRCONN connector, its single terminal row and its four shield anchors from the actual board and STEP."""
from pathlib import Path

import cadquery as cq
import matplotlib.pyplot as plt
import pcbnew
from shapely.geometry import Polygon
from shapely.ops import unary_union

import hardware_design as design
from . import drawing
from .model.step import exact_bounds
from .inspection.usb_tails import LAND_ORDER


CONTACT = "#c99a37"
TIN = "#596f7c"
FRONT_STAKE = "#855e92"
REAR_STAKE = "#a45435"
INSULATOR = "#334753"
INNER_SHELL = "#acbbc2"
OUTER_SHELL = "#758d9a"


def polygons(shape):
    """Return polygons within possibly disconnected intersections."""
    if shape.is_empty:
        return []
    if shape.geom_type == "Polygon":
        return [shape]
    if shape.geom_type in ("MultiPolygon", "GeometryCollection"):
        return [p for part in shape.geoms for p in polygons(part)]
    return []


def fill(ax, shape, color):
    for poly in polygons(shape):
        drawing.shape_patch(ax, poly.exterior.coords, [w.coords for w in poly.interiors],
                            color, width=.42)


def copper_area(pad):
    def coordinates(chain):
        return [design.pcb_to_case(pcbnew.ToMM(p.x), pcbnew.ToMM(p.y))
                for p in (chain.CPoint(i) for i in range(chain.PointCount()))]
    poly = pad.GetEffectivePolygon(pcbnew.F_Cu)
    return unary_union([Polygon(coordinates(poly.COutline(i)),
                                [coordinates(poly.CHole(i,j)) for j in range(poly.HoleCount(i))])
                        for i in range(poly.OutlineCount())])


def section_area(shape, z):
    """Read exact STEP sections; discretize their wires only for the plotted 2D regions."""
    cut = cq.Workplane("XY", origin=(0,0,z)).newObject([shape]).section().val()
    def ring(wire):
        vertices, _ = wire.sample(.001)
        return [(v.x,v.y) for v in vertices]
    return unary_union([Polygon(ring(f.outerWire()),[ring(w) for w in f.innerWires()])
                        for f in cut.Faces()])


def upper_projection(shape):
    vertices, triangles = shape.tessellate(.008,.12)
    projected = []
    for face in triangles:
        poly = Polygon([(vertices[i].x,vertices[i].y) for i in face])
        if poly.area > 1e-9:
            projected.append(poly)
    return unary_union(projected)


def pad_center(pad):
    p = pad.GetPosition()
    return design.pcb_to_case(pcbnew.ToMM(p.x), pcbnew.ToMM(p.y))


def export_soldering(pcb, board, output):
    usb = design.USB
    socket = drawing.placed_usb(board)
    footprint = board.FindFootprintByReference("J1")
    lands = [p for p in footprint.Pads() if p.IsOnLayer(pcbnew.F_Cu) and p.GetNumber()]
    terminals = sorted((p for p in lands if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD),
                       key=lambda pad: pad_center(pad)[0])
    shield = [p for p in lands if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
    rows = {round(pad_center(p)[1], 5) for p in terminals}
    if (tuple(p.GetNumber() for p in terminals) != LAND_ORDER or len(rows) != 1
            or len(shield) != 4 or len(socket["J1_contacts"].Solids()) != 16):
        raise ValueError("Expected 16 continuous conductors, 12 ordered SMT lands and four shield stakes")
    rear_y, = rows
    pins = exact_bounds(socket["J1_contacts"])
    front_names = ("J1_front_left", "J1_front_right")
    rear_names = ("J1_fork_left", "J1_fork_right")
    outer = exact_bounds(cq.Compound.makeCompound([socket[k] for k in (*front_names,*rear_names)]))
    limits = (outer.xmin-1.1, outer.xmax+1.1, min(rear_y,pins.ymin)-1.3, usb.tongue_y+1)
    local = drawing.region(pcb,limits[0]-.2,limits[1]+.2,limits[2]-.2,limits[3]+.2)
    section_z = design.BOARD_TOP_Z - .04
    board_area = section_area(local, section_z)
    for name in (*front_names, *rear_names):
        metal_in_board = section_area(socket[name], section_z)
        if metal_in_board.area <= .005 or metal_in_board.intersection(board_area).area > .0001:
            raise ValueError(f"{name}: the finished anchor and the physical PCB hole do not match")
    pads = [(pad,copper_area(pad).intersection(board_area)) for pad in terminals+shield]
    if any(area.is_empty for _, area in pads):
        raise ValueError("A receptacle copper land lies entirely outside the finished laminate")
    fig = drawing.sheet(f"Atelier65  /  精睿 {usb.mpn} 焊接与装配",
                        "按原厂图重构的母座 STEP、KiCad 正面焊盘和裸板 STEP 实体。+Y 朝键盘外侧，单位 mm。")
    colors = {"J1_midplate":"#ad9d83", "J1_housing":INSULATOR,"J1_contacts":CONTACT,
              "J1_shell":INNER_SHELL, "J1_outer_shell":OUTER_SHELL,
              **dict.fromkeys(front_names, FRONT_STAKE), **dict.fromkeys(rear_names, REAR_STAKE)}
    ax = drawing.panel(fig,(.055,.535,.42,.30),limits,"原厂半包母座  ·  四处壳脚","XY",True)
    for name,color in colors.items():
        fill(ax,upper_projection(socket[name]),color)
    ax = drawing.panel(fig,(.525,.535,.42,.30),limits,"正面铜盘与四个镀槽  ·  俯视","XY",True)
    fill(ax,board_area,drawing.BOARD)
    for pad, area in pads:
        if pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
            color = CONTACT
        else:
            color = FRONT_STAKE if pad.GetNumber() in ("SH3", "SH4") else REAR_STAKE
        fill(ax, area, color)

    xl, xr = pad_center(terminals[0])[0], pad_center(terminals[-1])[0]
    row_limits = (xl-.75,xr+.75,rear_y-1.42,rear_y+.93)
    ax = drawing.panel(fig,(.054,.164,.48,.235),row_limits,
                       "焊尾与铜盘  ·  顺序取自主板元件面","XY",True)
    fill(ax,board_area,"#deebe3")
    for pad, area in pads:
        if pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
            fill(ax,area,CONTACT)
            x,y = pad_center(pad)
            ax.text(x,y-.84,pad.GetNumber().replace("_","/"),ha="center",va="center",
                    fontsize=7.4,color=drawing.INK,rotation=62)
    tail_sections = section_area(socket["J1_contacts"],design.BOARD_TOP_Z+usb.mount_standoff+.03)
    fill(ax,tail_sections,TIN)
    drills = {p.GetNumber(): tuple(sorted((pcbnew.ToMM(p.GetDrillSize().x),
                                              pcbnew.ToMM(p.GetDrillSize().y)))) for p in shield}
    if drills["SH1"] != drills["SH2"] or drills["SH3"] != drills["SH4"]:
        raise ValueError("The two front or two rear plated slot sizes differ")
    fw, fl = drills["SH3"]
    rw, rl = drills["SH1"]
    drawing.note(fig,.60,.382,[f"单排 12 个电气焊盘中心位于机壳 Y={rear_y:.2f}。",
                               "金色为正面铜盘，蓝灰为焊尾实体在铜面上方 0.03 处的截面。",
                               "16 个焊尾落在 12 盘；4 个宽铜盘各承接两个焊尾。",
                               f"紫色前脚焊入两只 {fw:.2f} × {fl:.2f} 槽，棕色后脚焊入两只 {rw:.2f} × {rl:.2f} 槽。",
                               f"槽尺寸为镀后成品值，宽、长各 ±0.05，主板正面 Z={design.BOARD_TOP_Z:.2f}，插合轴心 Z={usb.center_z:.2f}。"])
    drawing.note(fig,.056,.085,["正面板图由裸板在铜面下 0.04 处剖切。钢壳固定脚上的焊锡与槽壁润湿须在首件实测。",
                               "原厂图舌尖至插合止面 4.45。首件逐针量通断，再以两个朝向检验 USB 数据与插合。"])
    output = Path(output)
    fig.savefig(output/"Atelier65-USB-soldering.pdf",metadata={"CreationDate":None})
    fig.savefig(output/"Atelier65-USB-soldering.png",dpi=153)
    plt.close(fig)
