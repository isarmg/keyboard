# Atelier65 首件生产文件

| 交付 | 内容 |
| --- | --- |
| [整套首件工单与交付包](Atelier65-first-article.zip) | 制板、贴装、CNC、装配 STEP、键帽样件、固件与本版云端验收记录。解压后从 START-HERE.txt 开始 |
| [制板包](Atelier65-PCB-fabrication.zip) | 四层 Gerber X2、板框、PTH/NPTH、两组激光盲孔、填孔坐标、IPC-D-356、原理图逐脚空接清单和板厂说明 |
| [贴装包](Atelier65-PCB-assembly.zip) | BOM、180 个正面回流坐标、正面钢网、J1 夹板焊接说明、70 个插件轴位及固件 |
| [上壳和底壳](../MECHANICAL/CASE.md) | 70 个 R1.00 轴位、九组螺钉座、后侧壁 USB 轮廓通孔及加工检验图 |
| [版本校验](verification.json) | 主板、固件、制板包及贴装包 SHA-256 |

PCB 为 **260.60 × 89.20 mm、0.80 mm 四层 FR-4、ENIG**。477 个通孔过孔、11 个 L1–L2 及 10 个 L3–L4 激光盲孔。填孔表共 31 处，包括 24 个布线过孔和 J1 的 7 个双面焊盘层间孔。J1 的两个后伸鱼叉耳夹焊在板边，板边到 J1 焊盘铜箔的标称退让为 0.20 mm。USB 开槽以 X=135.50 mm 对称，槽宽 9.96 ±0.05 mm，两内角 R0.50 mm。主板与金属壳左右各留 0.50 mm，距母座根部 0.30 mm。[开槽装配横剖，第 2 页](../MECHANICAL/review/Atelier65-case-machining.pdf)

底排原空格键位置装三枚 1u，按 PCB 的 X 从小到大为 SW69（Space）、SW61（PgUp）、SW70（PgDn）。SW69 和 SW70 各配一只新白色背光灯及 2.7 kΩ 电阻，位号为 LED169/R169 和 LED170/R170。背光使能下拉 R10 为 2.2 kΩ。[逐键引脚表](../PCB/key-pin-map.csv) · [采购料表](sources/purchasing.csv)

C1、C102、C26 均在正面。KiCad 主板坐标分别为 C1 (120.80, 27.60) mm、90°，C102 (113.40, 28.50) mm、−90°，C26 (132.70, 34.00) mm、−90°。C1 的布线新增两颗普通通孔过孔。Caps Lock 限流电阻 R9 位于 Q 键轴座下的原有空间，主板坐标 (26.50, 37.25) mm、180°。背光供电线最宽 0.70 mm，底层模拟 3.3 V 供电线最宽 0.35 mm。本版从实际 ZIP 回读 Gerber、724 个钻孔、IPC-D-356、钢网、BOM 和坐标，并与 KiCad 原板核对。251 个装配位号均有厂家和订货料号。[本版制板清单](verification.json) · [交付文件验货报告](release-check.json) · [本版 DRC](../PCB/drc.json)

裸座型号为 HK-TYCF-J7C-0165B。C2 使用 Murata GRM188Z71A475KE15D，0603，最高 0.95 mm。正面回流后将裸座夹焊到主板。接口端倾斜送入上壳后侧壁的通孔，再抬平主板、装轴、焊接、合上平底板。本版 64,208 字节固件写入 0x08000000，样机 USB VID/PID 为 FEED:676D。配套 Windows 工具可读写四个键层。首件验证长按 Fn 时顶排输出 F1–F12、自定义前缀写入和断电保持。首件记录须覆盖正反插枚举、70 键、背光、挂起恢复、电流、齐平度和接口焊耳的轴向承载力。[接口装配及实测项目](../MECHANICAL/USB/README.md) · [固件](../FIRMWARE/README.md)

## 从源文件生成生产包

从仓库根目录执行以下命令。使用能导入 KiCad 10 `pcbnew` 的 Python 3，并将同版 `kicad-cli` 加入 PATH。

```sh
python3 FAB/export.py --output build/fab
```

输出目录包含制板 ZIP、贴装 ZIP 和记录源板、固件及压缩包 SHA-256 的 `verification.json`。可用 `--kicad-cli` 指定同时支持 PCB 与原理图导出的 KiCad 命令行工具，`--board`、`--schematic`、`--pin-map`、`--sources` 与 `--firmware` 可分别指定本版主板、原理图、轴脚表、采购工艺和 BIN。验货时须使用同一组输入。

从同一主板导出正反面俯视图时，使用 KiCad 10 命令行与 Inkscape。以下命令将底面镜像，按 1800 像素宽、白色背景写入 `progress/board-top.png` 和 `progress/board-bottom.png`。

```sh
python3 progress/tools/board_views.py
```

制板导出读取实际铜层、钻孔、IPC 网表和过孔工艺属性。J1 的七个镀孔焊盘按裸座工艺单独写入填孔表。贴装导出从主板生成正面钢网和贴装坐标，按板上位号、封装、料值和 DNP 状态生成订购清单。更换料号或封装时，同步维护采购表中的规格。工艺标注和采购数据均以明文保存。[采购规格](sources/purchasing.csv) · [制板工艺](sources/Fabrication-notes.txt) · [贴装工艺](sources/Assembly-notes.txt) · [导出脚本](export.py)

## 首件交付复核

使用可导入 KiCad 10 `pcbnew`、Gerbonara 1.5 和 Shapely 2 的 Python。验货脚本逐层重绘四层铜、双面阻焊与丝印、板框和正面钢网。随后直接从 ZIP 的铜图形重建导电区域，扣除实际钻孔，只在指定层间的镀孔孔壁接通，还原 IPC-D-356 表中的长网名，再逐脚核对原理图明确标为空接的 37 个焊盘、163 个功能网络和两面焊点的阻焊开口。轴号、信号脚和地脚以当前按键引脚表为准。负例测试在内存中修改制板包，覆盖走线断开、无网络标注的铜桥及阻焊漏开窗。[CAM 电气提取](cam_connectivity.py) · [电气负例](test_cam_connectivity.py)

贴装复核按正面回流清单中的每个铜焊盘核对真实钢网开口。工单指定 0.100 ±0.005 mm 钢网，验货程序在最厚箔下核算开口面积与孔壁面积之比，检查最窄钢桥，并将印刷图形与裸铜、阻焊开窗叠合。本版 515 个开口均落在裸铜上，最大箔厚时的最低面积比为 0.950，最窄钢桥为 U4 第 1、2 脚间的 0.220 mm。九处 Ø4.00 mm 机械隔离区的边界到背面铜最少为 1.50 mm。首件记录薄板支撑后的锡膏检测与 U1 球栅 X 光结果，插件轴按凯华规格书第 4.1 节采用烙铁单点焊，最高 350 °C、每点最长 3 秒。[钢网检查](stencil.py) · [工艺负例](test_pcba_process.py) · [凯华规格书](https://p.globalsources.com/IMAGES/PDT/SPEC/713/K1220306713.pdf?ver=6093997872)

```sh
python3 FAB/check_release.py
python3 FAB/test_cam_connectivity.py
python3 FAB/test_pcba_process.py
python3 FAB/first_article.py --output build/Atelier65-first-article.zip
```

本版按参数选型的电阻和电容已选定 YAGEO RC 与村田 GRM 的具体料号。180 个正面回流器件均可在采购表中查到对应料号、厂家规格书及本体最大尺寸。装配模型在最大体高之外计入 0.05 mm 焊接高度。更换供应料时应重核机械净距。制板包的受控叠层采用 0.10 / 0.48 / 0.10 mm 名义介质厚度，USB 成品铜宽 0.15 mm。此版 USB 为全速 12 Mb/s，首件分别记录两种插入方向的实测结果。[带原厂规格书的采购表](sources/purchasing.csv) · [实物首件工单](first-article.md)
