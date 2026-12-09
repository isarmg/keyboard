# Atelier65 70 键直焊版进度

## 2026-12-09 暂停时的交付状态

**设计及云端验收已完成，实物首件待验。** 硬件交付版本为 `21e855f`。首件包已包含制板、贴装和 CNC 文件，以及整机 STEP、焊接图、固件和 Windows 改键工具。[硬件提交](https://github.com/isarmg/keyboard/commit/21e855f7ca1ab9e72a9fae7c04bd07db31dec2a5) · [完整首件包](FAB/Atelier65-first-article.zip) · [整机彩色侧剖](MECHANICAL/review/Atelier65-side-cutaway.png)

| 项目 | 暂停时的结果 |
| --- | --- |
| USB-C 定位 | 宇文发 PTCFW-H22A-132 的 12 个电气焊盘已按来图接线。主板只承托根部，两处承托板边退让 1.60 mm。外露舌片全长 4.45 mm，全部位于主板轮廓外。后壁外表面到舌尖为 1.65 mm，到钢罩止面为 6.10 mm。[板边俯视](MECHANICAL/review/Atelier65-USB-edge.png) · [USB 装配剖面](MECHANICAL/review/Atelier65-USB-port-section.png) |
| 电路与制板 | KiCad 原理图电气检查为 0 项违规，PCB 检查为 0 项错误、0 处未连接。由交付的 Gerber 和钻孔重建的 163 个有效网络均通过开短路检查。[原理图核对](PCB/schematic-check.json) · [PCB 核对](PCB/verification.json) · [制板核对](FAB/release-check.json) |
| 整机装配 | STEP 中检查了 54,215 对零部件，均无实体接触。KiCad 的 192 项封装占位轮廓警告已逐项对照三维模型，这些器件之间的最小模型净距为 0.475 mm。[整机装配检查](MECHANICAL/review/assembly-check.json) |

**恢复后从首件来料开始。** 先用裸座逐一测量 16 个触点到 12 个焊盘的通断，再装板。最小内孔刚性量规在模型中正反两向均可直进 6.00 mm，约在 6.024 mm 首次接触舌部。首件要记录两向实际就位深度、锁扣保持、焊脚受力和带载数据连续性。整机还需实测轴脚与底板净距、70 键触发与回弹、供电电流，以及 Windows 改键掉电保存。[USB 行程报告](MECHANICAL/review/USB-port-check.json) · [首件工单](FAB/first-article.md)

## 键盘与机壳

底排原 3u 区域现为 1u 空格、PgUp、PgDn，随后仍是 Home、End。新增的 SW69 与 SW70 分别使用 PG10/D8、PD9/K9，原 SW61 继续接 PF3/E2。布局、USB、螺钉、轴扣和键帽装配共同使用设计坐标。70 个轴孔全部采用 14.20 × 14.20 mm 开口。原平衡器的两侧导孔和钢丝槽均已移除，底板随 70 根轴体中心柱另铣 70 处对应避位。[引脚表](PCB/key-pin-map.csv) · [底排实体剖面](MECHANICAL/review/Atelier65-bottom-row.png) · [机壳检验](MECHANICAL/review/housing-inspection.json)

本版机壳 7.30 mm，静止帽顶 Z=15.60；主板正/背铜面标称 Z=2.90 / 2.10。宇文发 PTCFW-H22A-132 的舌片中线约在 Z=3.25。J1 四个壳脚及两个定位脚处的针和锡峰自背铜限高 0.20 mm，对应的铝底内面保持齐平。两面分别按 0.10 mm 含胶总厚裁膜，绕开元器件、焊点和夹持基准。轴位背面金属和锡峰限高 0.50 mm，70 个轴柱和 140 个焊点在底板上各有一处浅槽，首件逐点记录板弯、锡峰、塑柱和铝底的实测余量。[尺寸预算](MECHANICAL/THICKNESS.md) · [首件工单](FAB/first-article.md)

## 电路与制造

STM32F446ZEJ6 直连 70 个轴。每轴的信号和接地焊盘、每颗白色背光和其 2.7 kΩ 限流电阻，在四页 KiCad 原理图与对应 PCB 中逐一绑定。独立的 Caps Lock 指示灯位于正面，背光总开关用 R10 下拉。固件从片内存储器读取用户映射。[原理图](PCB/Atelier65-schematic.pdf) · [板图核对](PCB/schematic-check.json) · [生产 PCB](PCB/Atelier65-F446-1k.kicad_pcb)

与上一版 70 键主板相比，替换 J1 后其余 268 个器件的位置和角度相同。原 KEY_03、KEY_04 和第 8 键背光走线经过新壳脚铜盘，原 KEY_07 的过孔也占用壳脚位置，因此这些线局部改道。ESD 器件至主控的两条 USB 数据线和两条晶振线保留原走向。板上原生规则、制板铜层开短路、钢网开口和器件立体净距分别记录在下面的报告中。[布线对照](progress/production-routing.json) · [KiCad DRC](PCB/drc.json) · [制造核对](FAB/release-check.json) · [整机与器件净距](MECHANICAL/review/assembly-check.json)

## 固件与 Windows 工具

Windows 工具通过 Vial Raw HID 修改单键和 Fn 组合，写入后从设备读回核对。默认长按 Fn，将顶排 1 至 = 映射为 F1 至 F12；两个额外层允许将普通键设为前缀并保留单点键值。验收包括正式固件上的长按、松开恢复、写入、冷启动及出厂重置。实板 USB 枚举、功耗和机械配合列入首件工单。[Windows 配置工具](Windows/README.md) · [界面与固件联测](Windows/ui-check.json) · [固件验收](FIRMWARE/verification.json)

原 68 键直焊版及其布线、3u 键帽和平衡器评估在历史版中保留。[68 键首件版本](https://github.com/isarmg/keyboard/tree/0dee8529d1566493db2b021a8dc683ea7333623e)
