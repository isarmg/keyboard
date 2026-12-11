# Atelier65 70 键四层 G0B1 矩阵：PCB 布线检查点

**不可打样。** 普通四层、0.80 mm、Ø0.30 mm 机械通孔。保留原板外形、孔位、轴位、LED 和 USB-C 连接器位置；不替换生产文件或 4×4 试样。

- 已接通 70 条开关至各自二极管的局部线路，以及 ESD 到 G0B1 的 USB 数据对。插座到 ESD 的铜线路径未改。
- KiCad 无硬规则错误或原理图差异；仍有 **161 处待连接**，包括还没接入的行列总线及主控供电、调试等。另有 219 项警告，未宣称装配或制造通过。
- Gerber/钻孔、IPC 交叉验证未发现短路，未发现 USB 数据线或开关至二极管局部连线断裂。与直连版比较，原插座段参考地采样未损失；新增 USB 段 1,413/1,413 个采样点下有参考地。未实测信号完整性。
- 下一步在保护 USB 地参考的前提下完成供电、调试和 20 根行列总线；之后做整板独立回读与四层目检，最后才改 4×4。

当前 PCB SHA-256: `82d20289eb6b9cc143feac86c2706755f450fe4027730d4a14276cf7ff8b08c6`

[PCB 源码 ZIP（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/progress/fr4-checkpoints/Atelier65-70key-G0B1-matrix-USB-local-source.zip)

ZIP SHA-256: `7ade85094ee41c60d916299980f41d43677a190a1290450eacccba2658ec4901`.
