# Atelier65 首件生产文件

| 交付 | 内容 |
| --- | --- |
| [制板包](Atelier65-PCB-fabrication.zip) | 四层 Gerber X2、板框、PTH/NPTH、两组激光盲孔、填孔坐标、IPC-D-356 和板厂说明 |
| [贴装包](Atelier65-PCB-assembly.zip) | BOM、176 个正面回流坐标、正面钢网、J1 夹板焊接说明、68 个插件轴位及固件 |
| [机壳和固定套](../MECHANICAL/USB/README.md) | 上下壳 STEP、固定套 STEP、加工公差、夹焊顺序及首件测量 |
| [版本校验](verification.json) | 主板、固件、制板包及贴装包 SHA-256 |

PCB 为 **260.60 × 89.20 mm、0.80 mm 四层 FR-4、ENIG**。491 个通孔过孔、11 个 L1–L2 及 10 个 L3–L4 激光盲孔。填孔表共 33 处，包括 26 个布线过孔和 J1 的 7 个双面焊盘层间孔。J1 的两个后伸鱼叉耳夹焊在板边，板边到 J1 焊盘铜箔的标称退让为 0.20 mm。

裸座型号为 HK-TYCF-J7C-0165B。正面回流后，按正反两面脚序夹焊 J1，再按工序焊接轴体。固件写入 0x08000000，当前使用样机 USB VID/PID FEED:676D。首件记录须覆盖正反插枚举、68 键、背光、挂起恢复、电流、齐平度和固定套承力。[接口装配及实测项目](../MECHANICAL/USB/README.md) · [固件](../FIRMWARE/README.md)
