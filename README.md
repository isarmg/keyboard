# Atelier65 四层键盘

68 键 GPIO 直连，STM32F446ZEJ6，独立白色背光，QMK 1 kHz，0.80 mm 四层主板。

USB 2.0 Type-C 裸母座直接夹焊在主板上，金属口面与键盘外侧齐平。后侧壁按母座金属轮廓开 9.26 × 3.46 mm 通孔。侧壁限制横向偏移，引脚端自带的两个后伸金属耳焊在主板上，承担轴向插拔力。主板槽宽 9.96 mm，左右各留 0.50 mm，根部留 0.30 mm。平底板后缘与两侧保持齐直。接口以虹康 SHK-31604 为结构参考，采购裸座 **HK-TYCF-J7C-0165B**。[装配说明和厂家图纸](MECHANICAL/USB/README.md) · [KiCad 工程](PCB/Atelier65-F446-1k.kicad_pro)

![USB-C 装配纵剖、侧壁孔口横剖及主板上的两个根部固定耳](MECHANICAL/review/Atelier65-USB-port-section.png)

本版调整了 23 个背光限流电阻和 4 个电容。四层走线总长从 9,506.95 mm 缩短至 9,141.81 mm，布线过孔从 512 个减至 507 个。约 1.30 m 背光电源走线得到加宽，最宽 0.45 mm。第 3 层接地铜覆盖到五排按键下方。[布线与摆位对照图](progress/placement-comparison.png) · [逐网络测量](progress/routing-optimization.json) · [主板正面](progress/board-top.png) · [主板背面](progress/board-bottom.png)

KiCad 10.0.8 全板报告 0 个错误、0 个未连接，保留 185 个封装庭院投影警告。当前制板、贴装和 CNC 文件用于首件。批量放行待实测端子连续性、正反插枚举、齐平度和抗拔力。[生产文件](FAB/README.md) · [全板 DRC](PCB/drc.json) · [任务进度](TASK_PROGRESS.md)

## 轴孔与合壳

68 个轴孔为 14.20 × 14.20 mm，四角均为 R1.00 mm。上壳四个外角的内壁圆弧贯穿 6.20 mm 全高。SW66 旁及对侧四段侧壁已填平。Caps Lock 灯与限流电阻共用一个 7.40 × 3.40 mm、四角 R1 的槽，外侧出光孔为 Ø2.00 mm。九个 PCB 安装位与底壳支承台、沉头孔及上壳盲螺纹同轴。[机壳加工说明](MECHANICAL/CASE.md) · [三页加工检验图](MECHANICAL/review/Atelier65-case-machining.pdf) · [四个外角](MECHANICAL/review/Atelier65-case-corners.png) · [侧壁与灯槽实图](MECHANICAL/review/Atelier65-machining-details.png)

## 整机侧剖

下图取自上一版整机的同一剖面。本版整机 STEP 沿 X=145.00 mm 剖开，切面穿过五排按键的轴心。银灰色为上下壳的加工截面，米白色为键帽，琥珀色为轴壳，青绿色为轴心，深绿色板面的黄褐色截面为主板基材。轴体、键帽和贴装器件采用标称装配几何。[整机 STEP](MECHANICAL/review/Atelier65-Assembly.step)

![穿过五排按键轴心的整机 CAD 侧剖](MECHANICAL/review/Atelier65-side-cutaway.png)
