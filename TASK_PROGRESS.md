# 四层键盘改板进度

当前为布线审阅版。KiCad 10.0.8 报告 **16 项未连接**，均为独立按键信号。其余错误为 0。此稿仍待完成布线才可投板。[当前主板](PCB/Atelier65-F446-1k.kicad_pcb) · [全板 DRC](PCB/drc.json)

主板 SHA-256 为 `42ff9acb025e4e24d10d256db20fed7997da86b7efd09f566f39b8b873f68ee8`。

## 本轮已验证

- 停工版的 31 项未连接已降到 16 项。6 组候选引出线已接至相应按键。3.3 V、VBUS、GND、SWCLK 和第 21 键背光支路通过连通性检查。[全板 DRC](PCB/drc.json)
- 板厚 0.80 mm，四层。校核了停工版的板框、固定孔位，以及 68 键 GPIO 和背光焊盘的网络定义。固件引脚定义与 PCB 引脚表一致，随附 BIN 的 SHA-256 与既有验证记录一致。[板级校验](PCB/verification.json) · [固件验证记录](FIRMWARE/verification.json)
- 异网走线和过孔至轴脚焊环的最小净距为 **1.829 mm**，至轴定位孔和安装孔孔壁的最小净距分别为 **1.829 mm** 和 **2.739 mm**。68 组背光 LED 和限流电阻的最小净距为 **5.494 mm**。净距报告包括四层铺铜及逐孔结果。[净距报告](progress/current-clearance.json)
- USB 主差分对的两条走线中心线均由 In1.Cu 地铜覆盖。连接器端保留原有换层过孔处的地铜避空，投影测量结果与停工版一致。[USB 地参考复核](progress/current-usb-reference.json)
- 清理了已连通网络的悬空铜和重叠丝印。DRC 仍有 189 项庭院投影警告、24 项走线悬空、8 项过孔悬空及 1 项封装库比对警告。库比对警告对应 Y1 的丝印缩短。[全板 DRC](PCB/drc.json)

## 剩余按键信号

`KEY_01`、`KEY_10`、`KEY_16`、`KEY_28`、`KEY_38`、`KEY_42`、`KEY_43`、`KEY_44`、`KEY_46`、`KEY_55`、`KEY_58`、`KEY_60`、`KEY_61`、`KEY_62`、`KEY_64`、`KEY_66`。

剩余信号集中在主控扇出区。候选线路曾触发轴孔净距错误或切断局部地铜。投板用 Gerber、钻孔、钢网和贴装坐标仍待布线闭合并通过全板复核后生成。

## 机械审阅

已用本版 PCB 导出裸板、贴装板和整机 STEP。检查采用标称封装包络和 USB 连接器包络，覆盖贴装板抬升、平移、最后抬高、就位和底壳闭合。各检查位姿均未检出体积干涉，C6 到就位上壳的名义净距为 **1.376 mm**。整机模型中的轴体和键帽采用标称外形。[装配报告](MECHANICAL/review/assembly-check.json)

[裸板 STEP](MECHANICAL/review/Atelier65-Bare-PCB.step) · [贴装板 STEP](MECHANICAL/review/Atelier65-Populated-PCB.step) · [整机 STEP](MECHANICAL/review/Atelier65-Assembly.step) · [顶层板图](progress/board-top.png) · [底层板图](progress/board-bottom.png)

## 停工记录

停工版工程位于提交 `9b54f70`。早期位置、走线和装配报告分别对应各自的 PCB 快照。[摆位对照](progress/placement-comparison.png) · [前一轮装配报告](progress/placement-fit.json) · [停工时的引出线补丁](progress/fresh-escape.json)
