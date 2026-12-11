# Atelier65 完整版 70 键 · G0B1 矩阵布线闭合

**布线已闭合；这是源码检查点，不是可直接下单的生产包。** 不包含制造文件或可刷入固件。4×4 试样、外壳、USB-C 插座和灯位未改。

- 四层普通 0.80 mm FR‑4；本轮新增过孔均为 Ø0.30 mm 机械通孔。
- STM32G0B1CEU6，5×15 COL2ROW，每键一颗二极管；15 列均接 GPIOB。保留逐行选通，不分扫描组。
- KiCad：0 未连接、0 规则错误、0 原理图与 PCB 不一致；ERC 0。210 条警告仍需复核，包括 199 条庭院投影、1 条线头、2 个过孔和 8 条丝印警告。
- 四层 Gerber 与 Excellon/IPC-D-356 独立回读：178 个命名网络，0 开路、0 短路。USB 数据线与前一基准采样回流掩码完全相同；这不是 USB 实物信号测试。
- 207 个新增钻孔未与锡膏开口重叠，最近约 0.141 mm（USB 电源检测过孔）。该几何检验不代替工厂 DFM。
- 清理无用线头后再次通过相同核验；原理图对照固件草案，70 键位置、5 行 15 列 GPIO 与 COL2ROW 全部匹配。332 个封装的板上位置、焊盘和板框未移动；共 379 个过孔，均为 Ø0.30 mm 通孔。
- 尚未验证 G0B1 正式固件构建、USB 枚举、矩阵多键、供电或实物装配；不应用 F446 固件刷此板。

PCB SHA-256: `3c1d0ff918c77f858dd11918442e91ef64e85db4c21a2ab36bbbffc49024c662`

[KiCad 源码 ZIP（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/progress/fr4-checkpoints/Atelier65-70key-G0B1-matrix-clean-source.zip)

ZIP SHA-256: `e8b57d92aaa71668b8e9ac4cd76074d37b6e7c7e043aa904d4b6e5d22a8e746a`
