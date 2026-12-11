# Atelier65 G0B1 4×4 prototype firmware
Engineering source, not a production binary. Do not flash the legacy F446 or the 70-key image. The firmware source is adapted from the matching 70-key G0B1CEU6 build; full-speed USB uses 1 ms polling, with the same clock and guarded EEPROM implementation. The 4×4 project has its own Vial identifier and development PID; USB IDs are not a production allocation.

Four rows: PA0 / PA1 / PA2 / PA3; columns left to right: PB9 / PB0 / PB1 / PB2 (physical KCOL6–9); COL2ROW. Tap lower right for V; hold + top left toggles backlight. Unlock is upper-left and lower-right. Declared USB power remains the conservative 250 mA configuration pending board-level tests.

Rebuild: Vial-QMK `dd43959ae5c08d8a28d38a1acf7b04e86b14a344` with pinned submodules listed in `needed`. In its clean root copy `atelier65_g0b1_4x4` under `keyboards/`, apply `guarded-efl.patch` with `patch -p1`, then run:
```sh
qmk lint --strict -kb atelier65_g0b1_4x4 -km default
make -j6 atelier65_g0b1_4x4:default DFU_SUFFIX_ARGS=
```

Static matrix/Vial check: `python3 verify_sample_matrix.py ../Verification/Netlist.xml`. Strict QMK lint and two clean Arm GCC 15.2.1 builds passed; the 31,332-byte BIN is reproducible (see firmware-verification.json). Verified four 1 ms USB interrupt endpoints and emulated real MCU scan instructions for all 16 single keys and multi-key cases. The simulator does not measure physical latency. USB enumeration, current, matrix operation and settings storage still require a real board. No firmware binary is bundled with this source checkpoint. This source checkpoint is not a fabrication approval.
