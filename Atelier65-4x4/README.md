# Atelier65 4×4 试样 · STM32G0B1

这是 4×4 试样的当前工程源文件。16 键，逐键二极管，4×4 COL2ROW；USB 2.0 Full-Speed（12 Mb/s）、1 ms HID 回报。70.94 × 70.20 mm，四层普通 FR-4，名义板厚 0.80 mm。轴距和局部结构沿用完整版，不作等比缩小。

- [KiCad 工程](KiCad/Atelier65-4x4.kicad_pro)：用 KiCad 10 打开；PCB、原理图、板规和本地库同目录。
- [固件源文件](Firmware/README.md)：专用于试样；与 70 键或旧 F446 固件不互换。开发用 USB 标识并非量产分配。
- [上壳和 14.2 mm 背板 STEP](Mechanical/README.md)：原验证模型，不含旧版整机装配体。
- [装配评审](Assembly/README.md)：BOM、CPL、核验结果以及下单前必须解决的限制。

**目前不是可下单版本。** 保留两个 USB-C 定位孔铜环及公差问题、两处锡膏开窗内过孔、背板槽的焊点侧壁验收，以及首件实物验证。本目录不包含 Gerber/钻孔下单包或可刷写二进制。
