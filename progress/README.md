# 主板迭代记录

[主控区布局记录](controller-layout.json)保留了 68 键版 C1、C102、C26 的调整记录。正反面板图可从仓库根目录运行 `python3 progress/tools/board_views.py` 重新导出。

在提供 KiCad Python 和 Shapely 2 的环境中运行 `python3 progress/tools/audit_copper.py`，可从原生板重新测量 140 个轴脚的焊环、孔壁至布线铜边的最近距离，逐孔计算布线过孔与轴脚的钻孔净距，并将四条 USB 数据线投影到相邻地铜实际填充区。使用 `--reference-board 旧版.kicad_pcb` 可同时比较两个版本的 USB 铜线和过孔。两个测量文件均记录输入板的 SHA-256。[铜线及钻孔净距](current-clearance.json) · [USB 地铜投影](current-usb-reference.json)

本轮以 `6b90d51` 的完整 70 键主板为基准，只调 R137 和第 21、37 键背光支线。R137 平移后直接接原 5 V 馈线，并转向让出 SW37 的手焊空间。四条 USB 数据线、两条晶振线和其余 268 个封装未动。[逐网布线对比](production-routing.json) · [焊接空间与机壳距离](backlight-setback.json)

| 完整板 / 局部最小净距 | 修改前 | 修改后 |
| --- | ---: | ---: |
| 走线总长 / 贯通过孔 | 9,236.268 mm / 480 | 9,231.323 mm / 479 |
| R137 本体及焊盘至最近轴脚阻焊开窗 | 3.548 mm | 6.528 mm |
| 第 37 键背光支线至最近轴脚开窗 | 4.780 mm | 5.548 mm |
| 第 21 键背光支线至最近轴脚开窗 / 本支线贯通过孔 | 3.181 mm / 6 | 3.181 mm / 5 |
| R137 至最近无焊盘轴定位孔壁 | 3.463 mm | 2.200 mm |
| R137 自身两焊盘开窗之间的阻焊桥 | 0.480 mm | 0.480 mm |

全长按同网、同层铜线中心线计；阻焊开窗、孔壁、封装分别测边到边距离。R137 与原上壳的标称间隙由 1.475 增至 1.595 mm，下壳为 1.400 mm；两处均无实体交叠。桥连与背面锡峰仍需用首件焊接验证。

在具备 KiCad 10、Shapely 2 与 CadQuery 的环境复算：

```bash
git show 6b90d51:PCB/Atelier65-F446-1k.kicad_pcb > /tmp/atelier65-before.kicad_pcb
python3 progress/tools/audit_copper.py --reference-board /tmp/atelier65-before.kicad_pcb --routing-report
python3 progress/tools/backlight_setback.py --reference-board /tmp/atelier65-before.kicad_pcb
```

此前更换 USB-C 母座的[逐网对比记录](https://github.com/isarmg/keyboard/blob/6b90d514e7a83e38be80cc3145bc0abe35845020/progress/production-routing.json)保留在原提交。

如需比较其它两版，可用 `--board` 指定新版、`--reference-board` 指定旧版，并用 `--output` 指定报告目录。`design_notes` 保存本次工程评审给出的展宽和电阻网络模型结果；这些注释只随同一对板文件保留。

此前各轮的对比图、度量、候选板及实验脚本保留在本目录。对应基准提交和测量条件见[任务进度](../TASK_PROGRESS.md)。

当前主板在 [PCB](../PCB)，生产包从该板直接导出。当前外壳从[原生几何源](../MECHANICAL/model)重建。复现命令见[项目说明](../README.md)。生成新的普通信号线优化候选可使用[布线工具](../PCB/optimize_routing.py)。

在 KiCad 10 环境下，可执行 `python3 PCB/optimize_routing.py PCB/Atelier65-F446-1k.kicad_pcb --deduplicate --net LED_5V_SW --net 'KEY_LED_A_*'`，从指定网络的所有铜层生成共线去重候选。工具保留原有宽度轮廓和各段端点，输出独立板文件与逐网报告。去重后可用 KiCad DRC 识别原来被重叠铜线遮住的悬空线头。
