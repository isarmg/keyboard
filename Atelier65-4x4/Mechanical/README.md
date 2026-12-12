# 4×4 机械评审

- [上壳 STEP](Atelier65-4x4-Upper.stp)：SW20 卡扣槽已转 90°，保留轴中心、外轮廓及螺钉尺寸。U902 正上方的内侧避让槽深 **0.50 mm**，只向右延长，去掉原右侧余边；不穿外表面。
- [背板 STEP](Atelier65-4x4-Base-14p2-Review.stp)：16 个 14.20 × 14.20 mm、R1、深 0.50 mm 主槽。各轴 2 号脚侧壁加同深 Ø3.90 mm 局部圆弧避让。
- 模型指纹见 [SHA256SUMS](SHA256SUMS)，数字复核见[装配核验](../../progress/verification/g0b1-current/assembly-fit/README.md)或首件完整包内 Verification/ASSEMBLY-FIT.md。卡扣与真实焊点均须实物试装。

## U902 上壳避让

- 槽宽 Y 4.30 mm、R0.60。STEP 刀路包络 X 132.45–138.10 mm、Y 65.30–69.60 mm；凸台原面 Z4.54，槽底 Z5.04。用现行 STEP 评审，勿使用上一版只加深、未去凸边的附件。
- [CAD 前后剖面](U902-Relief-Section.png)。回读最小净空 **0.54 mm**，二维偏移各 ±0.10 mm 且浅铣 0.05 mm 的四角组合最小 **0.45 mm**；名义槽底壁厚抽样 **2.26 mm**。这些不是量产放行，仍须试装和工艺核对。
- PCB、背板、轴座、螺丝位、外轮廓及 USB-C 开口均未改。
