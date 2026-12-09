# Atelier65 生产文件

- [制板包](Atelier65-PCB-fabrication.zip)包含四层 Gerber X2、板框、PTH／NPTH 和两组激光盲孔 Excellon、塞孔与填孔位置、IPC-D-356 电测网表，以及英文板厂说明。
- [贴装包](Atelier65-PCB-assembly.zip)包含采购 BOM、177 个正面坐标、正面钢网和 STM32 烧录镜像。68 个 Kailh 轴体在回流后焊接。
- [版本校验](verification.json)记录 PCB、生产包和固件的 SHA-256。[KiCad DRC](../PCB/drc.json)记录 0 项错误、0 项未连接。

制板采用 **0.80 mm 四层 FR-4、ENIG**。标称外形为 **260.60 × 89.20 mm**。相邻层激光盲孔为 L1–L2 共 11 个、L3–L4 共 10 个，选带两面激光盲孔和选择性填孔能力的板厂。按制板包内的 31 个坐标填孔并平坦化。29 个过孔的钻孔与贴装焊盘铜面相交，另 2 个为 U1 的 M8 和 M4 扇出孔，孔边距铜面 0.020 mm，进入阻焊开窗。J1 的四个壳脚为金属化槽，随 PTH 钻铣文件加工。

有料号的器件按 BOM 料号采购。无料号的电阻电容按 BOM 参数采购。固件写入 STM32 的 `0x08000000`，使用私有样机 VID/PID `FEED:676D`。[固件和刷写说明](../FIRMWARE/README.md)

首件需完成 USB 正反插枚举、68 键测试、背光开关与挂起恢复、VBUS 电流测量以及装壳试配。[裸板 STEP](../MECHANICAL/review/Atelier65-Bare-PCB.step) · [整机 STEP](../MECHANICAL/review/Atelier65-Assembly.step)
