# Atelier65 完整版 70 键 · G0B1 矩阵布线存档

**未完成，不能打样。** 仅 KiCad 源代码、复核脚本和未编译的 QMK 引脚草案；没有生产数据。4×4 试样未改。

- 四层普通 0.80 mm FR‑4，新增过孔机械通钻 Ø0.30 mm。
- STM32G0B1CEU6，5×15 COL2ROW，15 列均接 GPIOB，同一轮逐行选通并读列，不拆扫描组；每键一颗二极管。
- 5 行、70 条按键到二极管支线及 USB 数据对已连通；KiCad 剩 13 个未连接点、0 个规则错误、0 个原理图一致性差异，另有 225 条警告（含仍未接完的过孔）。
- 四层 Gerber 和钻孔回读未发现短路；复核 168 个新增过孔，未穿过印有锡膏的开窗，最小几何间距 0.160 mm。USB 接口走线和回流采样未比上一版退化，非 USB 实测。
- 控制器复位 NRST、模拟电源 3V3_A 和大小写灯 CAPS_LED 已接通；背光使能外围支路已连通，主控端尚未接完。
- KCOL12 已接到主控；补齐五处接地端到地层的连接及 USB VBUS 分压器局部支线。分压器到主控仍未接。
- 补齐 LED122 地线，保留原灯位；局部重排底层 KROW3 和内层 LED 阳极走线。Gerber 回读不再有 GND 焊盘或过孔分裂。KiCad 还报一条不连到焊盘的 In2 地线残段；其余未接点是八个列网和四个控制器外围网。
- 移开与上壳过近的 D221，按器件包络复核最小净空至少 0.31 mm。尚未做实物装配、固件或 USB 枚举验收。

PCB SHA-256: `672467dcfd3d038395c9ae8d48748189db37d4abba77b8b79507cd4a66d38944`

[KiCad 源码 ZIP（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/progress/fr4-checkpoints/Atelier65-70key-G0B1-matrix-13-open-source.zip)

ZIP SHA-256: `6ea9be9cd2b9f441173ea342bd2922d0599af246e1c2cc59ab939f18aead82cd`
