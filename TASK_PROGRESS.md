# Atelier65 设计与首件进度

## 原理图与减薄评估

直焊版已交付可编辑的四页 KiCad 原理图。263 个封装逐个绑定，159 个功能网络和 39 个孤立空脚与成品 PCB 对应。原生 ERC 与板图一致性检查通过。[电路图](PCB/Atelier65-schematic.pdf) · [逐脚核验](PCB/schematic-check.json)

现行外壳厚 7.70 mm。原 3u 空格结构评估了 7.50、7.30、6.90 和 6.70 mm 四种目标，记录了中心柱、焊脚、USB 壳、钢丝槽残壁和螺钉余量。[减薄评估](MECHANICAL/THICKNESS.md)

## 当前主板和机壳

上壳、底壳与主板共用轴位和安装基准。壳体源文件从毛坯、口袋、导向面和紧固件孔生成两个独立可加工实体，整机以当前 KiCad 主板确定封装、摆位、钻孔和铜层厚度。PCB 正面与机壳的坐标换算为 X 不变、Y = 100 − Ypcb。[共用参数](hardware_design.py) · [建模入口](MECHANICAL/build.py) · [整机模型](MECHANICAL/review/Atelier65-Assembly.step)

- SW7、SW8、SW21、SW22 之间的主控腔采用 33.20 × 33.20、R5.00 的圆角方形。从 Z=4.20 加工至 6.00，四边对齐四个轴孔的外边，后边接至 USB 内壁 Y=95.10。[主控腔与 PCB 叠图](MECHANICAL/review/Atelier65-controller-pocket.png)
- 两个空格键平衡器的导向孔使用 6.00 × 12.50 的主体和一个 1.70 × 1.10 的短端键口，八个转角各一段 R0.20。导向厚度 1.20，下入口四角 R0.50，上插入口四角 R0.40。[两处短端的实体截面](MECHANICAL/review/Atelier65-stabilizer-slots.png)
- 68 个轴孔均为 14.20 × 14.20、四角 R1.00。卡扣每侧退让 0.50，中间直段长 7.50，比原设计缩短 2.08。凯华板扣外跨 6.50，名义每端留 0.50。计入两端 R0.50 过渡后，槽总长约 9.23。[卡扣加工详图](MECHANICAL/review/Atelier65-usb-and-clip-detail.png) · [标称尺寸](MECHANICAL/review/housing-machining.json)
- HK-TYCF-J7C-0165B 直接夹焊在主板上，机壳按金属口轮廓开孔。USB 口面与后壁齐平，主板槽两侧各留 0.50，根部留 0.30。后侧壁通孔四角为 R1.52，底板后缘为连续直边。Caps Lock 出光孔 Ø2.00、内沉孔 Ø2.60，限流电阻 R9 位于 SW16 现有装配空间内。[机壳说明](MECHANICAL/CASE.md) · [USB 规格与装配工序](MECHANICAL/USB/README.md)

## 主控区元件布局

三只电容沿用原封装，均在主板正面。坐标为 KiCad 板坐标，单位 mm。

| 位号 | 原中心 X / Y | 本版中心 X / Y | 旋转 | 对应结构与走线 |
| --- | --- | --- | --- | --- |
| C1 | 117.45 / 20.75 | 120.80 / 27.60 | 90° | U3 输入电容移入规则主控腔。VBUS 从正面经两颗普通通孔接回内层供电。 |
| C102 | 117.20 / 27.60 | 113.40 / 28.50 | −90° | 移入 SW20 已有轴孔，与背光电源开关 U5 的中心距从 5.20 降至 3.07。 |
| C26 | 132.85 / 35.22 | 132.70 / 34.00 | −90° | 重新连接复位支路，主控侧 NRST 走线由 2.20 缩短为 0.63。 |

C1 为配合壳体边界，与 U3 的中心距由 3.75 增至 6.26。电容焊盘至本地 VBUS 过孔的正面走线长 1.68，地端正面走线长 1.26。[局部布局与布线记录](progress/controller-layout.json) · [主板工程](PCB/Atelier65-F446-1k.kicad_pro)

## 首件交付与验证状态

制板包和贴装包从发行的 PCB 导出，机加工包和整机图从参数化模型导出。源文件与交付物的 SHA-256 见对应清单。[制板与贴装包](FAB/README.md) · [主板文件摘要](FAB/verification.json) · [机械文件摘要](MECHANICAL/review/assembly-export.json)

相对提交 `318c363`，17 路按键信号、两路电阻至 LED 支路和背光供电重新布线，清除了背光供电网上四段未接通的线尾。四层走线中心线总长从 9,018.68 降至 8,929.04 mm。按同层、同网去除重叠长度后净减 79.80 mm。普通过孔 475 → 465，激光微孔仍为 21 个。USB 四条数据网与两条晶振网沿用已核实的线路。KiCad 10.0.8 报告 0 错误、0 未连接。188 条庭院投影重叠警告另以装配实体测距核对。[逐网布线记录](progress/production-routing.json) · [原生 DRC](PCB/drc.json) · [USB 相邻层回流](progress/current-usb-reference.json)

11 只背光限流电阻沿用上一版调整后的位置，主控、电源和 USB 保护器件按采购料号的最大外形核算。176 个正面贴装件到上壳的最小名义距离为 0.306 mm，到开关的最小名义距离为 0.250 mm。首件另按装配扭矩记录板弯及实际间隙。[采购规格与原厂图纸](FAB/sources/purchasing.csv) · [逐件装配净距](MECHANICAL/review/assembly-check.json)

68 路按键从 QMK 行列定义经实际 GPIO、UFBGA 球位一直核到轴脚。原生板检查同时覆盖 U1 的全部 144 个球位，以及稳压、去耦、复位、启动和晶振等 30 个器件。[主板检验](PCB/verification.json) · [ST 球位数据](https://github.com/STMicroelectronics/STM32_open_pin_data/blob/45c04599e2e0a788c5ed9b6218dc5a28a36041f7/mcu/STM32F446Z%28C-E%29Jx.xml)

USB 口四角从 R1.61 改为 R1.52 mm，开口宽高为 9.26 × 3.46 mm，母座沿三轴治具轨迹推进、放平。按最大母座、最小成品孔计算，母座居中时全程净距下界为 0.0774 mm。横向和高度的总定位误差放宽至各 ±0.040 mm，计入轴向和俯仰误差后下界为 0.0236 mm。孔口、批次裸座外形和轴向插拔受力仍需实测。[装板轨迹与工装尺寸](MECHANICAL/USB/README.md) · [装入测量](MECHANICAL/review/USB-port-check.json)

两份生产 ZIP 已按最终板回读。706 个钻孔和 31 处选填孔已逐个核对，实铜与镀孔重建的 159 个具名网络与 IPC-D-356 一致。176 个正面回流器件共 507 个钢网开口，最窄钢桥为 U4 的 0.220 mm。工单指定 0.100 ±0.005 mm 钢网，并要求首件记录薄板支撑、锡膏检测、U1 的 X 光结果，以及 136 个轴脚直焊点的最大锡峰和合壳后最小间隙。[生产核对](FAB/release-check.json) · [加工和贴装工艺](FAB/README.md) · [实物工单](FAB/first-article.md)

固件按锁定的 QMK 提交和工具链重编，56,508 字节与交付 BIN 逐字节一致。在发行镜像的 ARM 指令回放中，USB 刚挂起时，背光开关 PC10 在首次休眠前已拉低，恢复配置后可回到原设置。样机使用 `FEED:676D`。两种插入方向的 USB 枚举、整板电流、逐键输入和 3u 平衡器配合仍待首件实测。[首件包](FAB/Atelier65-first-article.zip) · [固件核验](FIRMWARE/verification.json) · [烧录与实测指标](FIRMWARE/README.md)

整机 67 枚 1u 和一枚 3u 的 XY 外缘按原始 SVG 中各自的闭合轮廓建立。1u 帽俯视外跨为 17 × 17 mm，SW61 空格帽为 55 × 17 mm。相邻直边的标称间隙为 2.00 mm。上、下沿使用同一 iOS G4 轮廓，一体 POM-C 帽的外壁与顶面垂直。可见裙边加长，冠顶和内腔上段加厚，内腔下口逐渐扩开，为固定轴壳留出按压空间。空格帽中心至两个平衡器支点各 19.05 mm。实际卡合力、注塑收缩和钢丝、滑块配合待实物首件验证。[原始 68 键轮廓](LAYOUT/Atelier65-Grid190-68-Front.svg) · [键帽配合与行程检查](MECHANICAL/KEYCAPS.md) · [本版机壳尺寸测量](MECHANICAL/review/housing-inspection.json)


## 按键和背光布线（提交 `f4692ae`）

相对 `de18698`，38 路按键信号的走线合计缩短 9.26 mm，43 路电阻至 LED 的支路合计缩短 26.10 mm。四层走线由 9,141.81 mm 减到 9,113.44 mm。R9 从主板坐标 (24.80, 40.50) 移至 (26.50, 37.25)，重新连接指示灯和主控的两端走线增加 6.99 mm。布线过孔共 507 个。[逐网络修改量](progress/routing-refinement.json)

背光电源网上有 219.67 mm 走线加宽，最宽 0.70 mm。按每路背光 1 mA、20 °C 铜阻及理想过孔和焊盘连接估算，最大供电铜箔压降由 17.93 mV 降至 16.90 mV。底层模拟 3.3 V 供电有 32.04 mm 加宽，最宽 0.35 mm。[供电线宽与压降模型](progress/routing-refinement.json)

## 布局和布线（提交 `e5adb4b`）

相对提交 `2c09360`，23 个背光限流电阻向各自 LED 和本地供电支路重新摆放，C6、C11、C12 和背光开关输入电容 C101 的连接也已调整。68 组 LED 与各自电阻的最小实体或焊盘净距为 5.17 mm。器件及焊盘至轴脚焊环至少留 2.22 mm。[板图对照](progress/placement-comparison.png) · [摆位坐标和逐网络对比](progress/routing-optimization.json) · [装配及钻孔净距](https://github.com/isarmg/keyboard/blob/e5adb4b/progress/current-clearance.json)

| 几何测量 | `2c09360` | `e5adb4b` |
| --- | ---: | ---: |
| 四层走线总长 | 9,506.95 mm | 9,141.81 mm |
| 68 路按键信号总长 | 6,054.39 mm | 5,945.28 mm |
| 68 路电阻至 LED 走线总长 | 864.29 mm | 729.73 mm |
| 背光开关输出电源走线总长 | 1,512.35 mm | 1,424.90 mm |
| 布线过孔总数 | 512 | 507 |
| 底层按键信号中心线投影到相邻地铜的比例 | 0.14% | 52.44% |

背光电源线上共加宽 1,299.74 mm，最宽 0.45 mm。VBUS 和 3.3 V 外层供电走线分别加宽 18.76 mm 和 86.10 mm。按 20 °C 铜阻、每个背光支路恒流 1 mA、U5 两个输出脚等电位、焊盘和过孔理想连接计算，68 路中的最大供电铜箔压降从 26.16 mV 降为 17.93 mV。这个数值是供电铜箔的模型结果。[逐支路压降及模型条件](progress/routing-optimization.json)

第 3 层的实际接地覆铜从 15.13 mm² 扩展至 14,909.13 mm²。第 3 键的数据线从 158.85 mm、6 个过孔缩至 100.66 mm、4 个过孔。大写锁定指示线缩短 22.95 mm，增加两个换层过孔。USB 四条数据线和晶振两条走线已按段核对，固件 GPIO 映射和九个测试点坐标已复核。[USB 相邻层回流投影](https://github.com/isarmg/keyboard/blob/e5adb4b/progress/current-usb-reference.json) · [引脚与板框校验](https://github.com/isarmg/keyboard/blob/e5adb4b/PCB/verification.json)

## 更早的布局和布线

提交 `54277c7` 调整了 60 个背光限流电阻及主控附近的 8 个电容、1 个电阻。相对上一次制板提交，四层铜箔走线中心线总长由 9,914.02 mm 降至 9,502.27 mm，68 路背光电阻至 LED 的走线总长由 1,044.07 mm 降至 864.29 mm。原始对比和各器件的移动量保存在这次优化记录中。[当时的布局及布线测量](https://github.com/isarmg/keyboard/blob/54277c7a035daefdf9e7011b3c508101edadaede/progress/routing-optimization.json) · [历史进度](https://github.com/isarmg/keyboard/blob/54277c7a035daefdf9e7011b3c508101edadaede/TASK_PROGRESS.md)
