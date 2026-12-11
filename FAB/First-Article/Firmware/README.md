# Atelier65 STM32G0B1CEU6 首件刷写固件

| PCB | 文件 | QMK 键盘目标 | 键位 |
| --- | --- | --- | --- |
| 70 键完整版 | [Atelier65-70-key-G0B1.bin](Atelier65-70-key-G0B1.bin) | atelier65_g0b1:default | 5×14 COL2ROW |
| 4×4 试样 | [Atelier65-4x4-G0B1.bin](Atelier65-4x4-G0B1.bin) | atelier65_g0b1_4x4:default | 4×4 COL2ROW |

从 GitHub 点文件名后选择 **Download raw file**（下载原始文件），不要把网页另存为 .bin。两版不可混刷，不适用于 F446 或旧 5×15。刷前可用本目录 `SHA256SUMS` 对比下载文件。

## STM32CubeProgrammer（Windows）

1. 通过 USB-C 数据线接板。如果设备显示 **STM32 BOOTLOADER**（系统 DFU）并能在 CubeProgrammer 的 USB 接口中连接，可直接用 USB。普通键盘模式不能写入。
2. 已刷过这版且能打开 Bootmagic 时，可按住左上角键再插 USB-C：完整版是 Esc，4×4 是 1。Bootmagic 会重置保存的键位设置。空白板、USB 不枚举或者无法进入 DFU 时，走下面的 SWD。
3. 选对 .bin，写入地址 `0x08000000`，开启写后校验。只写程序区、不做全片擦除（除非有意清除已有设置）。烧完断电重插，按板型核对键位和背光。

## 首次烧录或救板：ST‑LINK / SWD

板子用 USB-C 供电。探头与目标板共地：TP2=GND；TP3=SWDIO、TP4=SWCLK；TP5=NRST，必要时用 Connect Under Reset。探头有 **VTref 输入**时接 TP1=3.3 V，仅作目标电平参考；不要把探头的 3.3 V/5 V 电源输出接到已由 USB 供电的板子。程序写入起址同上。

## 构建与验证

工程源提交 `beed638709c9d7511fc8548d02c87b71a1fad2cd`；Vial-QMK 固定提交 `dd43959ae5c08d8a28d38a1acf7b04e86b14a344`，子模块按各自源码 `needed`；GNU Arm Embedded GCC 15.2.1、QMK CLI 1.2.0、Unicorn 2.1.4。两版通过 QMK 严格 lint、Flash/USB 描述符检查、仿真的实际 Cortex-M0+ 单键及组合键扫描。USB 端点间隔 1 ms 不等于实际延迟；实体板上电、枚举、USB 插向和硬件按键未测试。这是首件验证固件，不是量产 USB VID/PID 分配。

两次清洁构建生成的各自 BIN 逐字节一致。
