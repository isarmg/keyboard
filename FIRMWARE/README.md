# Atelier65 F446 1 kHz 背光版固件

**Fn + L** 同时开关 68 颗单色按键灯。背光上电默认关闭，USB 枚举完成后可开启。USB 挂起时熄灭，唤醒后恢复原设置。PC2 的 Caps Lock 指示灯仍独立响应主机状态。

主控为 STM32F446ZEJ6，使用 12 MHz HSE 和 1 ms 全速 USB HID。保留原有的 68 路独立按键脚位与 NKRO。PC10（U1 的 B11）以高电平开启 TPS22919。USB 配置声明 250 mA，私有样机使用 VID/PID `FEED:676D`。

用随板的 [引脚表](../PCB/key-pin-map.csv) 生成 `keyboard.json`。将 `atelier65_f446_1k_backlight` 目录复制到 QMK 的 `keyboards/` 目录，在 QMK 工作区编译。

```sh
python generate_keyboard.py
qmk lint --strict -kb atelier65_f446_1k_backlight
qmk compile -kb atelier65_f446_1k_backlight -km default
```

随附镜像使用 QMK 提交 `261e936c14c7b732a2fd6c9bd2a5ac4f405a987f`、xPack ARM GCC 15.2.1 和 GNU Make 4.4.1 编译。缺少 `dfu-suffix` 时，编译命令可加 `-e DFU_SUFFIX_ARGS=` 生成原始 BIN。将 BIN 写到 `0x08000000`。USB DFU 刷写时先拉高 BOOT0 再复位，也可通过 SWD 刷写。STM32 系统引导程序选择 USART3 时会占用 PC10。[ST AN2606](https://www.st.com/resource/en/application_note/an2606-stm32-microcontroller-system-memory-boot-mode-stmicroelectronics.pdf#page=221)

`verify_build.py` 校验二进制内的 68 路按键、Fn + L、1 ms HID 轮询和 250 mA USB 电源描述符。样机还需实测 VBUS 电流、亮度、USB 枚举和挂起恢复。
