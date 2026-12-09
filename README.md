# Atelier65 四层键盘

68 键 GPIO 直连，STM32F446ZEJ6，独立白色背光，QMK 1 kHz，0.80 mm 四层主板。

USB 2.0 Type-C 裸母座直接夹焊在主板上，金属口面与后壁标称齐平。两个后伸固定耳位于引脚端，机壳通过固定套的挡肩承受插拔力。接口以虹康 SHK-31604 为结构参考，采购裸座 **HK-TYCF-J7C-0165B**。[装配说明和厂家图纸](MECHANICAL/USB/README.md) · [KiCad 工程](PCB/Atelier65-F446-1k.kicad_pro)

![USB-C 装配纵剖及主板上的两个根部固定耳](MECHANICAL/review/Atelier65-USB-port-section.png)

KiCad 10.0.8 全板报告 0 个错误、0 个未连接，保留 185 个封装庭院投影警告。当前制板、贴装和 CNC 文件用于首件。批量放行待实测端子连续性、正反插枚举、齐平度和抗拔力。[生产文件](FAB/README.md) · [全板 DRC](PCB/drc.json) · [任务进度](TASK_PROGRESS.md)

## 整机侧剖

整机 STEP 沿 X=145.00 mm 剖开，切面穿过五排按键的轴心。银灰色为上下壳的加工截面，米白色为键帽，琥珀色为轴壳，青绿色为轴心，深绿色板面的黄褐色截面为主板基材。轴体、键帽和贴装器件采用标称装配几何。[整机 STEP](MECHANICAL/review/Atelier65-Assembly.step)

![穿过五排按键轴心的整机 CAD 侧剖](MECHANICAL/review/Atelier65-side-cutaway.png)
