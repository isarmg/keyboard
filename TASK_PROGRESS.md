# Atelier65 70 键直焊版进度

## 当前 70 键首件

[首件包](FAB/Atelier65-first-article.zip)把 PCB、贴装、机壳加工图、整机 STEP、固件和 Windows 工具放在同一版。完整 PCB 为 260.60 × 89.20 mm。[USB13 样板](Atelier65-USB13/README.md)单独出包。

| 项目 | 数字检查与实物交接 |
| --- | --- |
| 电路和制板 | KiCad ERC 与 DRC 无错误；按 Gerber、钻孔与 IPC-D-356 重建 163 个有效网络，无开短路。[制板核对](FAB/release-check.json) |
| 合壳 | 外圈止口闭合；无下支承圆台，210 处 0.50 mm 平底槽。M1.6 × 6 螺钉名义离盲底 0.575 mm，含公差预算 0.34 mm。[壳体检验](MECHANICAL/review/housing-inspection.json) |
| 固件 | 70 键、Fn 层、按键前缀和断电保存已回放。[固件核验](FIRMWARE/verification.json) |
| 实物首件 | 待制作。优先测 USB 正反插及受力、板弯和轴脚净距、实际电流。[首件工单](FAB/first-article.md) |

## 键盘与机壳

底排原 3u 区域现为 1u 空格、PgUp、PgDn，随后仍是 Home、End。新增的 SW69 与 SW70 分别使用 PG10/D8、PD9/K9，原 SW61 继续接 PF3/E2。布局、USB、螺钉、轴扣和键帽装配共同使用设计坐标。70 个轴孔全部采用 14.20 × 14.20 mm 开口。原平衡器的两侧导孔和钢丝槽均已移除，底板随 70 根轴体中心柱另铣 70 处对应避位。[引脚表](PCB/key-pin-map.csv) · [底排实体剖面](MECHANICAL/review/Atelier65-bottom-row.png) · [机壳检验](MECHANICAL/review/housing-inspection.json)

本版机壳 7.30 mm，静止帽顶 Z=15.60；主板正/背铜面标称 Z=2.90 / 2.10。宇文发 PTCFW-H22A-132 的舌片中线约在 Z=3.25。J1 四个壳脚及两个定位脚处的针和锡峰自背铜限高 0.20 mm，对应的铝底内面保持齐平。绝缘膜由装配方自行制作，本版不建模或预留。轴位背面金属和锡峰限高 0.50 mm，70 个轴柱和 140 个焊点在底板上各有一处浅槽，首件逐点记录板弯、锡峰、塑柱和铝底的实测余量。[尺寸预算](MECHANICAL/THICKNESS.md) · [首件工单](FAB/first-article.md)

## 电路与制造

STM32F446ZEJ6 直连 70 个轴。每轴的信号和接地焊盘、每颗白色背光和其 2.7 kΩ 限流电阻，在四页 KiCad 原理图与对应 PCB 中逐一绑定。独立的 Caps Lock 指示灯位于正面，背光总开关用 R10 下拉。固件从片内存储器读取用户映射。[原理图](PCB/Atelier65-schematic.pdf) · [板图核对](PCB/schematic-check.json) · [生产 PCB](PCB/Atelier65-F446-1k.kicad_pcb)

与上一版 70 键主板相比，替换 J1 后其余 268 个器件的位置和角度相同。原 KEY_03、KEY_04 和第 8 键背光走线经过新壳脚铜盘，原 KEY_07 的过孔也占用壳脚位置，因此这些线局部改道。ESD 器件至主控的两条 USB 数据线和两条晶振线保留原走向。板上原生规则、制板铜层开短路、钢网开口和器件立体净距分别记录在下面的报告中。[布线对照](progress/production-routing.json) · [KiCad DRC](PCB/drc.json) · [制造核对](FAB/release-check.json) · [整机与器件净距](MECHANICAL/review/assembly-check.json)

## 固件与 Windows 工具

Windows 工具通过 Vial Raw HID 修改单键和 Fn 组合，写入后从设备读回核对。默认长按 Fn，将顶排 1 至 = 映射为 F1 至 F12；两个额外层允许将普通键设为前缀并保留单点键值。验收包括正式固件上的长按、松开恢复、写入、冷启动及出厂重置。实板 USB 枚举、功耗和机械配合列入首件工单。[Windows 配置工具](Windows/README.md) · [界面与固件联测](Windows/ui-check.json) · [固件验收](FIRMWARE/verification.json)

原 68 键直焊版及其布线、3u 键帽和平衡器评估在历史版中保留。[68 键首件版本](https://github.com/isarmg/keyboard/tree/0dee8529d1566493db2b021a8dc683ea7333623e)
