# Atelier65 70 键 Vial 固件

按住 Fn，依次按顶排的 `1 2 3 4 5 6 7 8 9 0 - =` 即可输入 F1 到 F12；松开 Fn，顶排恢复数字和符号。电脑端可自定义普通键、Fn 层的每个键，也可把其他实体键设置为临时层前缀。五排各有 14 个 1u 键。默认底排中间依次为 Space、PgUp、PgDn。Fn + L 开关 70 颗背光，PC2 的独立指示灯显示主机的 Caps Lock 状态。[Windows 配置工具](../Windows/README.md) · [默认键位](atelier65_f446_1k_backlight/keymaps/default/keymap.c) · [Vial 项目](https://get.vial.today/)

## 镜像与电脑端配置

| 项目 | 发布值 |
| --- | --- |
| 烧录地址、大小 | 0x08000000，64,208 字节 |
| BIN SHA-256 | `bfff2471a7dfea55d0d9b3a6fd768842476a716a5616424a7679e68a8a1c8506` |
| 样机 USB 身份 | VID/PID FEED:676D，bcdDevice 0x0050，总线供电，250 mA |
| 键盘 HID | Boot IN 0x81，8 字节；NKRO 报告 ID 6，共享 IN 0x83，32 字节；两端点间隔 1 ms |
| Vial Raw HID | 接口 1，Usage Page 0xFF60、Usage 0x61，IN 0x82、OUT 0x02，双向有效载荷各 32 字节、间隔 1 ms |
| Vial 身份 | 协议 6，UID 按线上字节次序为 `6A 7C 4B 8C 98 FD A1 FD` |
| 配置存储 | STM32F446 内置 Flash 扇区 1（0x08004000–0x08007FFF），16 KiB 物理空间，4 KiB 逻辑 EEPROM |

设备有 4 个可编辑层。层 0 是基础层，按住原 Fn 会立即启用层 1，层 2 和层 3 初始透传。例如，在工具中把 Fn 层的数字 2 位置改为 F8，按住 Fn 时每次按 2 都输入 F8，松开 Fn 后输入 2。把基础层空格键设为 `LT(2, Space)`，再把层 2 的 J 改为左方向键，便可点按输入空格、按住空格用 J 移动光标。双用途前缀的长按阈值为 200 ms；在阈值内按下第二个键，也会立即启用目标层。[逐帧 HID 回读](verification.json)

设备上电时处于锁定状态。普通改键和临时层可直接配置；受保护的操作需按工具指示同时按住实体 Esc 和最右侧方向键约 5 秒。配置工具可从固件直接读取布局定义。[Vial 定义文件](atelier65_f446_1k_backlight/keymaps/default/vial.json) · [Vial 物理解锁](https://get.vial.today/docs/security.html)

原始 BIN 在 EEPROM 区段填 0xFF，适合首次烧录。普通断电和复位保留自定义配置。对刷整份 BIN、全片擦除或改变配置存储格式的升级，先备份各层的键位，刷写后再恢复。[镜像](Atelier65-F446-1k-Backlight.bin) · [核验记录](verification.json)

## 供电与挂起

12 MHz 外部晶振提供主 PLL 输入，内核 HCLK 为 90 MHz，独立 PLLSAI 提供 USB 所需的 48 MHz。固件启动时拉低 PC10，只有主机已配置时才允许开背光。进入 ChibiOS 挂起循环时直接关灯，即使挂起中断刚好发生在通知队列清空之后也会执行。未恢复配置时保持关闭，恢复配置后按原偏好点灯。[时钟配置](atelier65_f446_1k_backlight/mcuconf.h) · [挂起回放](verify_suspend.py)

按 VBUS 5.50 V、70 路 2.70 kΩ ±1% 计算背光上限。为避免把额定测试电流下的 LED 压降当作本板小电流时的保证值，预算取压降为零。下表为设计分配，单位 mA。[采购规格](../FAB/sources/purchasing.csv) · [STM32F446 DS10693，第 23–25、56 表](https://www.st.com/resource/en/datasheet/stm32f446ze.pdf) · [USB 2.0 规范及 VBUS Max Limit ECN](https://www.usb.org/document-library/usb-20-specification)

| 项目 | 电流 |
| --- | ---: |
| 70 路全亮，5.50 V ÷（2.70 kΩ × 0.99）× 70 | ≤144.033 |
| 所有按键同时闭合，按 3.60 V、PA10/PB12 最低 7 kΩ、其余输入最低 30 kΩ | ≤9.189 |
| 背光使能下拉、Caps 灯限流及 VBUS 检测分压 | ≤5.667 |
| MCU 90 MHz、85 ℃，规格书表 23–25 的全外设基准工况最大值 | 65.500 |
| 250 mA 内留给模拟、稳压器、USB 收发器、瞬态及其他负载的余额 | 25.611 |

首件用 USB 电流表记录配置前、完成配置且全亮、挂起稳态的 VBUS 电流，限值分别为 100、250、2.5 mA。挂起测试分别覆盖无键、持续按键，以及主机允许和禁止远程唤醒的情形。回放已验证 PC10 的输出与配置恢复，整板挂起电流、实际枚举时序及 1 kHz 扫描表现须用实物记录。[实物工单](../FAB/first-article.md)

## 重建和验收

使用 Vial-QMK 提交 `dd43959ae5c08d8a28d38a1acf7b04e86b14a344` 及其子模块、xPack Arm GNU Toolchain 15.2.1-1.1、GNU Make 4.4.1，在 Python 虚拟环境中安装该工作树的 QMK CLI 依赖与 Unicorn 2.1.4。将 `QMK_HOME` 指向此固定工作树，ARM 工具链在 PATH 中。以下命令从本仓库根目录执行。[Vial-QMK 提交](https://github.com/vial-kb/vial-qmk/tree/dd43959ae5c08d8a28d38a1acf7b04e86b14a344) · [ARM 工具链](https://github.com/xpack-dev-tools/arm-none-eabi-gcc-xpack/releases/tag/v15.2.1-1.1)

```sh
python3 -m pip install unicorn==2.1.4
python3 FIRMWARE/generate_keyboard.py
mkdir -p "$QMK_HOME/keyboards/atelier65_f446_1k_backlight"
cp -R FIRMWARE/atelier65_f446_1k_backlight/. "$QMK_HOME/keyboards/atelier65_f446_1k_backlight/"
(
    cd "$QMK_HOME" || exit 1
    qmk lint --strict -kb atelier65_f446_1k_backlight -km default &&
    make -j4 atelier65_f446_1k_backlight:default DFU_SUFFIX_ARGS=
)
python3 FIRMWARE/verify_build.py --elf "$QMK_HOME/.build/atelier65_f446_1k_backlight_default.elf"
```

独立清理构建目录后重新编译，两次 BIN 和 ELF 逐字节相同。验收程序对照 BIN 与 ELF 中的全部 Flash 装载字节，检查 70 条 GPIO、默认两层的键码及 USB 描述符，再执行发布镜像的 Cortex-M 指令。回放在同一次长按 Fn 3.5 秒后逐键核对 F1–F12、重叠按住 F1 与 F2，以及松开 Fn 后的整排基础键。程序通过 Raw HID 改写 Fn+2、空格前缀、J 与第 4 层的一个键，仅保存模拟的 Flash，清空 RAM 后冷启动。它逐帧检查 F8、空格、左方向键、前缀松开后的基础键，并核验恢复出厂、主机单独解锁被拒与 Esc 加右方向键的物理解锁。[固件校验程序](verify_build.py) · [Vial 及持久化回放](verify_vial.py)

SWD 工装使用 TP1（3V3 电平参考）、TP2（GND）、TP3（SWDIO）、TP4（SWCLK）、TP5（NRST）。正常启动 BOOT0 保持低。使用片内 USB DFU 时，经 TP6 在复位采样前拉高 BOOT0，刷写后恢复低并复位。首件需记录 SWD 读回、插头正反向枚举、70 键、主机 Caps Lock、自定义普通键及临时层在断电后的保持和恢复。对外量产须取得可使用的 USB VID 和 PID 分配，再以生产身份重建并实测。[ST 引导程序 AN2606](https://www.st.com/resource/en/application_note/an2606-stm32-microcontroller-system-memory-boot-mode-stmicroelectronics.pdf) · [USB 身份及引脚生成器](generate_keyboard.py)
