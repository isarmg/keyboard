# Atelier65 70 键直焊版进度

## 键盘与机壳

底排原 3u 区域现为 1u 空格、PgUp、PgDn，随后仍是 Home、End。新增的 SW69 与 SW70 分别使用 PG10/D8、PD9/K9，原 SW61 继续接 PF3/E2。布局、USB、螺钉、轴扣和键帽装配共同使用设计坐标。70 个轴孔全部采用 14.20 × 14.20 mm 开口。原平衡器的两侧导孔和钢丝槽均已移除。[引脚表](PCB/key-pin-map.csv) · [底排实体剖面](MECHANICAL/review/Atelier65-bottom-row.png) · [机壳检验](MECHANICAL/review/housing-inspection.json)

当前壳体厚 7.70 mm。7.30 mm 为减薄试件建议，仍须实测 140 个轴焊点的背面高度、USB 焊脚、锁紧后的板弯和盲螺纹。现行加工尺寸以随包 STEP 及尺寸图为准。[尺寸预算](MECHANICAL/THICKNESS.md) · [首件工单](FAB/first-article.md)

## 电路与制造

STM32F446ZEJ6 直连 70 个轴。每轴的信号和接地焊盘、每颗白色背光和其 2.7 kΩ 限流电阻，在四页 KiCad 原理图与对应 PCB 中逐一绑定。独立的 Caps Lock 指示灯位于正面，背光总开关用 R10 下拉。固件从片内存储器读取用户映射。[原理图](PCB/Atelier65-schematic.pdf) · [板图核对](PCB/schematic-check.json) · [生产 PCB](PCB/Atelier65-F446-1k.kicad_pcb)

两根新增输入使用球外引线和贯通过孔。新孔与原键位走线的实际间距、PCB 原生 DRC、制造后铜层开短路、钢网开口，以及与机壳相关的庭院投影复核均有单独记录。[布线对照](progress/production-routing.json) · [KiCad DRC](PCB/drc.json) · [制造核对](FAB/release-check.json) · [整机与器件净距](MECHANICAL/review/assembly-check.json)

## 固件与 Windows 工具

Windows 工具通过 Vial Raw HID 修改单键和 Fn 组合，写入后从设备读回核对。默认长按 Fn，将顶排 1 至 = 映射为 F1 至 F12；两个额外层允许将普通键设为前缀并保留单点键值。验收包括正式固件上的长按、松开恢复、写入、冷启动及出厂重置。实板 USB 枚举、功耗和机械配合列入首件工单。[Windows 配置工具](Windows/README.md) · [界面与固件联测](Windows/ui-check.json) · [固件验收](FIRMWARE/verification.json)

原 68 键直焊版及其布线、3u 键帽和平衡器评估在历史版中保留。[68 键首件版本](https://github.com/isarmg/keyboard/tree/0dee8529d1566493db2b021a8dc683ea7333623e)
