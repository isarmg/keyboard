# Atelier65 70 键直焊版进度

## 当前 70 键版

当前机壳为 268.00 × 97.00 × 7.00 mm，背板为共面止口加 70 个平底方槽。PCB 为 260.60 × 89.20 × 0.80 mm 四层板。绝缘膜由装配方自制，不建模。

- [壳体与螺钉核对](MECHANICAL/review/BASELINE-REVIEW.md)：9 组固定孔同轴。PCB 固定通孔已改 Ø2.20 mm；机械首件仍待确认 M2 有效牙深和装配。
- [CAM 核对](FAB/release-check.json)：制板、贴装和固件以报告中的 SHA-256 确认对应版本。
- [USB13 样板](Atelier65-USB13/README.md)独立交付：4×3、全 1U；左下与右上两颗轴转 90°。

## 键盘与机壳

底排原 3u 区域现为 1u 空格、PgUp、PgDn，随后仍是 Home、End。新增的 SW69 与 SW70 分别使用 PG10/D8、PD9/K9，原 SW61 继续接 PF3/E2。布局、USB、螺钉、轴扣和键帽装配共同使用设计坐标。70 个轴孔全部采用 14.20 × 14.20 mm 开口。原平衡器的两侧导孔和钢丝槽均已移除，背板每轴铣一个方槽，同时为轴柱和两焊点让位。[引脚表](PCB/key-pin-map.csv) · [底排实体剖面](MECHANICAL/review/Atelier65-bottom-row.png) · [机壳检验](MECHANICAL/review/BASELINE-REVIEW.md)

本版机壳厚 7.00 mm；外底 Z0.30、上壳顶 Z7.30，静止帽顶 Z15.60，距外底 15.30 mm；主板正/背铜面标称 Z=2.90 / 2.10。宇文发 PTCFW-H22A-132 的舌片中线约在 Z=3.25。J1 四个壳脚及两个定位脚处的针和锡峰自背铜限高 0.20 mm，对应的铝底内面保持齐平。绝缘膜由装配方自行制作，本版不建模或预留。轴位背面金属和锡峰限高 0.50 mm，70 个背板方槽为 70 个轴柱和 140 个焊点让位，首件逐点记录板弯、锡峰、塑柱和铝底的实测余量。[尺寸预算](MECHANICAL/THICKNESS.md) · [首件工单](FAB/first-article.md)

## 电路与制造

STM32F446ZEJ6 直连 70 个轴。每轴的信号和接地焊盘、每颗白色背光和其 2.7 kΩ 限流电阻，在四页 KiCad 原理图与对应 PCB 中逐一绑定。独立的 Caps Lock 指示灯位于正面，背光总开关用 R10 下拉。固件从片内存储器读取用户映射。[原理图](PCB/Atelier65-schematic.pdf) · [板图核对](PCB/schematic-check.json) · [生产 PCB](PCB/Atelier65-F446-1k.kicad_pcb)

SW3 和 SW7 用现有镀轴孔直接出线，取消两个普通换层孔。前版 R166 的焊接余量保持不变；本版 SW7.1 至最近布线过孔孔壁从 2.090 增至 3.619 mm。固定孔、轴、灯、J1 和贴片位置未动。[逐网对照](progress/production-routing.json) · [焊接余量](progress/SOLDER-MARGINS.md) · [KiCad DRC](PCB/drc.json) · [制造核对](FAB/release-check.json)

## 固件与 Windows 工具

Windows 工具通过 Vial Raw HID 修改单键和 Fn 组合，写入后从设备读回核对。默认长按 Fn，将顶排 1 至 = 映射为 F1 至 F12；两个额外层允许将普通键设为前缀并保留单点键值。验收包括正式固件上的长按、松开恢复、写入、冷启动及出厂重置。实板 USB 枚举、功耗和机械配合列入首件工单。[Windows 配置工具](Windows/README.md) · [界面与固件联测](Windows/ui-check.json) · [固件验收](FIRMWARE/verification.json)

原 68 键直焊版及其布线、3u 键帽和平衡器评估在历史版中保留。[68 键首件版本](https://github.com/isarmg/keyboard/tree/0dee8529d1566493db2b021a8dc683ea7333623e)
