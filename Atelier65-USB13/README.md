# Atelier65 USB 样板 · 三行四列

12 个标准 1U 键，19 mm 键距，外壳 **82 × 70 × 7 mm**，PCB **76 × 59.80 × 0.80 mm**。四个螺丝孔位于内部，与上壳、PCB、背板同步。USB‑C 水平且左右居中；接口中心距壳体上下中心 **0.30 mm**，未做成完全上下居中。详见[机械尺寸与装配](MECHANICAL/CNC.md)。

| 后排 | Win | Shift | Fn | Caps |
| --- | --- | --- | --- | --- |
| 中排 | Esc | Enter | 1 | C |
| 前排 | Space | V | Del | Backspace |

- [打样 ZIP（含彩色整机 STEP）](Atelier65-USB13-Prototype.zip) · [布局图](LAYOUT/Atelier65-USB13-Key-Layout.svg)
- [上壳](MECHANICAL/Atelier65-USB13-Upper.stp) · [背板](MECHANICAL/Atelier65-USB13-Base.stp)
- [原理图及 PCB](PCB/Atelier65-USB13.kicad_pro) · [GPIO 表](PCB/key-pin-map.csv) · [首件检查](FAB/YWF-first-article.md)
- [固件与烧录](FIRMWARE/README.md) · [Windows 改键工具](Windows/README.md)

数字核验不代替首件实测。旧样板烧录文件、生产包与本版不通用。绝缘膜由装配方自行处理，不纳入 CAD。

完整 ZIP 用 `python3 package_prototype.py --ywf --compact` 从同一组已核验文件复打包；裸板和贴装板独立预览仍在 `MECHANICAL/`，ZIP 内保留彩色整机与零件树。
