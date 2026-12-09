# Atelier65 四层键盘

68 键 GPIO 直连，STM32F446ZEJ6，独立白色背光，QMK 1 kHz，0.80 mm 四层主板。

USB 2.0 Type-C 裸母座直接夹焊在主板上，金属口面与键盘外侧齐平。后侧壁按母座金属轮廓开 9.26 × 3.46 mm 通孔。侧壁限制横向偏移，引脚端自带的两个后伸金属耳焊在主板上，承担轴向插拔力。主板槽宽 9.96 mm，左右各留 0.50 mm，根部留 0.30 mm。平底板后缘与两侧保持齐直。接口以虹康 SHK-31604 为结构参考，采购裸座 **HK-TYCF-J7C-0165B**。[装配说明和厂家图纸](MECHANICAL/USB/README.md) · [KiCad 工程](PCB/Atelier65-F446-1k.kicad_pro)

![USB-C 装配纵剖、侧壁孔口横剖及主板上的两个根部固定耳](MECHANICAL/review/Atelier65-USB-port-section.png)

## 主控区与平衡器

SW7、SW8、SW21、SW22 之间共用一个 **33.20 × 33.20 mm、四角 R5.00 mm** 的铣槽，与四个轴孔的外包络对齐。槽从上壳内侧 Z=4.20 铣到 Z=6.00，深 1.80 mm。四个角落在轴孔内，俯视成品时能看到的是四个轴孔之间对称的十字面。[上壳 STEP](MECHANICAL/STP/ATELIER65_UPPER.stp) · [机壳加工尺寸](MECHANICAL/CASE.md)

![主控区上壳实体截面及同坐标的 PCB 焊盘](MECHANICAL/review/Atelier65-controller-pocket.png)

68 个轴孔均为 14.20 × 14.20 mm、四角 R1.00 mm。每侧卡扣槽的退让统一为 **0.50 mm**，中间直段长 7.50 mm。两端各由一对 R0.50 相切圆弧接回轴孔直壁。空格键的两处平衡器导向孔使用同一 T 形轮廓，短端中央键口宽 1.70 mm、伸出 1.10 mm，每个转角只用一段 R0.20。九组螺钉座、USB 侧壁孔和 Caps Lock 同心灯孔的尺寸见加工图。[平衡器实际截面](MECHANICAL/review/Atelier65-stabilizer-window.png) · [加工检验图](MECHANICAL/review/Atelier65-case-machining.pdf)

## 主板与生产文件

C1 位于主控腔内，C102 位于 SW20 下方，C26 靠近主控复位端。三者均在正面。主板、贴装坐标和钢网均从同一 KiCad 工程导出。文件用于首件打样。已有 DRC 属于提交 `e5adb4b`，本次未运行 DRC、整机干涉验收或实物试装。[制板和贴装文件](FAB/README.md) · [本版任务进度](TASK_PROGRESS.md) · [历史 DRC](PCB/drc.json) · [主板正面](progress/board-top.png) · [主板背面](progress/board-bottom.png)

## 整机侧剖

整机 STEP 沿 X=145.00 mm 剖开，切面穿过五排按键的轴心。银灰色为上下壳的加工截面，米白色为键帽，琥珀色为轴壳，青绿色为轴心，深绿色板面的黄褐色截面为主板基材。轴体、键帽和贴装器件采用标称装配几何。[整机 STEP](MECHANICAL/review/Atelier65-Assembly.step) · [本次装配文件](MECHANICAL/review/assembly-export.json)

![穿过五排按键轴心的整机 CAD 侧剖](MECHANICAL/review/Atelier65-side-cutaway.png)

## 从源文件重建

[共用尺寸与坐标](hardware_design.py)定义轴孔、卡扣、主控腔、USB 和平衡器接口。[轴位表](PCB/key-pin-map.csv)记录 68 键的位置、引脚与卡扣方向。[上壳](MECHANICAL/model/upper.py)和[底壳](MECHANICAL/model/base.py)从毛坯建模。整机从当前 PCB 读取钻孔、元件位置、旋转角和装配面。

从仓库根目录运行。机壳建模使用 Python 3 与 CadQuery 2.7；整机和生产包还需 KiCad 10 的 `pcbnew` 和 `kicad-cli`。加工图使用 Matplotlib 与中文字体，彩色侧剖渲染使用 Blender 4 和 Inkscape。

```sh
python3 -m MECHANICAL.build --output build/mechanical --drawings --section
python3 FAB/export.py --output build/fab
```

仅加工上下壳可用 `python3 -m MECHANICAL.build --housing-only`。整机 STEP、截面图和源文件摘要位于输出目录的 `review/`，机加工实体位于 `STP/`。主板和机壳检验工具及布线候选工具均可用 `--help` 查看输入参数。[主板检验](PCB/verify_board.py) · [机壳检验](MECHANICAL/verify_case.py) · [布线工具](PCB/optimize_routing.py)
