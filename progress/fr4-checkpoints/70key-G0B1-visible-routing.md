# Atelier65 70 键：减少矩阵和背光走线的碎折

基于 [3b34591](https://github.com/isarmg/keyboard/commit/3b34591c21b8ee4c886fc749e00452816ec082ad)。本轮按实图重走，不是合并共线线段。保留 G0B1、USB Full Speed、5×15 矩阵、四层 0.80 mm FR-4 和所有 377 个 Ø0.30 mm 通孔。4×4 试样、外形、元件、焊盘和固件未改。

## 改了哪些

- 实际重走 17 处：顶层 9 处、底层 6 处、两张内层各 1 处。包括 KCOL2、KCOL14、KROW0、KROW1、背光供电与灯支路。
- 改动区域共减少 49 个原生线段，中心线总长减少约 7.0 mm。两处背光供电绕线由 9 段改为 2 段，KCOL2 与 KCOL14 各由 4 段改为 2 段。更短不是验收目标，轴孔和焊脚净空优先。
- 保留原轴孔和焊脚净空规则，没有缩线宽或新增钻孔。保护了 USB-C 和主控周边；USB 差分几何与参考地采样逐点保持不变。

## 验证

- KiCad 10.0.8：0 未连接、0 规则错误、0 原理图差异。207 条既有庭院/丝印警告与基线逐项一致；没有屏蔽。
- 四层 Gerber/Excellon/IPC-D-356 重建：178 个命名网络，0 开路、0 短路。
- 工程源码，不是下单包。为保证轴孔与焊脚净空，本轮保留了必要的孔位绕线；实体焊接、装配及 USB/键盘性能仍需首件验证。

## 应用补丁

先解压 [矩阵闭合源码（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/progress/fr4-checkpoints/Atelier65-70key-G0B1-matrix-clean-source.zip)，在其中的 `Atelier65-G0B1-matrix/` 目录应用 [第一轮补丁（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/progress/fr4-checkpoints/70key-G0B1-routing-polish.patch.gz)，再应用 [本轮补丁（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/progress/fr4-checkpoints/70key-G0B1-visible-routing.patch.gz)：

```sh
gzip -dc /path/to/70key-G0B1-visible-routing.patch.gz | patch -p1
sha256sum Atelier65-F446-1k.kicad_pcb
```

- 应用前 PCB SHA-256：`adb35d8f5782b22e2220e416f35d89d9c7d5274f90afa58bf5840093faa31501`
- 应用后 PCB SHA-256：`46765300aadb2f06b7cac2ce0d9e2db23bebfe2eca13eb372f985877a4525eef`
