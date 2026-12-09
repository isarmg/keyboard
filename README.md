# Atelier65 · 70 键直焊键盘

另有独立的 [USB13 左移 3U 打样版](Atelier65-USB13/README.md)。它保留三排 13 键和左侧 3U 空格，与下文的 70 键主版分开出图、打包。

**USB-C 首件采用宇文发 PTCFW-H22A-132。** 裸舌片全长悬在主板外，距键盘后壁外表面 1.65 mm。主板在金属根部承托四个接地壳脚、两个定位脚和十二个电气焊盘。[板边与舌尖](MECHANICAL/review/Atelier65-USB-edge.png) · [整机侧剖](MECHANICAL/review/Atelier65-side-cutaway.png)

268 × 97 mm，70 个独立 GPIO，0.80 mm 四层主板，USB 2.0，1 kHz 键盘轮询。70 枚 1u 键帽沿用 iOS G4 圆角外形、垂直侧壁和 19 mm 轴距。

**底排从左到右**为 Ctrl、Fn、Win、Alt、空格、PgUp、PgDn、Home、End、右 Alt、右 Ctrl、←、↓、→。新空格位于 PCB X=88 mm，原空格中心 X=107 mm 改作 PgUp，X=126 mm 为 PgDn。三处均使用相同的直焊轴、轴孔和单颗背光，底板按三根轴柱中心分别铣避位槽。[正面布局](LAYOUT/Atelier65-Grid190-70-Front.svg) · [底排实物模型剖面](MECHANICAL/review/Atelier65-bottom-row.png)

## Windows 改键与 Fn 组合

按住 Fn 时，顶排的 **1、2、3、4、5、6、7、8、9、0、-、=** 依次输出 **F1 至 F12**。松开 Fn 后立即恢复数字和符号。在中文工具里选择按住的键、随后按的键和输出，即可修改对应关系。也可以保留空格的单点功能，将“按住空格 + J”设为左方向键。配置保存在键盘内。[下载 Windows 工具](Windows/Atelier65-Configurator.exe) · [操作说明](Windows/README.md) · [配套固件](FIRMWARE/README.md)

## 首件文件

[下载完整 70 键首件包](FAB/Atelier65-first-article.zip) · [首件工单](FAB/first-article.md)

完整 PCB 外形为 **260.60 × 89.20 mm**，不适用 100 × 100 mm 小样板规格。底壳取消九个 PCB 支承圆台，上下壳靠外圈止口闭合；210 处轴柱与焊点避位均为 0.50 mm 平底。首件包的 [整机 STEP](MECHANICAL/review/Atelier65-Assembly.step)、[加工图](MECHANICAL/review/Atelier65-case-machining.pdf) 和 [底壳 STEP](MECHANICAL/STP/ATELIER65_BASE.stp) 同版。螺钉按 [九孔量规](MECHANICAL/SCREWS.md) 验收。

| 工序 | 文件 |
| --- | --- |
| 制板、四层铜和钻孔 | [制板包](FAB/Atelier65-PCB-fabrication.zip) · [制造核对](FAB/release-check.json) |
| 贴装、采购、直焊 | [贴装包](FAB/Atelier65-PCB-assembly.zip) · [采购清单](FAB/sources/purchasing.csv) |
| 电路检查与调试 | [原生 KiCad 工程](PCB/Atelier65-F446-1k.kicad_pro) · [四页原理图](PCB/Atelier65-schematic.pdf) · [轴位到 MCU 引脚](PCB/key-pin-map.csv) |
| CNC 机壳 | [上壳 STEP](MECHANICAL/STP/ATELIER65_UPPER.stp) · [底壳 STEP](MECHANICAL/STP/ATELIER65_BASE.stp) · [加工检验图](MECHANICAL/review/Atelier65-case-machining.pdf) |
| 键帽和装配 | [1u 键帽 STEP](MECHANICAL/review/Atelier65-keycap-1u.step) · [整机 STEP](MECHANICAL/review/Atelier65-Assembly.step) · [键帽打样说明](MECHANICAL/KEYCAPS.md) |

![根据整机 STEP 生成的侧面彩色剖视](MECHANICAL/review/Atelier65-side-cutaway.png)

## 7.30 mm 机壳首件

本版机壳从铝底外表面至定位板顶面高 **7.30 mm**，比上一版的 7.70 mm 减薄 **0.40 mm**。70 枚键帽静止时的名义总高为 **15.60 mm**。0.80 mm 主板正面 Z=2.90、背面 Z=2.10，与开关电气脚的标称最低点齐平。宇文发 PTCFW-H22A-132 直接回流到主板，16 条端子焊尾落在 12 个正面铜盘。由厂家截面估算，舌片中线 Z≈3.25，比机壳中线低约 0.40 mm。侧壁加工 3.40 mm 插头导孔，母座由主板上的四处壳脚固定，底板在接口下方保留平面和直边。四个屏蔽脚及两个金属定位脚处的背面锡峰和金属限高 0.20 mm。[12 盘接线图](MECHANICAL/review/Atelier65-USB-pinout.pdf) · [USB 装配剖面](MECHANICAL/review/Atelier65-USB-port-section.png) · [机壳加工尺寸](MECHANICAL/CASE.md)

主板两面的绝缘膜由装配方自行制作，本版 CAD 不含绝缘膜或按膜预留的空间。140 个轴脚焊点相对当地背铜面限高 **0.50 mm**，底板分别对准 70 个轴体中心塑柱和 140 个轴焊点，铣深 0.50 mm，槽底不另倒圆。电子级绝缘硅脂按位号点涂在膜开窗内的固定绝缘封装顶面。首件逐点实测焊后高度、实际膜厚，以及按键与插拔受力后的底部间隙。[净距预算](MECHANICAL/THICKNESS.md) · [首件工单](FAB/first-article.md)

样机 USB 标识为 `FEED:676D`。工程验收覆盖原生电路、生产 CAM 和整机实体；轴体及键帽配合、USB 插拔强度、供电电流和真实 Windows 主机需用首件记录。[进度与检验记录](TASK_PROGRESS.md)
