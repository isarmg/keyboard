# Atelier65 4×4 试样 · STM32G0B1

这是 4×4 试样的当前工程源文件。[两版首件完整包下载](../FAB/First-Article/README.md)。16 键，逐键二极管，4×4 COL2ROW；USB 2.0 Full-Speed（12 Mb/s）、1 ms HID 回报。70.94 × 70.20 mm，四层普通 FR-4，名义板厚 0.80 mm。轴距和局部结构沿用完整版，不作等比缩小。

- [KiCad 工程](KiCad/Atelier65-4x4.kicad_pro)：用 KiCad 10 打开；PCB、原理图、板规和本地库同目录。
- [固件源文件](Firmware/README.md)：专用于试样；与 70 键或旧 F446 固件不互换。开发用 USB 标识并非量产分配。
- [上壳和 14.2 mm 背板 STEP](Mechanical/README.md)：原验证模型，不含旧版整机装配体。
- [装配评审](Assembly/README.md)：BOM、CPL、核验结果以及下单前必须解决的限制。

**当前首件评审，未放行。** U5、D221、D222 已移位避让上壳，外壳不变。见[当前三处移位与复核](Verification/CURRENT-POSITION-REVIEW.md)。U3 装配净空和 USB‑C 加工公差仍须首件确认。

此前工程审查： 已整理 C8 支路、收掉悬空尾线、校正细线宽度，并移开两处焊膏开窗内的过孔。USB 定位孔、公差和背板焊点侧壁等限制仍须首件实物验证。参见 [本版校验](Verification/Engineering-review.md) 和 [仅评审 CAM 包（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/Atelier65-4x4/Verification/Engineering-review-NOT-ORDERABLE.zip)。


4×4 最新重设计及验收口径见 [4×4 重设计](Verification/4x4-Redesign.md)。70 键版本未改。

4×4 最新更正：顶层和底层与内层的圆形铜皮避空尺寸完全一致，走线、贴装坐标和钻孔不变。

当前修订：4×4 新增 USB 供电短路锁断，R901 更新为 2.2 Ω；70 键不变。[电气及首件复核](Verification/USB-Short-Protection.md)。

4×4 移除 U902 并恢复对应上壳，保留 U901 短路保护。[本次核验](Verification/Direct-Enable.md)。
