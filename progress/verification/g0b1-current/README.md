# 当前 G0B1 工程复核

当前 CAM、验证与源码合并至[两套首件完整包](../../../FAB/First-Article/README.md)。旧的单独审核 ZIP 只通过下表历史链接追溯，不作当前订单资料。

| 设计 | 源文件 | 工程 CAM / 复核 |
|---|---|---|
| 70 键完整版 | [KiCad](../../../PCB/Atelier65-G0B1-70key.kicad_pro) | [四层 CAM、阻容位置与独立回读（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/progress/verification/g0b1-current/70-key-engineering-review.zip) · [供电、矩阵 RC 与 USB 几何](70-key-electrical.md) |
| 4×4 试样 | [KiCad](../../../Atelier65-4x4/KiCad/Atelier65-4x4.kicad_pro) | [试样复核](../../../Atelier65-4x4/Verification/Engineering-review.md) · [工程 CAM（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/Atelier65-4x4/Verification/Engineering-review-NOT-ORDERABLE.zip) |

70 键 PCB SHA-256：`656f058d9eee00d75bd87358e76d04eaa11041bb6921d5de86ab17e532c55d3a`。4×4 PCB SHA-256：`6afa0dccc9cca4a7fc90ee9208adfd6fed0d33d335eb0350e3458fa2c5f99886`。

4×4 试样的[供电、矩阵 RC 与 USB 几何模型](../../../Atelier65-4x4/Verification/Models/REPORT.md)单独记录。

工程 CAM 和坐标只供复核，不是下单包。两版均须实际装配、焊接、上电、USB 两种插向和按键/固件验证；USB 眼图、温升、EMI 和来料公差未以软件分析代替。本轮已更新机械模型，固件不变。详见[装配核验](assembly-fit/README.md)。

最新逐层改动见 [布线清理报告](routing-cleanup/README.md)；装配报告保留当时的 PCB 指纹。

4×4 最新文件见 [矩阵主干改版与轴孔净距](4x4-matrix-reroute/README.md)；此前的两版布线清理记录保留追溯。

4×4 最新 [USB‑C 入口复用与底层矩阵优化](4x4-usb-template/README.md)。

当前两版[焊接净距和走线复查](solder-and-layer-review/README.md)。
