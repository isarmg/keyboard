"""Draw YWF's component-side pad locations and the first-article contact assignment."""
import csv
from pathlib import Path

from matplotlib import pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon, Rectangle
import pcbnew

from . import drawing
import hardware_design as design


TEAL = "#08685e"
GOLD = "#d6a24e"
LINE = "#b1c1c5"


def millimeters(point):
    return tuple(pcbnew.ToMM(value) for value in (point.x, point.y))


def draw_land(ax, pad):
    copper = pad.GetEffectivePolygon(pcbnew.F_Cu)
    outline = copper.COutline(0)
    vertices = [millimeters(outline.CPoint(i)) for i in range(outline.PointCount())]
    is_terminal = pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
    ax.add_patch(Polygon(vertices, closed=True, facecolor=GOLD if is_terminal else "#96a8ad",
                         edgecolor="#805a26" if is_terminal else drawing.SECONDARY, linewidth=.65))
    dx, dy = millimeters(pad.GetDrillSize())
    if dx and dy:
        x, y = millimeters(pad.GetPosition())
        style = f"round,pad=0,rounding_size={min(dx, dy)/2}"
        ax.add_patch(FancyBboxPatch((x-dx/2, y-dy/2), dx, dy, boxstyle=style,
                                    facecolor="white", edgecolor=drawing.SECONDARY, linewidth=.55))


def export_pinout(board, output, pinout=None):
    if pinout is None:
        pinout = design.ROOT / "PCB/YWF-PTCFW-H22A-132-pinout.csv"
    with Path(pinout).open(encoding="utf-8-sig", newline="") as source:
        rows = {int(row["reference_pad"]): row for row in csv.DictReader(source)}
    if set(rows) != set(range(1,13)):
        raise ValueError("The approved contact assignment must contain positions 1–12")
    connector = board.FindFootprintByReference("J1")
    if not connector or "PTCFW-H22A-132" not in connector.GetValue():
        raise ValueError("Expected the YWF PTCFW-H22A-132 on the native main board")
    pads = [pad for pad in connector.Pads() if pad.IsOnLayer(pcbnew.F_Cu)]
    lands = sorted((pad for pad in pads if pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD),
                   key=lambda pad: pad.GetPosition().x)
    if len(lands) != 12 or len({pad.GetPosition().y for pad in lands}) != 1:
        raise ValueError("Expected one row of twelve physical electrical lands")
    for number, pad in zip(range(12,0,-1), lands):
        record = rows[number]
        net = pad.GetNetname()
        if net.startswith("unconnected-(J1-"):
            net = "NC"
        if pad.GetNumber() != record["kicad_pad"] or net != record["board_connection"]:
            raise ValueError(f"Native copper at position {number} differs from approved YWF contact table")
    x_center, _ = millimeters(connector.GetPosition())
    _, y_row = millimeters(lands[0].GetPosition())
    fig = plt.figure(figsize=(11.69, 8.27), facecolor="white")
    def text(x, y, label, **kwargs):
        fig.text(x, y, label, va="center", color=kwargs.pop("color", drawing.INK), **kwargs)
    text(.054, .929, "宇文发 PTCFW-H22A-132 焊盘与端子", size=24, weight="bold")
    text(.056, .867, "主板元件面朝观察者，USB 口朝上，机内朝下。厂图位置号从左至右为 12 至 1。", size=11)
    text(.056, .793, "接口位置与朝向", size=14, weight="bold")
    text(.397, .793, "电气焊盘放大图", size=14, weight="bold")
    overview = fig.add_axes((.055, .495, .291, .245), aspect="equal")
    overview.set_xlim(x_center-7, x_center+7)
    overview.set_ylim(y_row+1.2, y_row-8)
    overview.axis("off")
    for shape in connector.GraphicalItems():
        if shape.GetLayer() != pcbnew.F_Fab or shape.GetShape() != pcbnew.SHAPE_T_RECT:
            continue
        x0, y0 = millimeters(shape.GetStart())
        x1, y1 = millimeters(shape.GetEnd())
        overview.add_patch(Rectangle((min(x0,x1),min(y0,y1)), abs(x1-x0), abs(y1-y0),
                                   facecolor="#d8e9e4", edgecolor=TEAL, linewidth=1))
    for pad in pads:
        draw_land(overview, pad)
    overview.annotate("USB 口", xy=(x_center, y_row-7.9), xytext=(x_center, y_row-5.75),
                    arrowprops={"arrowstyle":"-|>", "color":TEAL}, ha="center", color=TEAL, fontsize=9)
    overview.text(x_center, y_row+1, "焊尾一侧", va="center", ha="center", color=drawing.SECONDARY, fontsize=8)
    fig.add_artist(plt.Line2D([.365,.365], [.505,.74], transform=fig.transFigure, color=LINE, lw=.8))
    zoom = fig.add_axes((.386, .493, .57, .263), aspect="equal")
    zoom.set_xlim(x_center-3.85, x_center+3.85)
    zoom.set_ylim(y_row+1.46, y_row-1.05)
    zoom.axis("off")
    for number, pad in zip(range(12, 0, -1), lands):
        draw_land(zoom, pad)
        px, py = millimeters(pad.GetPosition())
        zoom.plot([px,px], [py+.42,py+.58], lw=.6, color=drawing.SECONDARY)
        zoom.text(px, py+.79, str(number), ha="center", va="center",
                  fontsize=11, weight="bold", color=drawing.INK)
        zoom.text(px, py+1.20, rows[number]["usb_signal"], ha="center", va="center",
                  fontsize=8.8, color=TEAL)
    text(.056, .469, "金色为主板的 12 个电气铜盘。母座有 16 个焊尾，四个宽铜盘各接两个端子。", size=10)
    text(.056, .414, "首件接线基准", size=14, weight="bold")
    text(.245, .414, "位置号沿用厂图第 2 页元件面方向。厂图明确两端地盘，中间十盘按客户双视图接线。", size=9.5)
    width, gap, height = .892, .004, .125
    span = (width-5*gap)/6
    for i, pad in enumerate(lands):
        number = 12-i
        xx = .055+(i%6)*(span+gap)
        yy = .116+(1-i//6)*(.007+height)
        fig.add_artist(Rectangle((xx,yy), span, height, transform=fig.transFigure,
                                 facecolor="#edf5f2" if number in (1,12) else "#f6f8f8",
                                 edgecolor=LINE, linewidth=.75))
        record = rows[number]
        text(xx+.010, yy+height*.73, f"{number}   {record['usb_signal']}", size=11, weight="bold")
        text(xx+.010, yy+height*.30, record["contacts"], size=9, color=TEAL)
    text(.055, .060, "核对 P-TCF-200 Rev. A0 第 2 页时，将元件面布局在纸面内旋转 180°。实物首件逐触点量通断并做正反插数据测试。",
         size=9.1, color=drawing.SECONDARY)
    output = Path(output)
    fig.savefig(output / "Atelier65-USB-pinout.png", dpi=210)
    fig.savefig(output / "Atelier65-USB-pinout.pdf", metadata={"CreationDate":None})
    plt.close(fig)
