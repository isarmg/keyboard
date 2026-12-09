# USB13 烧录与键位

首件用 SWD 烧录本目录的 [USB13 固件](Atelier65-USB13.bin)，地址 `0x08000000`。不要使用根目录 70 键主板的固件。

| 调试器 | 打样板 |
| --- | --- |
| SWDIO / SWCLK | TP3 / TP4 |
| NRST / GND | TP5 / TP9 |
| 目标电压参考 VTref | TP8（板上 3.3 V） |

TP6 是 BOOT0，R4 将其下拉；正常运行时无需短接。STM32F446 硬件复位进入系统 ROM 需要 **BOOT0=1 且 BOOT1=0**。本版 U1 的 PB2/BOOT1（J5）未接线，仅拉高 TP6 不能保证进入 USB DFU。裸片首次烧录及救援使用上表的 SWD 接口。见 [ST RM0390，第 2.3 节、表 2](https://www.st.com/resource/en/reference_manual/rm0390-stm32f446xx-advanced-armbased-32bit-mcus-stmicroelectronics.pdf#page=61)。

13 键独立直连，USB HID 轮询间隔 1 ms，VID:PID 为 `FEED:677D`。按住 Fn 再按 V，切换 13 颗白色背光；配置前及挂起期间关闭。3U 空格只有 SW33 一个电气开关。

## 重建

QMK 版本 `261e936c14c7b732a2fd6c9bd2a5ac4f405a987f`。把本目录的 `atelier65_usb13` 放入 QMK 的 `keyboards/` 后，在 QMK 根目录运行：

```sh
qmk compile -kb atelier65_usb13 -km default -e DFU_SUFFIX_ARGS=
```

[原始 BIN/ELF 校验值](verification.json) · [首件检查](../FAB/First-article.md)
