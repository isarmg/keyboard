# Atelier65 · STM32G0B1 工程主线

| 版本 | PCB / 原理图 | 固件 |
| --- | --- | --- |
| 70 键完整版，5×15 COL2ROW | [PCB](PCB/README.md) | [70 键固件](FIRMWARE/README.md) |
| 16 键试样，4×4 COL2ROW | [4×4 试样](Atelier65-4x4/README.md) | [试样固件](Atelier65-4x4/Firmware/README.md) |

两套均为 0.80 mm 普通四层 FR-4、STM32G0B1CEU6、USB Full-Speed（12 Mb/s），配置为 1 ms HID 端点间隔。保持此前构建验证的扫描和去抖设置。两版固件不互换。

**这是当前开发基线，不是走线验收版或投产版。** 走线仍在优化；DRC、ERC 与制造图回读是电子设计检查，不代表观感、工厂能力或首件实测。旧 F446 制造包、量产 BIN 和 12 键试样不再作为默认资料。需要旧版本时，使用[迁移前的 Git 历史](https://github.com/isarmg/keyboard/tree/ff1e2949a487a91780be8407a904bd43e2257fa8)，不要与 G0B1 混用。

- [外壳与 14.2 mm 背板](MECHANICAL/README.md)
- [打样状态与验证边界](FAB/README.md)
- [Windows 旧工具说明](Windows/README.md)

## 70 键重布线工程

独立的 [5×14 四层重布线草稿](progress/70key-reroute/README.md) 正在开发。草稿未收线，不可打样；现行 KiCad 工程不受影响。
