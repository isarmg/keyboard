# Atelier65 首件生产文件

| 交付 | 内容 |
| --- | --- |
| [制板包](Atelier65-PCB-fabrication.zip) | 四层 Gerber X2、板框、PTH/NPTH、两组激光盲孔、填孔坐标、IPC-D-356 和板厂说明 |
| [贴装包](Atelier65-PCB-assembly.zip) | BOM、176 个正面回流坐标、正面钢网、J1 夹板焊接说明、68 个插件轴位及固件 |
| [上壳和底壳](../MECHANICAL/CASE.md) | 68 个 R1.00 轴位、九组螺钉座、后侧壁 USB 轮廓通孔及加工检验图 |
| [版本校验](verification.json) | 主板、固件、制板包及贴装包 SHA-256 |

PCB 为 **260.60 × 89.20 mm、0.80 mm 四层 FR-4、ENIG**。486 个通孔过孔、11 个 L1–L2 及 10 个 L3–L4 激光盲孔。填孔表共 31 处，包括 24 个布线过孔和 J1 的 7 个双面焊盘层间孔。J1 的两个后伸鱼叉耳夹焊在板边，板边到 J1 焊盘铜箔的标称退让为 0.20 mm。USB 开槽以 X=135.50 mm 对称，槽宽 9.96 ±0.05 mm，两内角 R0.50 mm。主板与金属壳左右各留 0.50 mm，距母座根部 0.30 mm。[开槽装配横剖，第 2 页](../MECHANICAL/review/Atelier65-case-machining.pdf)

本轮制板包包含同层修整的按键信号与背光支路。贴装包使用 R9 的新位置，主板坐标为 (26.50, 37.25) mm。背光供电线最宽 0.70 mm，底层模拟 3.3 V 供电线最宽 0.35 mm。本轮未重跑 DRC，仓库中已有的报告对应上一版设计提交 `e5adb4b`。[本轮主板改动](../progress/routing-refinement.json) · [上版 DRC](../PCB/drc.json)

裸座型号为 HK-TYCF-J7C-0165B。C2 使用 Murata GRM188Z71A475KE15D，0603，最高 0.95 mm。正面回流后将裸座夹焊到主板。接口端倾斜送入上壳后侧壁的通孔，再抬平主板、装轴、焊接、合上平底板。固件写入 0x08000000，当前使用样机 USB VID/PID FEED:676D。首件记录须覆盖正反插枚举、68 键、背光、挂起恢复、电流、齐平度和接口焊耳的轴向承载力。[接口装配及实测项目](../MECHANICAL/USB/README.md) · [固件](../FIRMWARE/README.md)
