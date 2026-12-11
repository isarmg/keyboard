# Atelier65 完整版 70 键 · G0B1 矩阵布线闭合

**布线已闭合；这是源码检查点，不是可直接下单的生产包。** 不包含制造文件或可刷入固件。4×4 试样、外壳、USB-C 插座和灯位未改。

- 四层普通 0.80 mm FR‑4；本轮新增过孔均为 Ø0.30 mm 机械通孔。
- STM32G0B1CEU6，5×15 COL2ROW，每键一颗二极管；15 列均接 GPIOB。保留逐行选通，不分扫描组。
- KiCad：0 未连接、0 规则错误、0 原理图与 PCB 不一致；ERC 0。220 条警告仍需复核，包括 199 条庭院投影、11 条线头、2 个过孔和 8 条丝印警告。
- 四层 Gerber 与 Excellon/IPC-D-356 独立回读：178 个命名网络，0 开路、0 短路。USB 数据线与前一基准采样回流掩码完全相同；这不是 USB 实物信号测试。
- 207 个新增钻孔未与锡膏开口重叠，最近约 0.141 mm（USB 电源检测过孔）。该几何检验不代替工厂 DFM。
- 尚未验证 G0B1 正式固件构建、USB 枚举、矩阵多键、供电或实物装配；不应用 F446 固件刷此板。

PCB SHA-256: `9aea4357197bb8080454a0c9858feea14a8387ac05637f9d2d5950128e0cb948`

[KiCad 源码 ZIP（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/progress/fr4-checkpoints/Atelier65-70key-G0B1-matrix-routed-source.zip)

ZIP SHA-256: `568fb73b674a09469246dfafb519240f49d6976aa86e68d1ae824fca1e76f5e3`
