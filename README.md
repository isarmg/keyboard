# Atelier65 四层键盘

68 键 GPIO 直连，STM32F446ZEJ6，独立白色背光，QMK 1 kHz，0.80 mm 四层主板。

USB 2.0 Type-C 裸母座直接夹焊在主板上，金属口面与键盘外侧齐平。后侧壁按母座金属轮廓开 9.26 × 3.46 mm 通孔，四角为 R1.52 mm。侧壁限制横向偏移，引脚端自带的两个后伸金属耳焊在主板上，承担轴向插拔力。主板槽宽 9.96 mm，左右各留 0.50 mm，根部留 0.30 mm。平底板后缘与两侧保持齐直。接口以虹康 SHK-31604 为结构参考，采购裸座 **HK-TYCF-J7C-0165B**。[装配说明和厂家图纸](MECHANICAL/USB/README.md) · [KiCad 工程](PCB/Atelier65-F446-1k.kicad_pro)

![USB-C 装配纵剖、侧壁孔口横剖及主板上的两个根部固定耳](MECHANICAL/review/Atelier65-USB-port-section.png)

## 主控区与平衡器

SW7、SW8、SW21、SW22 之间共用一个 **33.20 × 33.20 mm、四角 R5.00 mm** 的铣槽，与四个轴孔的外包络对齐。槽从上壳内侧 Z=4.20 铣到 Z=6.00，深 1.80 mm。四个角落在轴孔内，俯视成品时能看到的是四个轴孔之间对称的十字面。[上壳 STEP](MECHANICAL/STP/ATELIER65_UPPER.stp) · [机壳加工尺寸](MECHANICAL/CASE.md)

![主控区上壳实体截面及同坐标的 PCB 焊盘](MECHANICAL/review/Atelier65-controller-pocket.png)

68 个轴孔均为 14.20 × 14.20 mm、四角 R1.00 mm。每侧卡扣槽的退让统一为 **0.50 mm**，中间直段长 7.50 mm。两端各由一对 R0.50 相切圆弧接回轴孔直壁。空格键的两处平衡器导向孔使用同一 T 形轮廓，短端中央键口宽 1.70 mm、伸出 1.10 mm，每个转角只用一段 R0.20。九组螺钉座、USB 侧壁孔和 Caps Lock 同心灯孔的尺寸见加工图。[平衡器实际截面](MECHANICAL/review/Atelier65-stabilizer-window.png) · [加工检验图](MECHANICAL/review/Atelier65-case-machining.pdf)

## 键帽外形

整机的 68 枚键帽逐键采用原始布局 SVG 中的闭合轮廓。67 枚 1u 帽的俯视外跨为 17 × 17 mm，SW61 的 3u 空格帽为 55 × 17 mm。1u 节距 19 mm，相邻帽裙的标称直边间隙为 2 mm。冠顶外沿和下裙外沿共用同一条 iOS G4 轮廓，外侧壁与顶面成 90°。一体 POM-C 帽的竖直侧壁高 3.40 mm，含突出母座的整件高 3.85 mm。帽内采用带四个弹指的中心十字母座，空格帽两端另设平衡器样座。键帽打样时以 SVG 核对俯视外缘，以 STEP 核对高度及帽轴配合。[原始 68 键轮廓](LAYOUT/Atelier65-Grid190-68-Front.svg) · [键帽 STEP 与配合尺寸](MECHANICAL/KEYCAPS.md)

![从成品 STEP 回读的键帽顶视叠图与装配侧剖](MECHANICAL/review/Atelier65-keycap-geometry.png)

直焊版整机的 PCB 正面至轴壳底为 1.40 mm。以板背贴底、轴座正面回流为候选结构，保持现有轴高可得到 3.20 mm；若让定位柱底与板背齐平，则为 2.50 mm。两种板位及轴脚插合深度见尺寸表。[正面热插拔的高度预算](MECHANICAL/CASE.md#正面热插拔的高度预算)

现有直焊壳体厚 7.70 mm，含键帽总高 16.00 mm。原 3u 平衡器的钢丝槽下有 0.80 mm 铝材；7.50 mm 的试件方案和再减薄时的几何限制见[底壳尺寸评估](MECHANICAL/THICKNESS.md)。

## 主板与生产文件

[下载首件交付包](FAB/Atelier65-first-article.zip)。包内有制板与贴装订单、上下壳加工图与 STEP、1u 和 3u 键帽样件 STEP、整机装配、固件、验收报告和待填写的首件工单。固件使用样机标识 `FEED:676D`。备料时先核对 3u 空格平衡器的滑块、钢丝与键帽三座尺寸。[首件工单](FAB/first-article.md) · [键帽与平衡器](MECHANICAL/KEYCAPS.md)

四页原理图包含接口与供电、STM32 引脚和两组按键。KiCad 10.0.8 已逐一核对 263 个封装、663 个编号电气焊盘和 39 个明确的空脚，原理图 ERC、板图对应检查都通过。[KiCad 原理图](PCB/Atelier65-F446-1k.kicad_sch) · [四页 PDF](PCB/Atelier65-schematic.pdf) · [核对记录](PCB/schematic-check.json)

直焊版重新布了 17 路按键、两路背光支路和背光供电。相对上一版，同层同网的铜线去除重叠后缩短 79.80 mm，贯通过孔由 475 个减至 465 个。11 只背光限流电阻使用之前为避让铝壳调整的位置。加工包回读结果为 159 个具名网络全部导通、零短路，507 个钢网开口全部位于外露焊盘内。[逐网布线记录](progress/production-routing.json) · [生产包核对](FAB/release-check.json) · [主板正面](progress/board-top.png) · [主板背面](progress/board-bottom.png)

当前固件为 56,508 字节。已用生成的镜像重放 USB 挂起时序，确认首次休眠前会关断背光。首件需实测整板挂起电流、USB 插拔受力及 136 个直焊接点至铝底板的净距。[固件验证](FIRMWARE/verification.json) · [首件记录表](FAB/first-article.md)

## 整机侧剖

整机 STEP 沿 X=145.00 mm 剖开，切面穿过五排按键的轴心。银灰色为上下壳的加工截面，米白色为键帽，琥珀色为轴壳，青绿色为轴心，深绿色板面的黄褐色截面为主板基材。轴体、键帽和贴装器件采用标称装配几何。[整机 STEP](MECHANICAL/review/Atelier65-Assembly.step) · [本次装配文件](MECHANICAL/review/assembly-export.json)

![穿过五排按键轴心的整机 CAD 侧剖](MECHANICAL/review/Atelier65-side-cutaway.png)

## 从源文件重建

[共用尺寸与坐标](hardware_design.py)定义轴孔、卡扣、主控腔、USB 和平衡器接口。[轴位表](PCB/key-pin-map.csv)记录 68 键的位置、引脚与卡扣方向。[上壳](MECHANICAL/model/upper.py)和[底壳](MECHANICAL/model/base.py)从毛坯建模。整机从当前 PCB 读取钻孔、元件位置、旋转角和装配面。

从仓库根目录运行。机壳建模使用 Python 3 与 CadQuery 2.7。整机和生产包还需 KiCad 10 的 `pcbnew` 和 `kicad-cli`。键帽轮廓与装配复核使用 svgpathtools、NumPy 和 Shapely 2。加工图使用 Matplotlib 与中文字体，彩色侧剖渲染使用 Blender 4 和 Inkscape。

```sh
python3 -m MECHANICAL.build --output build/mechanical --drawings --section --inspect
python3 FAB/export.py --output build/fab
```

仅加工上下壳可用 `python3 -m MECHANICAL.build --housing-only`。整机 STEP、截面图和源文件摘要位于输出目录的 `review/`，机加工实体位于 `STP/`。主板和机壳检验工具及布线候选工具均可用 `--help` 查看输入参数。[主板检验](PCB/verify_board.py) · [机壳检验](MECHANICAL/verify_case.py) · [布线工具](PCB/optimize_routing.py)
