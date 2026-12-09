# Atelier65 布线与布局优化

本版以制板提交 `1123276` 为基准，调整了 60 个背光限流电阻和主控附近的 8 个电容、1 个电阻。KiCad 10.0.8 对重新铺铜的主板报告 **0 项错误、0 项未连接、0 项走线末端警告**。[布线和坐标对比](progress/routing-optimization.json) · [全板 DRC](PCB/drc.json)

| 项目 | 上一版 | 本版 |
| --- | ---: | ---: |
| 四层走线中心线总长 | 9,914.02 mm | 9,502.27 mm |
| 68 路按键信号线总长 | 6,205.31 mm | 6,054.39 mm |
| 68 路背光电阻至 LED 的走线总长 | 1,044.07 mm | 864.29 mm |
| SWDIO 调试数据线 | 149.70 mm | 104.34 mm |
| 过孔总数 | 529 | 517 |
| 走线末端警告 | 18 | 0 |

线长按四层铜箔上的走线对象中心线累加，过孔只数孔数。清理的对象包括支线、重复线段和绕行。背光发光位置、按键 GPIO 分配以及 USB 差分对几何均已逐项核对。USB_DP 和 USB_DN 主线中心线全程投影在 In1.Cu 地铜上。连接器端换层的局部避空另见报告。[板级检查](PCB/verification.json) · [USB 地参考](progress/current-usb-reference.json)

## 贴装与装壳

- C17 与主控 U1 的最小平面间距从 0.52 mm 增至 1.52 mm。C18 与 C4 从 0.413 mm 增至 0.537 mm，C5 与 C15 从 0.315 mm 增至 0.435 mm。间距按封装包络、焊盘和阻焊开窗的并集计算。[逐项测量](progress/routing-optimization.json)
- 仍有 185 项庭院投影警告。174 项涉及抬高的轴体与正面器件，另 11 项涉及同一面相邻封装。整机按标称模型复核，PCB 装入、沿导向平移、就位及底壳闭合均无体积干涉。[装配检查](MECHANICAL/review/assembly-check.json)
- 异网走线或过孔到轴脚焊环、轴定位孔壁、安装孔壁的最小净距分别为 1.814、1.780、2.534 mm。[全板孔距检查](progress/current-clearance.json)
- 整机侧剖沿装配坐标 X = 145.00 mm，穿过 SW8、SW22、SW36、SW50、SW67 五颗轴的中心。外壳和 PCB 取自本版 CAD，键帽、轴体及贴装器件按标称模型显示。[彩色侧剖图](MECHANICAL/review/Atelier65-side-cutaway.png) · [整机 STEP](MECHANICAL/review/Atelier65-Assembly.step)

## 制造交接

本版有 496 个通孔过孔、11 个 L1–L2 盲孔、10 个 L3–L4 盲孔。制板包列出了全部 31 个进入正面贴装焊盘阻焊开窗、需要填孔和平坦化的过孔。逐个复核了 177 个正面贴装坐标、旋转角以及固件镜像。[下单文件](FAB/README.md) · [校验清单](FAB/verification.json)

主板 SHA-256 为 `390a5603513aca70e973c9f57d6e08711a58ce46c7bfdf290b65fd96a020c2cc`。首件实物的烧录、USB 正反插、68 键、背光、电流与装壳测试待完成。
