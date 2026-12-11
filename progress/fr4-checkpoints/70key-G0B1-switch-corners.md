# Atelier65 70 键：清理轴旁回折和过孔尖角

基于 [22f445b](https://github.com/isarmg/keyboard/commit/22f445b6e3fe53e890a73b325070577594fbb6e6)。仍为 0.80 mm 普通四层 FR-4、G0B1、USB Full Speed 与 5×15 矩阵。不改 4×4 试样、轴位、外壳、焊盘、线宽、孔位、原理图及固件。

- SW58、SW9 附近消除 0.05 mm、0.02 mm 的短回折；进过孔的线段拉顺。
- SW37、SW39 附近保留分支，将底层两条出线的夹角从 45° 改为 90°，绕开旁边的背光网及过孔。SW36、SW50、SW67 附近分支改为垂直接入主干；不为追求少一段而牺牲净空。
- 另删除同层、同网、同线宽、被另一段铜完全覆盖的 30 段冗余对象，不改变那部分实际铜形。合计原生走线段净减 27 段。不是全板所有尖角清零。
- KiCad 10.0.8：0 未连接、0 规则错误、0 原理图差异；207 条原有庭院/丝印警告未屏蔽。四层 Gerber/Excellon/IPC-D-356 回读 178 网，无开路、无短路。USB 差分线几何及参考地采样未改变。
- 工程源码，不是下单包。仍需首件实测和装配验证。

## 复现

在 [上一轮对应的 KiCad PCB](70key-G0B1-visible-routing.md) 所在目录应用 [本轮源码补丁（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/progress/fr4-checkpoints/70key-G0B1-switch-corners.patch.gz)：

```sh
gzip -dc /path/to/70key-G0B1-switch-corners.patch.gz | patch -p1
sha256sum Atelier65-F446-1k.kicad_pcb
```

- 应用前 PCB SHA-256：`46765300aadb2f06b7cac2ce0d9e2db23bebfe2eca13eb372f985877a4525eef`
- 应用后 PCB SHA-256：`6a72816cac09213a166e2b36783324bbaa6e27845be36359259c37e4413e04c5`
