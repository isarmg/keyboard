# Atelier65 70 键：矩阵行线改为直干线与短支路

基于 [b909949](https://github.com/isarmg/keyboard/commit/b909949933e699361778b3e0a6aeccfb0474ee23)。仍为 G0B1、USB Full Speed、5×15 COL2ROW 和四层 0.80 mm FR-4；不改固件、外壳、试样或元件位置。

## 整段重排

- 把 KROW0–KROW4 的 **9 段区域干线**改为平直走廊，沿现有过孔垂直接短支路。覆盖顶排和底排左右、中间三排的可用区段；共约 **646 mm 直干线**。
- 8 段保留在底层；KROW1 左侧 38 mm 走廊改走 In2.Cu，用原有过孔换层，避开底层现有走线。没有重走背光供电。
- 在改动范围内，136 段走线变为 77 段，少 59 段；中心线总长增加约 17.8 mm，换取长直干线和统一的接入方向。轴孔、焊脚净空规则与 0.15 mm 矩阵线宽不变。受过孔或背光限制的区段按原布线保留。

## 验证

- KiCad 10.0.8：0 未连接、0 规则错误、0 原理图差异。207 个原有庭院和丝印警告的对象逐项一致。
- 四层 Gerber/Excellon/IPC-D-356：178 网无开路、无短路。USB 差分几何和原采样回流地状态不变。
- 332 个封装、板框、轴位和 377 个 Ø0.30 mm 通孔保持不变。本次是工程源码，不是首件验收或下单包。

## 复现

先按 [上一轮 PCB](70key-G0B1-switch-corners.md) 复原基线。进入 KiCad 工程目录应用 [本轮补丁（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/progress/fr4-checkpoints/70key-G0B1-row-trunks.patch.gz)：

```sh
gzip -dc /path/to/70key-G0B1-row-trunks.patch.gz | patch -p1
sha256sum Atelier65-F446-1k.kicad_pcb
```

- 应用前：`6a72816cac09213a166e2b36783324bbaa6e27845be36359259c37e4413e04c5`
- 应用后：`2aa585acdd533d19387f8abcba747338f1d7bc461e3641ddaba7cec118bb00e3`
