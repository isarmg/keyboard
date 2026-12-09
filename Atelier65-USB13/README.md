# Atelier65 USB13 三排打样版

[下载本版完整打样包](Atelier65-USB13-Prototype.zip)。本版从 USB13 分支 `4ad99c7` 导入，对照主版 `84ef4d7` 更新。整机 STEP 使用显式装配结构；如软件导入装配树受限，可打开[扁平多实体 STEP](MECHANICAL/Atelier65-USB13-Assembly-flat.stp)。

基于 GitHub 源码 `39f71fa3a74ecf572af6573d93b5a9e25d652100`。三排各有五个键距，前排的 3U 空格占左起三格。USB‑C 开口沿用源板的接口基准，位于外壳中心右侧 28.50 mm。[对应源码](https://github.com/isarmg/keyboard/tree/39f71fa3a74ecf572af6573d93b5a9e25d652100)

| 从左往右 | 第 1 格 | 第 2 格 | 第 3 格 | 第 4 格 | 第 5 格 |
| --- | --- | --- | --- | --- | --- |
| 后排 | Tab | Win | Shift | Fn | Caps |
| 中排 | V | Esc | Enter | 1 | C |
| 前排 | 3U 空格左侧卫星轴 | 空格主轴 | 3U 空格右侧卫星轴 | Del | Backspace |

每颗开关 GPIO 直连，各有一颗白光 LED。**Fn + V** 开关 13 颗背光。Del 删除光标后面的内容，Backspace 为退格。空格用一个主轴，左右两个卫星轴提供被动支撑，中心距 38.10 mm。[键位图](LAYOUT/Atelier65-USB13-Key-Layout.svg)

| 用途 | 文件 |
| --- | --- |
| PCB 工程 | [KiCad 项目](PCB/Atelier65-USB13.kicad_pro) · [四层主板](PCB/Atelier65-USB13.kicad_pcb) · [GPIO 与轴向](PCB/key-pin-map.csv) · [板、布局与固件核对脚本](PCB/verify_variant.py) |
| 给板厂 | [嘉立创打样核对](FAB/JLCPCB.md) · [首件工单](FAB/First-article.md) · [制板包](FAB/Atelier65-USB13-Fabrication.zip)，含 Gerber X2、PTH、NPTH、两组盲孔、填孔坐标和 IPC-D-356 |
| 给贴装厂 | [贴装包](FAB/Atelier65-USB13-Assembly.zip)，含 BOM、正面坐标、锡膏层、夹焊说明和固件 |
| 给 CNC 厂 | [上壳 STP](MECHANICAL/Atelier65-USB13-Upper.stp) · [底壳 STP](MECHANICAL/Atelier65-USB13-Base.stp) · [加工装配说明](MECHANICAL/CNC.md) |
| 看整机 | [整机直开 STP](MECHANICAL/Atelier65-USB13-Assembly.stp) · [贴装板 STP](MECHANICAL/Atelier65-USB13-PCBA.stp) · [裸板 STP](MECHANICAL/Atelier65-USB13-Bare-PCB.stp) |
| 键帽和卫星轴 | [1U 键帽](MECHANICAL/Atelier65-USB13-1U-Keycap.stp) · [55 mm 空格键帽](MECHANICAL/Atelier65-USB13-3U-Spacebar.stp) · [两座与钢丝的配合包络](MECHANICAL/Atelier65-USB13-Stabilizer-Fit-Reference.stp) |
| 贴装图 | [正面](VIEWS/PCBA-top.png) · [背面](VIEWS/PCBA-bottom.png) |
| 烧录 | [BIN](FIRMWARE/Atelier65-USB13.bin) · [调试 ELF](FIRMWARE/Atelier65-USB13.elf) · [QMK 源码](FIRMWARE/atelier65_usb13/) · [烧录说明](FIRMWARE/README.md) |
| 验证 | [DRC](PCB/drc.json) · [PCB 及孔距检查](PCB/verification.json) · [本版 STEP 核对](MECHANICAL/revision-check.json) · [导入前的合壳与行程记录](MECHANICAL/assembly-check.json) · [全包校验](SHA256SUMS.txt) |

主板板框 95.00 × 59.80 mm，成品厚 0.80 mm，四层。制板和贴装包沿用 `efd0c7b` 的电气源文件，已核对至 `39f71fa` 版本。上壳沿用主控腔、轴孔卡扣槽及 USB‑C 侧壁轮廓。C1、C102、C26 沿用源板坐标，C16、C19 接地及 U3 的 VBUS 支路采用源板走线。试板将 R108 放入主控腔并重接背光供电，以适应收窄的板框和右侧安装孔。两个卫星轴开槽四层退让 1.00 mm。[源版合入记录](PCB/upstream-release-delta.json)

1U 与 3U 键帽对齐主版的 3.40 mm 直壁高度。只增加冠顶 0.20 mm，保持原 G4 俯视轮廓、裙底、内腔和十字母座位置。整机静止名义总高为 15.10 mm。3U 键帽的两个外围母座中心距 38.10 mm。卫星轴 STEP 中的导向套、滑块和钢丝为装配尺寸包络。对应 T 形窗口的 3U 钢丝及滑块采购料号待首件选型确认。试装时检查两端全行程、按压回弹、USB‑C 正反插和焊耳承力。[源版采购接口](https://github.com/isarmg/keyboard/blob/39f71fa3a74ecf572af6573d93b5a9e25d652100/MECHANICAL/KEYCAPS.md)

## 与当前主版的边界

USB13 几何、四个安装点、左侧 38.10 mm 卫星轴、旧 PCB 和接口装配保持独立。主版的 YWF PTCFW-H22A-132、7.30 mm 低板位和双面绝缘膜需要配套重做 USB13 的 J1 焊盘、板边和壳口并重新验算；本包仍使用原 HK 夹焊接口和 7.70 mm 壳，不能混用两版生产文件。旧 PDF/JSON 的验证只对应所记录的源版本。

在本目录执行 `python3 package_prototype.py` 可重建外层 ZIP 和 SHA-256 清单；内部裸板和贴装包保留其原 PCB 版本。
