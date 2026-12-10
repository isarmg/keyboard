# Atelier65 首件生产文件

本版将 SW37.1 附近的 KEY_64 换层孔移远，焊孔到最近过孔净距从 2.320 增至 2.925 mm。阻焊、钢网与贴装资料不变。[布线比对](../progress/sw37-via-setback.json)

| 交付 | 内容 |
| --- | --- |
| [机壳尺寸复核](../MECHANICAL/review/BASELINE-REVIEW.md) | 完整机械首件暂停；旧整机首件 ZIP 撤回 |
| [制板包](Atelier65-PCB-fabrication.zip) | 四层 Gerber X2、板框、PTH/NPTH、两组激光盲孔、填孔坐标、IPC-D-356、原理图逐脚空接清单和板厂说明 |
| [贴装包](Atelier65-PCB-assembly.zip) | BOM、181 个正面回流坐标、正面钢网、J1 的 12 盘编号针序图、单排回流及四只屏蔽脚焊接工艺、70 个插件轴位及固件 |
| [上壳和底壳](../MECHANICAL/CASE.md) | 70 个 R1.00 轴位、九组螺钉座、后侧壁 USB 轮廓通孔及加工检验图 |
| [版本校验](verification.json) | 主板、固件、制板包及贴装包 SHA-256 |

PCB 为 **260.60 × 89.20 mm、0.80 mm 四层 FR-4、ENIG**。按制板包坐标选择性填孔盖铜。宇文发 PTCFW-H22A-132 使用 12 个正面电气铜盘、四个壳脚镀槽及两个电气未分配的镀圆孔。按成孔图和工单检查完整铜环、铣边、定位脚及实料配合。首件使用实际母座确认针序及回流后的姿态。[制板工艺](sources/Fabrication-notes.txt) · [接口和针序](../MECHANICAL/USB/README.md)

底排原空格键位置装三枚 1u，按 PCB 的 X 从小到大为 SW69（Space）、SW61（PgUp）、SW70（PgDn）。SW69 和 SW70 各配一只新白色背光灯及 2.7 kΩ 电阻，位号为 LED169/R169 和 LED170/R170。背光使能下拉 R10 为 2.2 kΩ。[逐键引脚表](../PCB/key-pin-map.csv) · [采购料表](sources/purchasing.csv)

C1、C102、C26 均在正面。KiCad 主板坐标分别为 C1 (120.80, 27.60) mm、90°，C102 (113.40, 28.50) mm、−90°，C26 (132.70, 34.00) mm、−90°。C1 的布线新增两颗普通通孔过孔。Caps Lock 限流电阻 R9 位于 Q 键轴座下的原有空间，主板坐标 (26.50, 37.25) mm、180°。背光供电线最宽 0.70 mm，底层模拟 3.3 V 供电线最宽 0.35 mm。本版从实际 ZIP 回读 Gerber、全部钻孔及镀长槽、IPC-D-356、钢网、BOM 和坐标，并与 KiCad 原板核对。251 个装配位号均有厂家和订货料号。[本版制板清单](verification.json) · [交付文件验货报告](release-check.json) · [本版 DRC](../PCB/drc.json)

SW3、SW7 直接从轴脚镀通孔引出信号，省去两处 Ø0.20 mm 普通换层孔。现有 **477 个布线贯通过孔、21 个激光盲孔**；文件中的镀孔总数还包含轴脚和 J1 等器件孔。两面阻焊和正面钢网的图形与上一版相同，BOM 与贴片坐标逐字节一致。[制板孔与焊接空间](../progress/SOLDER-MARGINS.md)

J1 为宇文发 PTCFW-H22A-132，立创 C55338454。两个用户提供的 12 盘参考图作为本次布板依据。裸座通过逐针独立夹具确认映射后，检查 16 尾/12 盘的润湿和四个镀槽的焊料填充，实测六个固定与定位位置的背面限高 0.20 mm。70 个凯华轴后续插件直焊。先修整背面金属与锡峰并复查开短路，以当地背面成品铜为基准逐点验收最大 0.50 mm。绝缘膜由装配方自制，不在制板或贴装包中。64,208 字节固件写入 0x08000000，样机 USB VID/PID 为 FEED:676D。[首件规程](first-article.md) · [固件](../FIRMWARE/README.md)

USB‑C 供电检测的 R5/R6 支路在背面汇合，再沿原路径送往 MCU。检测网由 13.93 mm 缩短至 9.04 mm，不移动器件，不改 USB 数据线及焊盘。详见[布线差异](../progress/vbus-sense-route.json)。

普通数字信号 KEY_41、KEY_46、SWDIO、BOOT0 的多余线段已合并，少 10 段；不加过孔，不改焊盘或 USB 差分线。[走线对照](../progress/ordinary-route-cleanup.json)

## 从源文件生成生产包

从仓库根目录执行以下命令。使用能导入 KiCad 10 `pcbnew` 的 Python 3，并将同版 `kicad-cli` 加入 PATH。正式包验货另需 Gerbonara 和 Shapely，以回读实际交付的 CAM。

```sh
python3 FAB/export.py --output build/fab
```

输出目录包含制板 ZIP、贴装 ZIP 和记录源板、固件及压缩包 SHA-256 的 `verification.json`。可用 `--kicad-cli` 指定同时支持 PCB 与原理图导出的 KiCad 命令行工具，`--board`、`--schematic`、`--pin-map`、`--sources` 与 `--firmware` 可分别指定本版主板、原理图、轴脚表、采购工艺和 BIN。也可用 `--usb-soldering`、`--usb-pinout` 分别指定焊接图与编号针序图 PDF。验货时须使用同一组输入。

从同一主板导出正反面俯视图时，使用 KiCad 10 命令行与 Inkscape。以下命令将底面镜像，按 1800 像素宽、白色背景写入 `progress/board-top.png` 和 `progress/board-bottom.png`。

```sh
python3 progress/tools/board_views.py
```

制板导出读取实际铜层、钻孔、IPC 网表和过孔工艺属性。J1 四只屏蔽脚的制板数据按刀径、走刀轮廓、镀层标记和贯穿层数复核。贴装导出从主板生成正面钢网和贴装坐标，按板上位号、封装、料值和 DNP 状态生成订购清单。更换料号或封装时，同步维护采购表中的规格。工艺标注和采购数据均以明文保存。[采购规格](sources/purchasing.csv) · [制板工艺](sources/Fabrication-notes.txt) · [贴装工艺](sources/Assembly-notes.txt) · [导出脚本](export.py)

## 首件交付复核

当前可从仓库直接生成 **数字审阅包**，其中包含同版裸板、整机和贴装模型，不是下单批准。
不带 `--review-only` 的首件入口仍会拒绝出包，直到实物 M2、USB 插拔和装配验收记录齐全且与当前文件绑定。

使用可导入 KiCad 10 `pcbnew`、Gerbonara 1.5 和 Shapely 2 的 Python。验货脚本逐层重绘四层铜、双面阻焊与丝印、板框和正面钢网。随后直接从 ZIP 的铜图形重建导电区域，扣除实际钻孔，只在指定层间的镀孔孔壁接通，还原 IPC-D-356 表中的长网名，再逐脚核对原理图逐脚定义的空接焊盘、功能网络和两面焊点的阻焊开口。轴号、信号脚和地脚以当前按键引脚表为准。数字验货在独立的实际铜图像中定位两个空脚号的镀圆孔，并分别检查它们对功能网络和彼此的隔离。负例覆盖走线断开、无网名铜桥、定位孔碰地及漏开阻焊窗。[CAM 电气提取](cam_connectivity.py) · [电气负例](test_cam_connectivity.py)

贴装验货逐个核对回流铜盘与钢网开口。工单指定 0.100 ±0.005 mm 钢网，按最厚箔核算面积比，并与正面实际裸铜和阻焊开窗叠合。钢网开口总数、最大箔厚时的最低面积比、最窄钢桥及其位置见实测报告。九孔夹持区还逐层测四层铜及两面开窗、裸铜、丝印，按上环最大 Ø3.63 和下环最大 Ø3.73 记录各孔径向余量。加工和注册偏差由工厂纳入首件数据。[完整 CAM 测量记录](release-check.json)

```sh
python3 FAB/check_release.py
python3 FAB/test_cam_connectivity.py
python3 FAB/test_pcba_process.py
python3 FAB/first_article.py --review-only --output build/Atelier65-digital-review.zip
```

本版按参数选型的电阻和电容已选定 YAGEO RC 与村田 GRM 的具体料号。180 个常规贴装器件在采购表列出对应料号、厂家规格书和本体最大尺寸。第 181 个位置 J1 另按采购实料图、原件 STEP 和成品量规核验。装配模型在最大体高之外计入 0.05 mm 焊接高度。更换供应料时应重核机械净距。制板包的受控叠层采用 0.10 / 0.48 / 0.10 mm 名义介质厚度，USB 成品铜宽 0.15 mm。此版 USB 为全速 12 Mb/s，首件分别记录两种插入方向的实测结果。[带原厂规格书的采购表](sources/purchasing.csv) · [实物首件工单](first-article.md)
