"""Section the YWF solder tails, shield anchors and two locating tabs against the actual laminate."""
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
    lands = [p for p in footprint.Pads() if p.IsOnLayer(pcbnew.F_Cu)]
    terminals = sorted((p for p in lands if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD),
                       key=lambda pad: pad_center(pad)[0])
    plated = [p for p in lands if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
    shield = [p for p in plated if p.GetNumber() in ("SH1","SH2","SH3","SH4")]
    locators = [p for p in plated if p.GetDrillSize().x == p.GetDrillSize().y]
    rows = {round(pad_center(p)[1], 5) for p in terminals}
    if (tuple(p.GetNumber() for p in terminals) != LAND_ORDER or len(rows) != 1
            or len(shield) != 4 or len(locators) != 2):
        raise ValueError("Expected twelve ordered electrical lands, four shield slots and two guide holes")
    rear_y, = rows
    pins = exact_bounds(socket["J1_contacts"])
    front_names = ("J1_front_left", "J1_front_right")
    rear_names = ("J1_fork_left", "J1_fork_right")
    guide_names = ("J1_locator_left", "J1_locator_right")
    outer = exact_bounds(cq.Compound.makeCompound([socket[k] for k in (*front_names,*rear_names)]))
    limits = (outer.xmin-1.1, outer.xmax+1.1, min(rear_y,pins.ymin)-1.3, usb.tongue_y+1)
    local = drawing.region(pcb,limits[0]-.2,limits[1]+.2,limits[2]-.2,limits[3]+.2)
    section_z = design.BOARD_TOP_Z - .04
    board_area = section_area(local, section_z)
    for name in (*front_names, *rear_names, *guide_names):
        metal_in_board = section_area(socket[name], section_z)
        if metal_in_board.area <= .005 or metal_in_board.intersection(board_area).area > .0001:
            raise ValueError(f"{name}: the finished anchor and the physical PCB hole do not match")
    pads = [(pad,copper_area(pad).intersection(board_area)) for pad in terminals+shield+locators]
    if any(area.is_empty for _, area in pads):
        raise ValueError("A receptacle copper land lies entirely outside the finished laminate")
    fig = drawing.sheet(f"Atelier65  /  宇文发 {usb.mpn} 焊接与装配",
                        "母座 STEP 取自 P-TCF-200 Rev. A0 外形重构。板图均为元件面，USB 口朝上，单位 mm。")
    colors = {"J1_midplate":"#ad9d83", "J1_housing":INSULATOR,"J1_contacts":CONTACT,
              "J1_shell":INNER_SHELL, "J1_outer_shell":OUTER_SHELL,
              "J1_emi":"#66808c", **dict.fromkeys(guide_names, "#557967"),
              **dict.fromkeys(front_names, FRONT_STAKE), **dict.fromkeys(rear_names, REAR_STAKE)}
    ax = drawing.panel(fig,(.055,.535,.42,.30),limits,"原厂半包母座  ·  壳脚与导片","XY",True)
    for name,color in colors.items():
        fill(ax,upper_projection(socket[name]),color)
    ax = drawing.panel(fig,(.525,.535,.42,.30),limits,"正面铜盘、四个镀槽与两个定位孔","XY",True)
    fill(ax,board_area,drawing.BOARD)
    for pad, area in pads:
        if pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
            color = CONTACT
        elif pad.GetDrillSize().x == pad.GetDrillSize().y:
            color = "#557967"
        else:
            color = FRONT_STAKE if pad.GetNumber() in ("SH3", "SH4") else REAR_STAKE
        fill(ax, area, color)

    xl, xr = pad_center(terminals[0])[0], pad_center(terminals[-1])[0]
    row_limits = (xl-.75,xr+.75,rear_y-1.42,rear_y+.93)
    ax = drawing.panel(fig,(.054,.164,.48,.235),row_limits,
                       "焊尾与铜盘  ·  顺序取自主板元件面","XY",True)
    fill(ax,board_area,"#deebe3")
    for number,(pad, area) in zip(range(12,0,-1), pads[:len(terminals)]):
        fill(ax,area,CONTACT)
        x,y = pad_center(pad)
        ax.text(x,y-.83,str(number),ha="center",va="center",fontsize=8,color=drawing.INK)
    # The native model contains the exposed mating strips and a separate set of
    # visible solder tails. Section the tail row only so the drawing makes no
    # claim about the manufacturer's undocumented embedded lead frame.
    tails = [solid for solid in socket["J1_contacts"].Solids()
             if exact_bounds(solid).ymin <= rear_y + .02]
    if len(tails) != 16:
        raise ValueError("Expected sixteen visible YWF solder tails along the copper row")
    tail_sections = section_area(cq.Compound.makeCompound(tails),design.BOARD_TOP_Z+usb.mount_standoff+.03)
    fill(ax,tail_sections,TIN)
    drills = {p.GetNumber(): tuple(sorted((pcbnew.ToMM(p.GetDrillSize().x),
                                              pcbnew.ToMM(p.GetDrillSize().y)))) for p in shield}
    if drills["SH1"] != drills["SH2"] or drills["SH3"] != drills["SH4"]:
        raise ValueError("The two front or two rear plated slot sizes differ")
    fw, fl = drills["SH3"]
    rw, rl = drills["SH1"]
    drawing.note(fig,.60,.382,[f"12 个电气盘中心位于机壳 Y={rear_y:.2f}，左到右为厂图位置号 12 至 1。",
                               "金色为正面铜盘，蓝灰为焊尾实体在铜面上方 0.03 处的截面。",
                               "16 个焊尾落在 12 盘；4 个宽铜盘各承接两个焊尾。",
                               f"紫色前脚焊入两只 {fw:.2f} × {fl:.2f} 槽，棕色后脚焊入两只 {rw:.2f} × {rl:.2f} 槽。",
                               f"绿色为两小导片。主板正面 Z={design.BOARD_TOP_Z:.2f}，插合轴心 Z={usb.center_z:.2f}。"])
    drawing.note(fig,.056,.085,["正面板图取自裸板铜面下 0.04 的实体截面。四壳脚与两导片位的焊后背面锡峰限高 0.20。",
                               "针表见配套《焊盘与端子》。逐针量通断，再以两个朝向检验 USB 数据与插合。"])
    output = Path(output)
    fig.savefig(output/"Atelier65-USB-soldering.pdf",metadata={"CreationDate":None})
    fig.savefig(output/"Atelier65-USB-soldering.png",dpi=153)
    plt.close(fig)
