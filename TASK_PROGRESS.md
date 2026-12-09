# Atelier65 设计与首件进度

## 当前主板和机壳

- J1 改用虹康 HK-TYCF-J7C-0165B 裸母座，直接夹焊在 0.80 mm 键盘主板边缘。主板开槽宽 9.96 mm，左右各留 0.50 mm，根部留 0.30 mm。底板后缘与相邻板边齐直，距外侧口面 2.10 mm，母座金属壳与底板相距 0.62 mm。14 个电气端子使用 9 个焊盘位置，另有两个位于引脚侧的后伸接地固定耳。上壳后侧壁按裸座轮廓开 9.26 × 3.46 mm 通孔，插拔力由两个原装后耳承担，USB 金属口面与后壁的设计偏差为 0.00 mm，首件验收为 ±0.10 mm。[厂家尺寸、焊盘和装配工序](MECHANICAL/USB/README.md) · [侧壁通孔剖面及两个根部固定耳](MECHANICAL/review/Atelier65-USB-port-section.png)
- 本轮改动按键、背光和模拟供电走线。DRC、板级净距和参考层投影报告来自提交 `e5adb4b` 的主板，SHA-256 为 `78995993bce6be287e4474ac82ebb493f723d0f1992f1dcd9da2d72274f143b0`。该版为 0 个 DRC 错误、0 个未连接、185 个封装庭院投影警告。本轮未重跑这些检查。[上版 DRC](PCB/drc.json) · [上版板级校验](PCB/verification.json) · [上版孔与布线净距](progress/current-clearance.json) · [上版 USB 地参考](progress/current-usb-reference.json)
- 上壳 68 个轴孔均为 14.20 mm 方孔、四角 R1.00 mm。卡台厚度 1.20 mm，卡扣避让跟随各自轴向，272 组槽肩统一采用 R0.50 / R0.50 的相切反向圆弧。底壳增加九组与 PCB 同轴的沉头孔和支承台，上壳配 M1.6 × 0.35 盲螺纹。[加工检验图](MECHANICAL/review/Atelier65-case-machining.pdf) · [上版逐轴与螺钉测量](https://github.com/isarmg/keyboard/blob/de18698/MECHANICAL/review/housing-machining.json)
- 上壳四个外角的内壁从 Z=1.50 到 7.70 采用连续 R1。空格键两处平衡器导向壁填实，原下部 R0.90 和 R0.55 的转角改为 R0.50 或更小。LED1 的 Ø2.60 mm 内沉孔与 Ø2.00 mm 出光孔同心，R9 移入 SW16 下方现有空间。USB‑C 口上方的内壁修平至 Y=95.10。[四角实图](MECHANICAL/review/Atelier65-case-corners.png) · [侧壁与灯孔实图](MECHANICAL/review/Atelier65-machining-details.png) · [平衡器窗口](MECHANICAL/review/Atelier65-stabilizer-window.png) · [两侧长缝截面](MECHANICAL/review/Atelier65-stabilizer-slots.png) · [机壳尺寸](MECHANICAL/CASE.md)
- 底板按相邻平板轮廓加工。C2 采用 0603 的 4.7 µF X7R，上一版整机 STEP 测得 C2 到 SW21 轴底的间隙为 0.40 mm。[整机装配校验](MECHANICAL/review/assembly-check.json) · [接口检验](MECHANICAL/review/USB-port-check.json)

## 本轮布线

相对 `de18698`，38 路按键信号的走线合计缩短 9.26 mm，43 路电阻至 LED 的支路合计缩短 26.10 mm。四层走线由 9,141.81 mm 减到 9,113.44 mm。R9 从主板坐标 (24.80, 40.50) 移至 (26.50, 37.25)，重新连接指示灯和主控的两端走线增加 6.99 mm。布线过孔共 507 个。[逐网络修改量](progress/routing-refinement.json)

背光电源网上有 219.67 mm 走线加宽，最宽 0.70 mm。按每路背光 1 mA、20 °C 铜阻及理想过孔和焊盘连接估算，最大供电铜箔压降由 17.93 mV 降至 16.90 mV。底层模拟 3.3 V 供电有 32.04 mm 加宽，最宽 0.35 mm。[供电线宽与压降模型](progress/routing-refinement.json)

## 上一轮布局和布线（提交 `e5adb4b`）

相对提交 `2c09360`，23 个背光限流电阻向各自 LED 和本地供电支路重新摆放，C6、C11、C12 和背光开关输入电容 C101 的连接也已调整。68 组 LED 与各自电阻的最小实体或焊盘净距为 5.17 mm。器件及焊盘至轴脚焊环至少留 2.22 mm。[板图对照](progress/placement-comparison.png) · [摆位坐标和逐网络对比](progress/routing-optimization.json) · [装配及钻孔净距](progress/current-clearance.json)

| 几何测量 | `2c09360` | `e5adb4b` |
| --- | ---: | ---: |
| 四层走线总长 | 9,506.95 mm | 9,141.81 mm |
| 68 路按键信号总长 | 6,054.39 mm | 5,945.28 mm |
| 68 路电阻至 LED 走线总长 | 864.29 mm | 729.73 mm |
| 背光开关输出电源走线总长 | 1,512.35 mm | 1,424.90 mm |
| 布线过孔总数 | 512 | 507 |
| 底层按键信号中心线投影到相邻地铜的比例 | 0.14% | 52.44% |

背光电源线上共加宽 1,299.74 mm，最宽 0.45 mm。VBUS 和 3.3 V 外层供电走线分别加宽 18.76 mm 和 86.10 mm。按 20 °C 铜阻、每个背光支路恒流 1 mA、U5 两个输出脚等电位、焊盘和过孔理想连接计算，68 路中的最大供电铜箔压降从 26.16 mV 降为 17.93 mV。这个数值是供电铜箔的模型结果。[逐支路压降及模型条件](progress/routing-optimization.json)

第 3 层的实际接地覆铜从 15.13 mm² 扩展至 14,909.13 mm²。第 3 键的数据线从 158.85 mm、6 个过孔缩至 100.66 mm、4 个过孔。大写锁定指示线缩短 22.95 mm，增加两个换层过孔。USB 四条数据线和晶振两条走线已按段核对，固件 GPIO 映射和九个测试点坐标已复核。[USB 相邻层回流投影](progress/current-usb-reference.json) · [引脚与板框校验](PCB/verification.json)

## 首件交付

制板包包含 486 个通孔过孔、11 个 L1–L2 盲孔和 10 个 L3–L4 盲孔。31 处需填孔盖铜，其中 24 处为布线过孔，另 7 处属于 J1 的双面焊盘。贴装包包含 176 个正面回流位置，J1 在回流后夹焊，轴体采用插件工序。[首件生产文件](FAB/README.md) · [文件校验](FAB/verification.json)

本轮主板 SHA-256 为 `1dc0f79ac0ed6c4ed826c9bb25d60f67a21df6ca94981617c71d9dd765548866`。首件待测项目包括裸座 D+/D− 连续性、齐平度、接口焊耳承受轴向推拉力、正反插枚举、固件烧录、按键、背光和电流。[首件实测要求](MECHANICAL/USB/README.md#装配与首件放行)

## 更早的布局和布线

提交 `54277c7` 调整了 60 个背光限流电阻及主控附近的 8 个电容、1 个电阻。相对上一次制板提交，四层铜箔走线中心线总长由 9,914.02 mm 降至 9,502.27 mm，68 路背光电阻至 LED 的走线总长由 1,044.07 mm 降至 864.29 mm。原始对比和各器件的移动量保存在这次优化记录中。[当时的布局及布线测量](https://github.com/isarmg/keyboard/blob/54277c7a035daefdf9e7011b3c508101edadaede/progress/routing-optimization.json) · [历史进度](https://github.com/isarmg/keyboard/blob/54277c7a035daefdf9e7011b3c508101edadaede/TASK_PROGRESS.md)
