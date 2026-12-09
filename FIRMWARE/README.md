# Atelier65 F446 1 kHz 背光版固件

STM32F446ZEJ6 使用 12 MHz HSE，68 个轴各接一条 GPIO。Fn + L 通过 PC10 开关 TPS22919，控制 68 颗背光。PC2 的 Caps Lock 指示灯独立响应主机。原始 BIN 的烧录起点为 **0x08000000**。[发布镜像](Atelier65-F446-1k-Backlight.bin) · [引脚表](../PCB/key-pin-map.csv) · [镜像核验记录](verification.json)

## 当前镜像

使用 QMK 提交 `261e936c14c7b732a2fd6c9bd2a5ac4f405a987f`、该提交所指的子模块、xPack Arm GNU Toolchain 15.2.1-1.1 和 GNU Make 4.4.1 在 Linux 重建。QMK strict lint 通过，重建的 56,508 字节 BIN 与仓库发布件逐字节相同，SHA-256 为 `72fdc8031a439188d7eb9e660a6520944fb8b8a0db36cfc7c1140fa470664d59`。校验程序比较 ELF 的全部 Flash 装载内容、68 条 GPIO 和基础层、Fn 层各 68 个键位。[固定 QMK 版本](https://github.com/qmk/qmk_firmware/tree/261e936c14c7b732a2fd6c9bd2a5ac4f405a987f) · [工具链](https://github.com/xpack-dev-tools/arm-none-eabi-gcc-xpack/releases/tag/v15.2.1-1.1)

| USB 描述符 | 发布件中的值 |
| --- | --- |
| 样机 VID/PID，bcdDevice | FEED:676D，0x0041 |
| USB 供电类型及配置电流 | 总线供电，250 mA |
| Boot 键盘 interrupt IN | 端点 0x81，8 字节，1 ms |
| 共享 HID interrupt IN | 端点 0x82，32 字节，1 ms，NKRO 报告 ID 6 |
| 远程唤醒 | 配置描述符声明支持，主机可启用 |

## 重建与核验

先准备指定版本的 QMK 工作树及其子模块，在 Python 虚拟环境安装 QMK CLI，并准备 GNU Make 和 ARM 工具链。以下命令中的 Unicorn 用于执行发布 BIN 的 Cortex-M 指令。将环境变量 `QMK_HOME` 设为该工作树路径。以下命令从键盘仓库根目录执行。核验程序默认读取仓库中的 BIN 和当前 PCB 引脚表，并将结果写到 `FIRMWARE/verification.json`。

```sh
python3 -m pip install unicorn==2.1.4
python3 FIRMWARE/generate_keyboard.py
mkdir -p "$QMK_HOME/keyboards/atelier65_f446_1k_backlight"
cp -R FIRMWARE/atelier65_f446_1k_backlight/. "$QMK_HOME/keyboards/atelier65_f446_1k_backlight/"
(
    cd "$QMK_HOME" || exit 1
    qmk lint --strict -kb atelier65_f446_1k_backlight &&
    qmk compile -kb atelier65_f446_1k_backlight -km default -e DFU_SUFFIX_ARGS=
)
python3 FIRMWARE/verify_build.py --elf "$QMK_HOME/.build/atelier65_f446_1k_backlight_default.elf"
```

## USB 挂起时的背光

ChibiOS 在清空 USB 事件队列之后检查总线状态。若挂起中断在这两步之间到达，主循环会先进入休眠，挂起通知要等到主机唤醒后才能分发。固件在休眠入口直接拉低 PC10，保留 Fn + L 的用户选择。前一版镜像在这一时序下进入第一次休眠时 PC10 仍为高电平，新版在进入休眠前已拉低。ARM 回放同时核对配置前、已配置、挂起、恢复及总线复位时的 PC10 电平。实板 VBUS 电流另行测量。[QMK 主循环](https://github.com/qmk/qmk_firmware/blob/261e936c14c7b732a2fd6c9bd2a5ac4f405a987f/tmk_core/protocol/chibios/chibios.c) · [回放程序](verify_suspend.py) · [核验记录](verification.json)

## 烧录和首件放行

- SWD 治具接 TP1（3V3 电平参考）、TP2（GND）、TP3（SWDIO）、TP4（SWCLK）、TP5（NRST）。给主板供电，烧录上述 BIN 到 0x08000000，逐字节读回并复位。正常启动时 BOOT0 为低。工装如使用片内 USB DFU，通过 TP6 在复位时将 BOOT0 拉高，刷写后恢复低电平并复位。进入系统引导程序时注意 USART3 与 PC10 的引脚复用。[STM32 系统引导程序说明](https://www.st.com/resource/en/application_note/an2606-stm32-microcontroller-system-memory-boot-mode-stmicroelectronics.pdf)
- 在实板上记录 USB 两个插入方向的枚举、68 键逐键输入、NKRO、Fn + L、主机 Caps Lock 反馈及挂起恢复。固件启动时先将 PC10 拉低，只有 USB 已配置时才允许使能背光，进入挂起后关闭，唤醒并恢复配置后按先前设置恢复。[键盘控制代码](atelier65_f446_1k_backlight/keymaps/default/keymap.c)
- 分别测量配置前、已配置且背光全开、主机挂起时的整板 VBUS 电流。USB 2.0 配置前按 100 mA、配置后按描述符 250 mA、挂起稳态按 2.5 mA 的限值验收。固定 QMK 版本的 ChibiOS 挂起循环执行通用挂起处理并等待 17 ms，整板挂起电流仍须实测。对主机启用与禁用远程唤醒的情形分别记录按键唤醒结果。[QMK 挂起实现](https://github.com/qmk/qmk_firmware/blob/261e936c14c7b732a2fd6c9bd2a5ac4f405a987f/platforms/chibios/suspend.c) · [USB 2.0 规范与 Suspend Current Limit Changes ECN](https://www.usb.org/document-library/usb-20-specification)
- **对外量产放行仍需具备使用权的 USB VID 及其 PID 分配。** 当前镜像声明制造商为 Private Prototype，使用样机 FEED:676D。取得分配后，在生成器中更新 USB 身份和制造商，重建并核验固件，更新贴装包内的 BIN，再用生产身份完成实机枚举及电流验收。[生成器](generate_keyboard.py) · [生产包导出](../FAB/README.md)
