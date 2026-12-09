# Atelier65 四层键盘

68 键 GPIO 直连，STM32F446ZEJ6，独立白色背光，QMK 1 kHz，0.80 mm 四层主板。

USB 2.0 Type-C 裸母座直接夹焊在主板上，金属口面与键盘外侧齐平。后侧壁按母座金属轮廓开 9.26 × 3.46 mm 通孔。侧壁限制横向偏移，引脚端自带的两个后伸金属耳焊在主板上，承担轴向插拔力。主板槽宽 9.96 mm，左右各留 0.50 mm，根部留 0.30 mm。平底板后缘与两侧保持齐直。接口以虹康 SHK-31604 为结构参考，采购裸座 **HK-TYCF-J7C-0165B**。[装配说明和厂家图纸](MECHANICAL/USB/README.md) · [KiCad 工程](PCB/Atelier65-F446-1k.kicad_pro)

![USB-C 装配纵剖、侧壁孔口横剖及主板上的两个根部固定耳](MECHANICAL/review/Atelier65-USB-port-section.png)

本轮缩短了 38 路按键信号和 43 路背光电阻至 LED 的走线，四层走线总长由 9,141.81 mm 降至 9,113.44 mm。Caps Lock 限流电阻 R9 已移至现有装配空间。背光供电网又加宽 219.67 mm，最宽 0.70 mm，底层模拟 3.3 V 供电线加宽 32.04 mm。[本轮逐网改动](progress/routing-refinement.json) · [主板正面](progress/board-top.png) · [主板背面](progress/board-bottom.png)

制板、贴装和 CNC 文件用于首件。仓库中的 KiCad DRC 来自设计提交 `e5adb4b`，当时为 0 个错误、0 个未连接及 185 个封装庭院投影警告。本轮未重跑 DRC、板级净距和回流参考层检查。[生产文件](FAB/README.md) · [上版 DRC](PCB/drc.json) · [任务进度](TASK_PROGRESS.md)

## 轴孔与合壳

68 个轴孔为 14.20 × 14.20 mm，四角均为 R1.00 mm。每个轴位的卡扣槽肩部采用成对相切的 R0.50 mm 反向圆弧。上壳四个外角的内壁圆弧贯穿 6.20 mm 全高。SW66 旁及对侧四段侧壁已填平。空格键两处平衡器导向壁填实，窗口内角最大 R0.50 mm。Caps Lock 灯使用 Ø2.60 mm 内沉孔和同心的 Ø2.00 mm 出光孔。限流电阻 R9 移到 Q 键轴座下的现有空间。九个 PCB 安装位与底壳支承台、沉头孔及上壳盲螺纹同轴。[机壳加工说明](MECHANICAL/CASE.md) · [三页加工检验图](MECHANICAL/review/Atelier65-case-machining.pdf) · [四个外角](MECHANICAL/review/Atelier65-case-corners.png) · [侧壁与灯孔实图](MECHANICAL/review/Atelier65-machining-details.png) · [平衡器实图](MECHANICAL/review/Atelier65-stabilizer-window.png)

## 整机侧剖

下图取自 de18698 版。整机 STEP 沿 X=145.00 mm 剖开，切面穿过五排按键的轴心。银灰色为上下壳的加工截面，米白色为键帽，琥珀色为轴壳，青绿色为轴心，深绿色板面的黄褐色截面为主板基材。轴体、键帽和贴装器件采用标称装配几何。[整机 STEP](MECHANICAL/review/Atelier65-Assembly.step) · [本次装配文件](MECHANICAL/review/assembly-export.json)

![穿过五排按键轴心的整机 CAD 侧剖](MECHANICAL/review/Atelier65-side-cutaway.png)
