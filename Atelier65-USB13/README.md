# Atelier65 USB 样板 · 三行四列

以完整版的 19 mm 键距、边框和结构尺寸等尺寸截取 4×3 区域，不做几何缩放。外壳 **78 × 59 × 7 mm**，PCB **70.94 × 51.20 × 0.80 mm**；两颗旧前孔取消，另在键区内设两处新孔，后两孔保留。四个 PCB 固定孔为 Ø2.20 mm 非金属化通孔。USB‑C 沿用完整版结构，水平、左右居中，中心比壳厚中线低 **0.55 mm**。
左下 SW18、右上 SW5 为试样特例，轴绕中心旋转 90°，两颗轴的焊盘距板边约 6.00 mm 或以上；上壳卡扣和背板方槽随之调整。

| 后排 | Win | Shift | Fn | Caps |
| --- | --- | --- | --- | --- |
| 中排 | Esc | Enter | 1 | C |
| 前排 | Space | V | Del | Backspace |

- [打样 ZIP（含彩色整机 STEP）](Atelier65-USB13-Prototype.zip) · [布局图](LAYOUT/Atelier65-USB13-Key-Layout.svg)
- [上壳](MECHANICAL/Atelier65-USB13-Upper.stp) · [背板](MECHANICAL/Atelier65-USB13-Base.stp)
- [原理图及 PCB](PCB/Atelier65-USB13.kicad_pro) · [GPIO 表](PCB/key-pin-map.csv) · [首件检查](FAB/YWF-first-article.md)
- [固件与烧录](FIRMWARE/README.md) · [Windows 改键工具](Windows/README.md)

本轮整理 10 个普通信号和背光支路，净少 60 段走线。板框、钻孔、焊盘、钢网与元件位置不变。[布线和焊接余量核验](PCB/routing-refinement.json)

数字核验不代替首件实测。旧样板烧录文件、生产包与本版不通用。绝缘膜由装配方自行处理，不纳入 CAD。

在试样目录运行 `python3 package_prototype.py --ywf --compact` 即可从干净克隆复打包。两个整机 STEP 若不在 `MECHANICAL/`，脚本只从仓库已有的打样 ZIP 读取它们，并按当前 CAD 报告校验 SHA‑256。若模型已改，请把重新生成和核验的整机 STEP 放进 `MECHANICAL/`，同时更新对应报告；脚本会拒绝旧版或损坏的模型。

裸板和贴装板预览仍在 `MECHANICAL/`；压缩包保留彩色整机与零件树。
