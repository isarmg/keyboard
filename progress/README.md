# 主板迭代记录

[主控区布局记录](controller-layout.json)保留了 68 键版 C1、C102、C26 的调整记录。正反面板图可从仓库根目录运行 `python3 progress/tools/board_views.py` 重新导出。

在提供 KiCad Python 和 Shapely 2 的环境中运行 `python3 progress/tools/audit_copper.py`，可从原生板重新测量 140 个轴脚的焊环、孔壁至布线铜边的最近距离，逐孔计算布线过孔与轴脚的钻孔净距，并将四条 USB 数据线投影到相邻地铜实际填充区。使用 `--reference-board 旧版.kicad_pcb` 可同时比较两个版本的 USB 铜线和过孔。两个测量文件均记录输入板的 SHA-256。[铜线及钻孔净距](current-clearance.json) · [USB 地铜投影](current-usb-reference.json)

以下命令从本次优化前后的原生 KiCad 板复算逐网长度、过孔、贴装坐标、焊盘网络和六条受保护线路。计算中心线时，程序将同网、同层、共线的区段投影到整数纳米坐标，分别报告原生线段总和与去掉重合部分后的长度。器件至焊环的检查使用采购表里的封装最大尺寸，报告同时记录该表的 SHA-256。[逐网布线对比](production-routing.json)

```bash
git show 0dee852:PCB/Atelier65-F446-1k.kicad_pcb > /tmp/atelier65-before.kicad_pcb
python3 progress/tools/audit_copper.py --reference-board /tmp/atelier65-before.kicad_pcb --routing-report --allow-68-to-70
```

如需比较其它两版，可用 `--board` 指定新版、`--reference-board` 指定旧版，并用 `--output` 指定报告目录。`design_notes` 保存本次工程评审给出的展宽和电阻网络模型结果；这些注释只随同一对板文件保留。

此前各轮的对比图、度量、候选板及实验脚本保留在本目录。对应基准提交和测量条件见[任务进度](../TASK_PROGRESS.md)。

当前主板在 [PCB](../PCB)，生产包从该板直接导出。当前外壳从[原生几何源](../MECHANICAL/model)重建。复现命令见[项目说明](../README.md)。生成新的普通信号线优化候选可使用[布线工具](../PCB/optimize_routing.py)。

在 KiCad 10 环境下，可执行 `python3 PCB/optimize_routing.py PCB/Atelier65-F446-1k.kicad_pcb --deduplicate --net LED_5V_SW --net 'KEY_LED_A_*'`，从指定网络的所有铜层生成共线去重候选。工具保留原有宽度轮廓和各段端点，输出独立板文件与逐网报告。去重后可用 KiCad DRC 识别原来被重叠铜线遮住的悬空线头。
