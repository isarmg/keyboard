# Atelier65 70 键 G0B1 矩阵原理图验证版

本阶段仅包含原理图、足印库和固件键盘定义草稿。无 PCB 布线、Gerber、钻孔或可刷写镜像。不可下单；不替换直连正式文件，不更新 4×4。

- MCU：STM32G0B1CEU6（非 N 封装变体）；行 PA0–PA4，列 PB0–PB14，列到行二极管。USB PA11/PA12，SWD PA13/PA14，背光 PA5，Caps PA6，VBUS 检测 PA8，复位 PF2。PA14 与 BOOT0 共用，不使用旧独立 BOOT0 电路。
- 扫描保持普通 5×15，保留 70 个 Vial 坐标；不分三组。PCB 下阶段按普通四层、0.80 mm、0.30 mm 机械通孔。
- KiCad 原理图 ERC 0 项；导出网表交叉验了 70 条独立二极管支路、20 根矩阵线、USB/SWD/背光、QFN 裸焊盘接地及保留原外围网络；去除 F446 专用 VCAP 和外部晶振网络。原工程文件名沿用是为了保留 KiCad 页实例引用。
- 固件草稿不是可刷入的配置。现用 Vial-QMK 的通用 G0B1XB 平台虽已有内部 48 MHz USB 时钟选项，仍须核对 CE 的 Flash 设备配置、Vial 持久化、USB 冷启动与挂起、DFU 和 1 ms 报告。最终足印、侧向/装配余量和 PCB 电气仍待验收。

[ST 芯片手册](https://www.st.com/resource/en/datasheet/stm32g0b1ce.pdf) · [ST 硬件指南](https://www.st.com/resource/en/application_note/an5096-getting-started-with-stm32g0-mcus-hardware-development-stmicroelectronics.pdf)

[原理图 ZIP（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/progress/fr4-checkpoints/Atelier65-70key-G0B1-matrix-schematic-source.zip)

ZIP SHA-256: `0d77dbe802cedfd2971b059c7aef065266dd4a8acb35b0ec0d72967f53c3965f`.
