# 70 键壳体参考

- [上壳 STEP](STP/ATELIER65_UPPER.stp)保留现行几何。
- [14.20 mm 背板 STEP](STP/ATELIER65_BASE.stp)采用按固定板孔位对齐的 70 槽版本，R1、名义深度 0.50 mm。只供工程核对；焊点高度不能替代横向净空检查。
- 用 `python -m MECHANICAL.build --housing-only --output build/mechanical` 重建壳体。旧整机渲染、装配报告和切片不作为 G0B1 装配证据。G0B1 整机生成和工厂首件仍未放行。
- [4×4 的壳体](../Atelier65-4x4/Mechanical/README.md)独立保留。
