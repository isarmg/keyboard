# Atelier65 70 键 G0B1：四层布线清理

本轮只更新 70 键完整版的矩阵 PCB 源码。继续使用 STM32G0B1CEU6、5×15 COL2ROW 和 USB Full Speed（12 Mb/s）；1,000 Hz 回报、2,000 Hz 全键扫描是验收目标，后者尚未实测。不改 4×4、外壳、轴位、背光设计或 USB-C 选型。

- 四层逐层复核，合并 63 处同网同宽共线线段（顶层 55、底层 6、两张内层各 1），不改变这些直线的中心线或宽度；删除 10 段 3V3 悬空线和 2 个未实现换层的 3V3 过孔。没有借此改动其余拐弯。
- KiCad 10.0.8：0 未连接、0 规则错误、0 原理图差异；207 条未屏蔽警告是 199 条庭院重叠和 8 条丝印问题。此前 3 条走线和过孔告警已清零；原理图未改，ERC 基线 0。
- 四层 Gerber、Excellon 与 IPC-D-356 回读：178 个命名网络，0 开路、0 短路。USB 差分线几何与基线相同，3,387 个采样点的参考地状态逐点一致。
- 332 个封装、焊盘位置和尺寸、PCB 外框、四层 0.80 mm 叠层不变；377 个过孔均为原有 Ø0.30 mm 机械通孔，没有新增孔。
- G0B1 固件沿用现有候选，不修改端点设置。这里没有宣称实机 2 kHz 扫描、键盘延迟、贴装或装配通过。仍须完成 [打样前核对](70key-G0B1-preflight.md)，尤其是 USB-C 定位孔和剩余庭院/丝印问题。不是下单包。

## 复现源码

解压 [矩阵闭合源码（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/progress/fr4-checkpoints/Atelier65-70key-G0B1-matrix-clean-source.zip)，进入其中的 `Atelier65-G0B1-matrix/`。旧工程文件名保留是为了 KiCad 项目关联，其中的硬件实际为 G0B1，不是 F446。

```sh
# 在解压后的 Atelier65-G0B1-matrix/ 目录执行
gzip -dc /path/to/70key-G0B1-routing-polish.patch.gz | patch -p1
sha256sum Atelier65-F446-1k.kicad_pcb
```

- 基线 PCB SHA-256：`3c1d0ff918c77f858dd11918442e91ef64e85db4c21a2ab36bbbffc49024c662`
- 应用后 PCB SHA-256：`adb35d8f5782b22e2220e416f35d89d9c7d5274f90afa58bf5840093faa31501`
- [布线源码补丁（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/progress/fr4-checkpoints/70key-G0B1-routing-polish.patch.gz)
