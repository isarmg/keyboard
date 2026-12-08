# Atelier65 四层键盘 · 布线进行中

已完成的改动、31 项未连接的分布、候选走线及后续验收项目见[任务进度](TASK_PROGRESS.md)。

2026-12-09 停工快照。当前 PCB 为 0.80 mm 四层板，STM32F446ZEJ6，68 键直连，每键独立白光 LED，QMK 1 kHz。

用 KiCad 打开 [当前工程](PCB/Atelier65-F446-1k.kicad_pro)。[最新 DRC](PCB/drc.json) 记录 31 项未连接和 247 项警告。此版仍在布线，尚不能投板。当前 PCB 的 SHA-256 为 `e1e5ca2297ed1306b4491ac17a779238dcf44f6867d3e0ad1627d96f9f1eefdd`。

背光开关 U5 和 68 颗限流电阻已换位。[摆位前后对照](progress/placement-comparison.png) 来自摆位阶段。主板最终整机 STEP、Gerber、钢网及最终干涉检查待布线定稿后更新。

[最后一轮候选引出线](progress/fresh-escape.json) 已完成 6/25 个引出任务。其中 110 条线段或过孔记录另存为补丁，尚未并入当前 PCB。[前一版 PCB](progress/second.kicad_pcb) 与同目录的 second-drc.json 配套。其余标有 repair 或 placement 的报告对应各自的中间版。
