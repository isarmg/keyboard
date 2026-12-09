# Atelier65 USB13 · 13 键左侧 3U 打样版

保留 5＋5＋3 共 13 个直焊键、左侧 55 mm 空格和 38.10 mm 卫星轴跨距。0.80 mm 四层 PCB、YWF PTCFW-H22A-132 接口、7.30 mm 铝壳；静置帽顶 15.60 mm。底板无 PCB 支承圆台，四处合壳螺钉孔保留，由外圈止口闭合。39 个轴柱／焊点槽均为 0.50 mm 平底直边。

[下载完整打样 ZIP](Atelier65-USB13-Prototype.zip) · [首件工单](FAB/YWF-first-article.md) · [嘉立创打样核对](FAB/JLCPCB.md)

| 从左到右 | 5 个键距 |
| --- | --- |
| 后排 | Tab · Win · Shift · Fn · Caps |
| 中排 | V · Esc · Enter · 1 · C |
| 前排 | 左卫星轴 · Space · 右卫星轴 · Del · Backspace |

| 用途 | 文件 |
| --- | --- |
| 原理图与板图 | [KiCad 项目](PCB/Atelier65-USB13.kicad_pro) · [原理图](PCB/Atelier65-USB13.kicad_sch) · [板图](PCB/Atelier65-USB13.kicad_pcb) · [GPIO 表](PCB/key-pin-map.csv) |
| 生产 | [制板](FAB/Atelier65-USB13-Fabrication.zip) · [贴装](FAB/Atelier65-USB13-Assembly.zip) · [制造核对](FAB/verification.json) |
| CNC | [上壳](MECHANICAL/Atelier65-USB13-Upper.stp) · [底壳](MECHANICAL/Atelier65-USB13-Base.stp) · [尺寸与装配](MECHANICAL/CNC.md) |
| 整机 | [带装配树的 STEP](MECHANICAL/Atelier65-USB13-Assembly.stp) · [扁平多实体 STEP](MECHANICAL/Atelier65-USB13-Assembly-flat.stp) · [显示与装配核对](MECHANICAL/revision-check.json) |
| 键帽 | [1U](MECHANICAL/Atelier65-USB13-1U-Keycap.stp) · [3U 空格](MECHANICAL/Atelier65-USB13-3U-Spacebar.stp) |
| 烧录与改键 | [原型专用 BIN](FIRMWARE/Atelier65-USB13.bin) · [固件与烧录](FIRMWARE/README.md) · [Windows 改键工具](Windows/README.md) |

Fn＋V 开关白色背光，独立灯指示 Caps Lock。两只卫星轴只支撑空格，不计为电气键。绝缘膜由使用方自行制作，不包含在几何、间隙检查或生产包内。

## 重建

从 Git 仓库运行机械与制造工具；它们复用主版模型和 CAM 校验。最终在打样目录运行 `python3 package_prototype.py --ywf`，对照同版 PCB、整机和固件的哈希重建 ZIP。[全包校验](SHA256SUMS.txt)

这是数字验证的打样版本。实物先检验 J1 夹持与正反插、PCB 在按键及插拔受力下的变形、3U 两端按压回弹，以及真实 Windows 枚举和功耗。旧 HK 版留在 Git 历史和原型分支 `4ad99c7`，其壳、板和生产包不与本版混用。
