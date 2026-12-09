# 主板迭代记录

[主控区布局记录](controller-layout.json)保留了 68 键版 C1、C102、C26 的调整记录。正反面板图可从仓库根目录运行 `python3 progress/tools/board_views.py` 重新导出。

在提供 KiCad Python 和 Shapely 2 的环境中运行 `python3 progress/tools/audit_copper.py`，可从原生板重新测量 140 个轴脚的焊环、孔壁至布线铜边的最近距离，逐孔计算布线过孔与轴脚的钻孔净距，并将四条 USB 数据线投影到相邻地铜实际填充区。使用 `--reference-board 旧版.kicad_pcb` 可同时比较两个版本的 USB 铜线和过孔。两个测量文件均记录输入板的 SHA-256。[铜线及钻孔净距](current-clearance.json) · [USB 地铜投影](current-usb-reference.json)

## SW3、SW7：取消两次多余换层

原来的铜线从轴脚出发后，再用过孔换层。现在直接从轴脚的镀通孔接入目标层：SW3 接 In2.Cu，SW7 接 F.Cu。全板普通布线过孔 479 → 477，布线段 3,668 → 3,663，总走线短 1.898 mm；269 个封装均未移动。SW7.1 正面孔边到邻近独立铜区从 1.989 增至 3.519 mm。两面阻焊和开窗内的裸铜不变。[逐网变化](production-routing.json) · [钻孔和开窗](switch-escape.json) · [焊接余量](SOLDER-MARGINS.md)

## 上一轮：右下角 SW66 的手焊空间

对照 `cc5f015`，只移动 R166，并重走它两侧的正面铜线。R166 的角度仍为 180°，0.45 mm 供电从孔的外侧接入。全板新增 2.021 mm 走线，没有增加过孔。四条 USB 数据线、两条晶振线和其余 268 个封装未动。[当次逐网比较](https://github.com/isarmg/keyboard/blob/827e3140ebff87bd9f951cae984e799c32a45ec9/progress/production-routing.json) · [R166 与焊环、机壳的距离](r166-setback.json)

| 名义边到边距离（mm） | 原板 | 本板 |
| --- | ---: | ---: |
| SW66 信号脚开窗至 R166 本体 / 焊盘的最近边 | 2.558 | 5.133 |
| SW66 信号脚开窗至任意异网走线或过孔铜边 | 1.833 | 2.639 |
| SW66 信号脚孔壁至任意异网走线或过孔铜边 | 2.208 | 3.015 |
| SW66 中心定位孔壁至走线或过孔铜边 | 2.038 | 2.428 |
| R166 与 LED166 的净距（按最大本体和焊盘外缘） | 5.214 | 5.062 |
| R166 本体至上壳最近侧壁 | 1.825 | 0.825 |

该次改动中，其余固定孔的布线净距均未减小。R166 与底壳、最近轴体的名义距离仍分别为 1.400、1.750 mm。机壳为冻结的上下壳实体；阻焊开窗来自图档，锡峰或实际桥连需用首件检查。[Gerber 阻焊核对](SOLDER-MARGINS.md)

在该次提交 `827e314` 的工作树中，用 KiCad 10、Shapely 2 与 CadQuery 复算上述 R166 对照；当前铜线则与 `827e314` 对照：

```bash
git show cc5f015:PCB/Atelier65-F446-1k.kicad_pcb > /tmp/atelier65-before.kicad_pcb
python3 progress/tools/audit_copper.py --reference-board /tmp/atelier65-before.kicad_pcb --routing-report
python3 progress/tools/backlight_setback.py --reference-board /tmp/atelier65-before.kicad_pcb --resistor R166 --net KEY_LED_A_66 --output progress/r166-setback.json
```

前一轮将 R137 移离 SW37 并简化第 21、37 键背光支线。[当次测量](backlight-setback.json) · [逐网比较原件](https://github.com/isarmg/keyboard/blob/cc5f0151476c7f32d87454cf61aab19b1c404566/progress/production-routing.json)

此前更换 USB-C 母座的[逐网对比记录](https://github.com/isarmg/keyboard/blob/6b90d514e7a83e38be80cc3145bc0abe35845020/progress/production-routing.json)保留在原提交。

如需比较其它两版，可用 `--board` 指定新版、`--reference-board` 指定旧版，并用 `--output` 指定报告目录。`design_notes` 保存本次工程评审给出的展宽和电阻网络模型结果；这些注释只随同一对板文件保留。

此前各轮的对比图、度量、候选板及实验脚本保留在本目录。对应基准提交和测量条件见[任务进度](../TASK_PROGRESS.md)。

当前主板在 [PCB](../PCB)，生产包从该板直接导出。当前外壳从[原生几何源](../MECHANICAL/model)重建。复现命令见[项目说明](../README.md)。生成新的普通信号线优化候选可使用[布线工具](../PCB/optimize_routing.py)。

在 KiCad 10 环境下，可执行 `python3 PCB/optimize_routing.py PCB/Atelier65-F446-1k.kicad_pcb --deduplicate --net LED_5V_SW --net 'KEY_LED_A_*'`，从指定网络的所有铜层生成共线去重候选。工具保留原有宽度轮廓和各段端点，输出独立板文件与逐网报告。去重后可用 KiCad DRC 识别原来被重叠铜线遮住的悬空线头。
