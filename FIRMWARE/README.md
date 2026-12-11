# Atelier65 70 键 G0B1 · 5×14 固件源码

适用于本仓库当前的 70 键 5×14 COL2ROW PCB。行是 PA0–PA4；14 个列脚按物理列顺序配置，PB4 未用。原理图、引脚表、QMK 与 Vial 坐标核对通过；**新版尚未编译或上板**。旧 5×15、旧 F446 和 4×4 固件不可用于本版。

## 构建和验证
使用固定的 Vial-QMK 提交 `dd43959ae5c08d8a28d38a1acf7b04e86b14a344` 与子模块清单 [needed](needed)，以及此前的 GNU Arm 15.2.1-1.1 和 QMK CLI 1.2.0。以下命令在干净的 Vial-QMK 根目录运行；`STAGE` 指本目录。运行扫描模拟另需 Unicorn 2.1.4。

```sh
cp -R "$STAGE/atelier65_g0b1" keyboards/
patch -p1 < "$STAGE/guarded-efl.patch"
qmk lint --strict -kb atelier65_g0b1 -km default
make -j6 atelier65_g0b1:default DFU_SUFFIX_ARGS=
python3 "$STAGE/verify_firmware.py" .build/atelier65_g0b1_default.elf atelier65_g0b1_default.bin keyboards/atelier65_g0b1/keyboard.json keyboards/atelier65_g0b1/keymaps/default/vial.json
python3 "$STAGE/simulate_scan.py" .build/atelier65_g0b1_default.elf atelier65_g0b1_default.bin keyboards/atelier65_g0b1/keyboard.json
```

[旧 5×15 工程与构建记录](https://github.com/isarmg/keyboard/tree/84df3676e8dc876cdc503500337e10528e93cfce/FIRMWARE)仅供追溯。使用新矩阵前需要重新构建并验证；不要套用旧版模拟结果或迁移旧键位配置。
