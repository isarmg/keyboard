# 四层键盘生产版

已完成审阅版剩下的 16 路按键和铺铜连通修复。KiCad 10.0.8 报告 **0 项错误、0 项未连接**。剩余 189 项庭院投影警告，涉及现有贴装和轴体的平面投影，另有18 项走线末端提示。安装干涉以同版三维模型复核。[PCB](PCB/Atelier65-F446-1k.kicad_pcb) · [全板 DRC](PCB/drc.json) · [装配检查](MECHANICAL/review/assembly-check.json)

主板 SHA-256 为 `fe3508b7495abf724ae76e319184f0a7225e8462ab27720a232eea62117d064f`。

## 电气和机械

- 校核 0.80 mm 板厚、四层板框、固定孔、68 键 GPIO 和 68 组背光网络。刷写镜像所含按键引脚与引脚表一致。[板级校验](PCB/verification.json) · [固件验证](FIRMWARE/verification.json)
- 异网走线和过孔至轴脚焊环的最小净距为 **1.814 mm**，至轴定位孔、安装孔孔壁的最小净距分别为 **1.780 mm**、**2.534 mm**。报告同时记录孔周铺铜。[轴孔与安装孔净距](progress/current-clearance.json)
- USB_DP 与 USB_DN 主差分对的中心线均有 In1.Cu 地铜覆盖。连接器端的既有换层和避空经同样的投影复核。[USB 地参考](progress/current-usb-reference.json)
- 重建裸板、贴装板和整机 STEP。按抬升、平移、最后抬高、就位和底壳闭合检查，模型未检出体积干涉。C6 至上壳的名义净距为 **1.376 mm**。[裸板 STEP](MECHANICAL/review/Atelier65-Bare-PCB.step) · [贴装板 STEP](MECHANICAL/review/Atelier65-Populated-PCB.step) · [整机 STEP](MECHANICAL/review/Atelier65-Assembly.step)

## 制造交接

四层板使用 L1–L2 激光盲孔 12 个、L3–L4 激光盲孔 10 个。制板包内含 29 个与正面可焊焊盘重叠、需要填孔和平坦化的过孔位置。首件实物检验尚待完成。[工艺与下单文件](FAB/README.md) · [顶层板图](progress/board-top.png) · [底层板图](progress/board-bottom.png)

布线审阅版位于提交 `4a4cf62`，早期停工版位于 `9b54f70`。
