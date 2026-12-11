# Atelier65 两版 14.2 mm 对齐背板

**仅用于设计核对，不是加工放行版。** 仅修改背板上的轴下避让槽。试样 4×4、完整 70 键分别有 16、70 个槽，均按定位板孔中心及 19 mm 键距对齐；槽 14.20 × 14.20 mm、R1、深 0.50 mm。外轮廓、上壳、固定孔、PCB 及既有制板和加工包没有改动。

按 Ø3.40 mm 焊点包络计算，两版每颗轴的 2 号脚包络均会越过最近槽壁约 0.50 mm。这是保守设计包络的几何结果，不是对真实焊点形貌的测量。绝缘膜不计入机械净空。试装未完成前请勿直接用该包下单。

## 内容与重建

- `Models/`：两份独立的背板 STEP，经有效实体与槽位回读。
- `Verification/`：回读与焊点侧壁核对。
- `Source/70key-backplate.patch`：基于 GitHub main `42367e2fb33ca52213036aa804df5c71f7fe3eba` 的机械源码。在独立检出应用该补丁后，调用 `MECHANICAL.model.case7.build_review_base()`，用 CadQuery 导出 STEP。
- `Source/4x4-backplate.patch`：从 main 的 `progress/fr4-checkpoints/Atelier65-4x4-FR4-whole-board-review.zip` 解出，以 `Atelier65-4x4/` 为根目录应用。用内含的 `Atelier65-USB13/MECHANICAL/case_parts.py --output <新目录>` 重建；只取 Base，不更新其它零件。工程目录名保留 USB13，但应用对象是包内 16 键试样。原有侧壁验证出现失败是已知限制，不应放宽检查。

[下载两版 STEP 与验证文件 ZIP（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/progress/mechanical-checkpoints/14p2-aligned-backplates/Atelier65-14p2-Aligned-Backplates-Review.zip)

ZIP SHA-256: 255746276cc31b5148d2fe33fca1e5e02fdab8a988ce6b8cc2245193af9582a2
