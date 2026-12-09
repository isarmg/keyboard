# Atelier65 设计与首件进度

## 当前主板和机壳

- J1 改用虹康 HK-TYCF-J7C-0165B 裸母座，直接夹焊在 0.80 mm 键盘主板边缘。主板开槽宽 9.96 mm，左右各留 0.50 mm，根部留 0.30 mm。底板后缘与相邻板边齐直，距外侧口面 2.10 mm，母座金属壳与底板相距 0.62 mm。14 个电气端子使用 9 个焊盘位置，另有两个位于引脚侧的后伸接地固定耳。上壳后侧壁按裸座轮廓开 9.26 × 3.46 mm 通孔，插拔力由两个原装后耳承担，USB 金属口面与后壁的设计偏差为 0.00 mm，首件验收为 ±0.10 mm。[厂家尺寸、焊盘和装配工序](MECHANICAL/USB/README.md) · [侧壁通孔剖面及两个根部固定耳](MECHANICAL/review/Atelier65-USB-port-section.png)
- 使用 KiCad 10.0.8 和同版官方封装库检查四层主板，结果为 0 项错误、0 项未连接、0 项走线末端警告。仍有 185 项封装庭院投影警告。68 个按键、68 个独立背光、轴位和机壳固定孔已按基准核对。[KiCad DRC](PCB/drc.json) · [板级校验](PCB/verification.json) · [孔与布线净距](progress/current-clearance.json)
- USB D+ 和 D− 主线分别为 6.325 mm 和 6.178 mm，均全程位于相邻内层地铜上方。接口分支在换层和焊盘避空附近的投影缺口已按层列出。[USB 地参考测量](progress/current-usb-reference.json)
- 上壳 68 个轴孔均为 14.20 mm 方孔、四角 R1.00 mm。卡台厚度 1.20 mm，卡扣避让跟随各自轴向。底壳增加九组与 PCB 同轴的沉头孔和支承台，上壳配 M1.6 × 0.35 盲螺纹。[加工检验图](MECHANICAL/review/Atelier65-case-machining.pdf) · [逐轴与螺钉测量](MECHANICAL/review/housing-machining.json)
- 上壳已恢复旧器件避空处和后壁的材料，补铣 LED1 避让和后侧壁的裸座轮廓通孔。底板按相邻平板轮廓加工。C2 改为 0603 的 4.7 µF X7R，并沿 X 移动 0.18 mm，以避让 SW21 的轴底和相邻走线。整机 STEP 读回测得 C2 至轴底的间隙为 0.40 mm。主板的 4,436 个走线及过孔对象与上一版逐一核对，几何相同。主板、贴装、外壳、整机 STEP 及侧剖图均以本版几何为基准。[机壳修正](MECHANICAL/CASE.md) · [整机装配校验](MECHANICAL/review/assembly-check.json) · [接口检验](MECHANICAL/review/USB-port-check.json)

## 首件交付

制板包包含 491 个通孔过孔、11 个 L1–L2 盲孔和 10 个 L3–L4 盲孔。33 处需填孔盖铜，其中 7 处属于 J1 的双面焊盘。贴装包包含 176 个正面回流位置，J1 在回流后夹焊，轴体采用插件工序。[首件生产文件](FAB/README.md) · [文件校验](FAB/verification.json)

主板 SHA-256 为 `5b3b33be3a5fac5625732b16ea1612844ee8d3417c6193fb0ba579cb4c5e9710`。首件待测项目包括裸座 D+/D− 连续性、齐平度、接口焊耳承受轴向推拉力、正反插枚举、固件烧录、按键、背光和电流。[首件实测要求](MECHANICAL/USB/README.md#装配与首件放行)

## 上一版布局和布线

提交 `54277c7` 调整了 60 个背光限流电阻及主控附近的 8 个电容、1 个电阻。相对上一次制板提交，四层铜箔走线中心线总长由 9,914.02 mm 降至 9,502.27 mm，68 路背光电阻至 LED 的走线总长由 1,044.07 mm 降至 864.29 mm。原始对比和各器件的移动量保存在这次优化记录中。[布局及布线测量](progress/routing-optimization.json) · [历史进度](https://github.com/isarmg/keyboard/blob/54277c7a035daefdf9e7011b3c508101edadaede/TASK_PROGRESS.md)
