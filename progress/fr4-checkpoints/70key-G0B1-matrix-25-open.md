# Atelier65 完整版 70 键 · G0B1 矩阵布线存档

**未完成，不能打样。** 仅 KiCad 源代码、复核脚本和未编译的 QMK 引脚草案；没有生产数据。4×4 试样未改。

- 四层普通 0.80 mm FR‑4，新增过孔机械通钻 Ø0.30 mm。
- STM32G0B1CEU6，5×15 COL2ROW，15 列均接 GPIOB，同一轮逐行选通并读列，不拆扫描组；每键一颗二极管。
- 5 行、70 条按键到二极管支线及 USB 数据对已连通；KiCad 剩 25 个未连接点、0 个规则错误、0 个原理图一致性差异，另有 223 条警告。
- 四层 Gerber 和钻孔回读未发现短路；复核 139 个新增过孔，未穿过印有锡膏的开窗，最小几何间距 0.175 mm。USB 接口走线和回流采样未比上一版退化，非 USB 实测。
- 移开与上壳过近的 D221，按器件包络复核最小净空至少 0.31 mm。尚未做实物装配、固件或 USB 枚举验收。

PCB SHA-256: `2e8fb5b79d9fd7a7c125ba07d7143a4b21034f5bcbc634b4b4c040679e9f5b4f`

[KiCad 源码 ZIP（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/progress/fr4-checkpoints/Atelier65-70key-G0B1-matrix-25-open-source.zip)

ZIP SHA-256: `6fc642342b2d57a101efea6332868c7a5e4ca3333bc00d159d5ce8b96daf7dfe`
