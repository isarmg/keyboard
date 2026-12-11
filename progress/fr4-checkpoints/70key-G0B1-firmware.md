# Atelier65 70 键 STM32G0B1CEU6 固件和打样核对

**首件候选源码，不是量产发布。** 对应 PCB 源码 `3c42e5a`。有线 USB，4 层 0.8 mm 的 70 键完整版；没有改 4×4。

## 构建结果

- 两次从干净构建目录编译，BIN 逐字节一致；严格 QMK lint 通过。BIN 31,828 字节，SHA-256 `6c7431c0bd41440292ba1786c606f559bcefda17675d09014d582e555389696c`。
- 二进制读取确认 5×15 COL2ROW 的 PA0–PA4 行线、GPIOB 15 列，70 个物理位置与 Vial 定义一致。Cortex-M Thumb 指令模拟覆盖空键、70 个单键、同排/跨排组合、70 键同时闭合；GPIO 模拟跳过微秒等待，不能代替实板延迟测量。
- G0B1 USB HSI48 使用 USB SOF 自动校准。USB 描述符 FEED:676D / 0x0060，声明 250 mA；四个中断端点均为 1 ms。Raw HID IN 0x82／OUT 0x03，NKRO 共享 IN 0x84，端点号不同于旧 F446。
- 512 KiB G0B1CE 使用双 Bank；[ST RM0444 表 12](https://www.st.com/resource/en/reference_manual/rm0444-stm32g0x1-advanced-armbased-32bit-mcus-stmicroelectronics.pdf#page=73)。项目补丁只允许在未换 Bank 的物理 Bank 1 第 56–63 页做设置写入/擦除。程序加载地址 0x08000000，链接边界 0x0801C000；设置区 0x0801C000–0x0801FFFF（16 KiB，逻辑 EEPROM 为 4 KiB）。不会自行写 Option Bytes，错误芯片容量或 Bank 映射时不运行写入。Flash 持久化和上电仍待实板。
- 制造核对见 PCB-preflight.md；BOM-delta.csv 是与旧 F446 的差异清单，不是可直接上传的完整 BOM。

## 重建

使用 Vial-QMK `dd43959ae5c08d8a28d38a1acf7b04e86b14a344` 和其固定子模块（见 needed）、xPack GNU Arm 15.2.1-1.1、GNU Make 4.4.1。在独立工作树装 `requirements.txt`、QMK CLI 1.2.0；运行模拟另需 Unicorn 2.1.4。以下命令均在干净、未应用过该补丁的 QMK 根目录执行：

```sh
cp -R "$STAGE/atelier65_g0b1" keyboards/
patch -p1 < "$STAGE/guarded-efl.patch"
qmk lint --strict -kb atelier65_g0b1 -km default
make -j6 atelier65_g0b1:default DFU_SUFFIX_ARGS=
python3 "$STAGE/verify_firmware.py" .build/atelier65_g0b1_default.elf atelier65_g0b1_default.bin keyboards/atelier65_g0b1/keyboard.json keyboards/atelier65_g0b1/keymaps/default/vial.json
python3 "$STAGE/simulate_scan.py" .build/atelier65_g0b1_default.elf atelier65_g0b1_default.bin keyboards/atelier65_g0b1/keyboard.json
```

不要刷旧 F446 镜像。首块板用 SWD 调试，未确认芯片型号、选项字节和实测供电前不可直接投产。USB VID/PID 是项目调试配置，量产需合法 VID/PID。

[源码和核验脚本（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/progress/fr4-checkpoints/Atelier65-70key-G0B1-firmware-preflight-source.zip)

ZIP SHA-256: `c0d962a6c1d8c7c2a329646d958f85e777874abfa92fffddc2cd9a635747374d`

[打样前核对](70key-G0B1-preflight.md)
