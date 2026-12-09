"""CNC detail sheets sectioned from the released upper housing, in assembly coordinates."""
import cadquery as cq
from matplotlib import pyplot as plt

import hardware_design as design
from MECHANICAL.drawing import ACCENT, BOARD, INK, METAL, callout, dimension, note, panel, region, section, sheet
from MECHANICAL.model.upper import BOARD_CAVITY, BOARD_CAVITY_RADIUS


def horizontal_edges(ax, solid, z, color, dashed=False):
    cut = cq.Workplane("XY", origin=(0, 0, z)).newObject([solid]).section().val()
    for edge in cut.Edges():
        points, _ = edge.sample(.004)
        ax.plot([p.x for p in points], [p.y for p in points], color=color,
                linestyle=(0, (3.0, 2.3)) if dashed else "-", linewidth=1.6)


def corner_sheet(upper):
    left, right, front, rear = BOARD_CAVITY
    radius = BOARD_CAVITY_RADIUS
    low = design.BASE_RECESS_Z + .05
    high = (design.CLIP_SEAT_Z + design.STOCK_TOP) / 2
    fig = sheet("上壳四角内壁", "两处高度的水平截线取自同一上壳 STEP。坐标与尺寸单位为 mm，后壁朝 +Y。")
    datums = ((left + radius, front + radius, "前左"), (right - radius, front + radius, "前右"),
              (left + radius, rear - radius, "后左"), (right - radius, rear - radius, "后右"))
    for i, (x, y, name) in enumerate(datums):
        limits = (x - 1.55, x + 1.55, y - 1.55, y + 1.55)
        local = region(upper, x - 2.2, x + 2.2, y - 2.2, y + 2.2)
        ax = panel(fig, (.054 + i * .236, .54, .19, .278), limits,
                   f"{name}角   ·   圆心 ({x:.2f}, {y:.2f})", grid=True)
        section(ax, local, "XY", low, METAL, BOARD, 2.4)
        horizontal_edges(ax, local, high, ACCENT, dashed=True)
        ax.plot(x, y, "+", color=INK, markersize=6, markeredgewidth=.85)

    y_cut = front + radius + .50
    local = region(upper, left - 4.5, left + 3.3, y_cut - 1, y_cut + 1)
    ax = panel(fig, (.07, .11, .36, .29), (left - 4.3, left + 3.0, -.35, design.STOCK_TOP + .8),
               f"前左角直壁竖剖   ·   Y={y_cut:.2f}", "XZ", True)
    section(ax, local, "XZ", y_cut)
    x_dim = left + 1.25
    dimension(ax, (x_dim, design.BASE_RECESS_Z), (x_dim, design.STOCK_TOP),
              "", (x_dim, design.STOCK_TOP))
    ax.text(x_dim + .25, (design.STOCK_TOP + design.BASE_RECESS_Z) / 2,
            f"{design.STOCK_TOP - design.BASE_RECESS_Z:.2f}", fontsize=8, color=ACCENT, va="center")
    for z in (design.BASE_RECESS_Z, design.STOCK_TOP):
        ax.plot([left, x_dim + .18], [z, z], color=ACCENT, linewidth=.55)
    fig.text(.52, .399, "四角检验", fontsize=14, weight="bold", color=INK)
    fig.text(.52, .344, f"实线为 Z={low:.2f} 的内壁，虚线为 Z={high:.2f} 的内壁。", fontsize=10, color=INK)
    note(fig, .52, .294, [
        f"两条截线重合。内角 R{radius:.2f}，两端分别与相邻直壁相切。",
        f"直壁从 Z={design.BASE_RECESS_Z:.2f} 延至 Z={design.STOCK_TOP:.2f}。",
        f"左右直壁 X={left:.2f} / {right:.2f}，前后直壁 Y={front:.2f} / {rear:.2f}。",
        f"后壁两端各用 3.55 长度收刀，退面宽度与 {design.BASE_RECESS_Z-design.USB.rear_shelf_z:.2f} 深度同时平滑减至零。",
    ])
    return fig


def machining_sheet(upper):
    left, right, _, _ = BOARD_CAVITY
    lamp = design.INDICATOR
    z = (design.BASE_RECESS_Z + design.PCB_POCKET_Z) / 2
    fig = sheet("上壳侧壁与 Caps Lock 出光孔", "灰色为截到的金属。图中轴号、孔轴和测量坐标均采用整机基准，单位 mm。")
    for i, (ref, x, y) in enumerate((("SW1", left, 85.), ("SW66", right, 9.))):
        local = region(upper, x-5., x+5., y-2.5, y+8.0)
        ax = panel(fig, (.068 + .224 * i, .533, .194, .288),
                   (x-3.9, x+3.9, y-1.1, y+6.7), f"{ref} 旁侧壁   ·   Z={z:.2f}", grid=True)
        section(ax, local, "XY", z)
        gauge_x = x + (1.4 if ref == "SW1" else -1.4)
        dimension(ax, (gauge_x, y), (gauge_x, y + 5.6), "", (gauge_x, y))
        ax.text(gauge_x + .16, y + 2.8, "5.60", fontsize=8, color=ACCENT, va="center")
        for end in (y, y + 5.6):
            ax.plot([x, gauge_x], [end, end], color=ACCENT, linewidth=.55)
    fig.text(.56, .762, "两侧检验位置", fontsize=14, weight="bold", color=INK)
    note(fig, .56, .703, [
        f"左壁 X={left:.2f}，右壁 X={right:.2f}。",
        "左壁 SW43、SW29、SW15、SW1 的检验段始于 Y=28、47、66、85。",
        "右壁 SW66 的检验段始于 Y=9。各段沿 +Y 测量 5.60。",
        f"检验高度 Z={design.BASE_RECESS_Z:.2f} 至 {design.PCB_POCKET_Z:.2f}，各段均为连续直壁。",
    ])

    x, y = lamp.x, lamp.y
    local = region(upper, x-4.1, x+4.1, y-3.6, y+3.6)
    low = (design.PCB_POCKET_Z + lamp.ceiling_z) / 2
    high = (lamp.ceiling_z + design.STOCK_TOP) / 2
    ax = panel(fig, (.066, .117, .217, .266), (x-2.05, x+2.05, y-2.05, y+2.05),
               "两级孔轮廓叠合", grid=True)
    section(ax, local, "XY", low, METAL, BOARD, 1.4)
    horizontal_edges(ax, local, high, ACCENT, dashed=True)
    ax.plot(x, y, "+", color=INK, markersize=6)
    ax = panel(fig, (.317, .111, .217, .284),
               (x-3.0, x+3.0, design.PCB_POCKET_Z-.4, design.STOCK_TOP+.55),
               f"孔轴竖剖   ·   Y={y:.2f}", "XZ", True)
    section(ax, local, "XZ", y)
    ax.axvline(x, linewidth=.65, linestyle="-.", color=BOARD)
    callout(ax, f"Z={lamp.ceiling_z:.2f}", (x + lamp.bore_diameter/2 + .08, lamp.ceiling_z),
            (x+1.47, lamp.ceiling_z-.6), ACCENT)
    fig.text(.56, .378, "LED1 同心沉孔", fontsize=14, weight="bold", color=INK)
    note(fig, .56, .32, [
        f"孔轴 X={x:.2f}、Y={y:.2f}。外侧出光孔 Ø{lamp.bore_diameter:.2f}。",
        f"内侧沉孔 Ø{lamp.counterbore_diameter:.2f}，自 Z={design.PCB_POCKET_Z:.2f} 铣至 Z={lamp.ceiling_z:.2f}。",
        f"沉孔深 {lamp.ceiling_z-design.PCB_POCKET_Z:.2f}，单边孔肩 {(lamp.counterbore_diameter-lamp.bore_diameter)/2:.2f}。",
        f"实线为 Z={low:.2f} 的沉孔，虚线为 Z={high:.2f} 的出光孔。",
    ])
    return fig


def export_details(upper, output):
    for make, filename in ((corner_sheet, "Atelier65-case-corners.png"),
                           (machining_sheet, "Atelier65-machining-details.png")):
        fig = make(upper)
        try:
            fig.savefig(output / filename, dpi=153)
        finally:
            plt.close(fig)
