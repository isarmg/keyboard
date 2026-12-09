# Atelier65 设计与首件进度

## 当前主板和机壳

- J1 改用虹康 HK-TYCF-J7C-0165B 裸母座，直接夹焊在 0.80 mm 键盘主板边缘。14 个电气端子使用 9 个焊盘位置，另有两个位于引脚侧的后伸接地固定耳。机壳上下两半捕获固定套外肩，USB 金属口面与后壁的设计偏差为 0.00 mm，首件验收为 ±0.10 mm。[厂家尺寸、焊盘和装配工序](MECHANICAL/USB/README.md) · [接口 CAD 剖面及两个根部固定耳](MECHANICAL/review/Atelier65-USB-port-section.png)
- 使用 KiCad 10.0.8 和同版官方封装库检查四层主板，结果为 0 项错误、0 项未连接、0 项走线末端警告。仍有 185 项封装庭院投影警告。68 个按键、68 个独立背光、轴位和机壳固定孔已按基准核对。[KiCad DRC](PCB/drc.json) · [板级校验](PCB/verification.json) · [孔与布线净距](progress/current-clearance.json)
- USB D+ 和 D− 主线分别为 6.325 mm 和 6.178 mm，均全程位于相邻内层地铜上方。接口分支在换层和焊盘避空附近的投影缺口已按层列出。[USB 地参考测量](progress/current-usb-reference.json)
- 已导出机壳、固定套、裸板、贴装板和整机 STEP。按标称几何复核了主板从底面装入、底壳合拢、固定套挡肩定位，以及插头正反两个方向的壳体间隙。重新读入整机 STEP 后，固定套到最近轴体的标称间隙为 0.325 mm。[整机装配校验](MECHANICAL/review/assembly-check.json) · [接口校验](MECHANICAL/review/USB-port-check.json) · [整机 STEP](MECHANICAL/review/Atelier65-Assembly.step)

## 首件交付

制板包包含 491 个通孔过孔、11 个 L1–L2 盲孔和 10 个 L3–L4 盲孔。33 处需填孔盖铜，其中 7 处属于 J1 的双面焊盘。贴装包包含 176 个正面回流位置，J1 在回流后夹焊，轴体采用插件工序。[首件生产文件](FAB/README.md) · [文件校验](FAB/verification.json)

主板 SHA-256 为 `7775701b51c362e3ee616f2771dc8295a1cd45ae7b083c5daca5c2e0618994c8`。首件待测项目包括裸座 D+/D− 连续性、齐平度、机壳承受轴向推拉力、正反插枚举、固件烧录、按键、背光和电流。[首件实测要求](MECHANICAL/USB/README.md#首件放行)

## 上一版布局和布线

提交 `54277c7` 调整了 60 个背光限流电阻及主控附近的 8 个电容、1 个电阻。相对上一次制板提交，四层铜箔走线中心线总长由 9,914.02 mm 降至 9,502.27 mm，68 路背光电阻至 LED 的走线总长由 1,044.07 mm 降至 864.29 mm。原始对比和各器件的移动量保存在这次优化记录中。[布局及布线测量](progress/routing-optimization.json) · [历史进度](https://github.com/isarmg/keyboard/blob/54277c7a035daefdf9e7011b3c508101edadaede/TASK_PROGRESS.md)
