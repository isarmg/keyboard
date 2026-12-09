# Atelier65 四层键盘

0.80 mm 四层板，STM32F446ZEJ6，68 键 GPIO 直连，每键白光背光，QMK 1 kHz。

**布线和布局优化版已通过 KiCad 10.0.8 全板复核。** 0 项错误，0 项未连接，0 项走线末端警告。[生产文件](FAB/README.md) · [KiCad 工程](PCB/Atelier65-F446-1k.kicad_pro) · [全板 DRC](PCB/drc.json)

全板走线缩短 411.75 mm，减少 12 个过孔，调整了 69 个贴装器件。[优化前后对比](TASK_PROGRESS.md)

- 制板包包含四层 Gerber、铣边、通孔和激光盲孔、树脂塞孔及铜填孔位置，以及裸板电测网表。[下载制板包](FAB/Atelier65-PCB-fabrication.zip)
- 贴装包包含正面钢网、177 个贴装坐标、采购 BOM、68 个插件轴位和刷写镜像。[下载贴装包](FAB/Atelier65-PCB-assembly.zip)
- 裸板、贴装板和整机 STEP 对应同一版主板。装配检查使用标称器件包络。[整机 STEP](MECHANICAL/review/Atelier65-Assembly.step) · [装配检查](MECHANICAL/review/assembly-check.json)

本版完成布线、电气规则和 CAD 装配验证。首件实物的刷写、USB、按键、背光和装壳尚待工厂检验。目前固件使用私有样机 VID/PID。[任务进度](TASK_PROGRESS.md) · [固件](FIRMWARE/README.md)

## 整机侧剖

剖面穿过五颗轴的中心。象牙白为键帽，琥珀色为轴壳，青色为轴心，绿色为主板，灰色为上下壳。键帽、轴体和电子器件取自装配模型的标称外形。[整机 STEP](MECHANICAL/review/Atelier65-Assembly.step)

![Atelier65 整机侧剖，包含五排键帽、轴体、主板和外壳](MECHANICAL/review/Atelier65-side-cutaway.png)
