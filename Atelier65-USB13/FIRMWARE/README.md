# USB12 固件

USB12 使用与本目录源码一致的 [专用 BIN](Atelier65-USB13.bin)，不要刷 70 键主板固件。它识别 12 路直连开关，空格对应 SW18。

- 按住 **Fn + V** 切换 12 颗白色背光；上电和 USB 挂起时熄灭。琥珀色 Caps 指示灯由主机单独控制。
- 有四层可编程键位。原 Fn 是临时层；空格等普通键可设成点按原键、按住切层。使用 [USB12 Windows 配置器](../Windows/README.md) 或 Vial。Vial 要求物理解锁时，同时按住 **Esc + Backspace** 约 5 秒。
- USB 原型标识为 `FEED:677D`，bcdDevice `0x0030`；Vial 6，UID 线上字节为 `6e 7d 5c 23 a1 12 9b 42`。此 VID/PID 供原型使用。
- Boot 键盘 IN `0x81`，Raw HID IN/OUT `0x82/0x02`，NKRO 共享 IN `0x83`（报告 ID 6），均声明 1 ms 中断轮询。按键的实际延迟需用样机测量。

## 首次烧录

用 SWD 将 BIN 写入 `0x08000000` 并读回校验。TP8 接调试器 VTref（板上 3V3），TP9 接 GND，TP3 为 SWDIO，TP4 为 SWCLK，TP5 为 NRST。正常启动时 BOOT0 保持低。新板 R7（10 kΩ）将 PB2/BOOT1 下拉。尝试片内 ROM DFU 时，在复位采样前经 TP6 拉高 BOOT0，刷毕释放并复位。ROM 枚举和下载仍需首件实测。

键位保存在内部 Flash 扇区 1（`0x08004000–0x08007fff`）；首次烧录镜像将这 16 KiB 填为 `0xff`。单纯断电不影响键位，全片擦除或重刷整份 BIN 前先备份。

## 从源码复核

核验需要与同版源码配套的 BIN 和 ELF。依赖为 Python 的 QMK CLI、上游 requirements、Unicorn 2.1.4、GNU Make 4.4.1、[xPack Arm GNU 15.2.1-1.1](https://github.com/xpack-dev-tools/arm-none-eabi-gcc-xpack/releases/tag/v15.2.1-1.1)。使用主板同一 [Vial-QMK 提交](https://github.com/vial-kb/vial-qmk/tree/dd43959ae5c08d8a28d38a1acf7b04e86b14a344)，设 `QMK_HOME` 指向该检出，并将上述工具放入 PATH。在本仓库根目录执行：

```sh
test "$(git -C "$QMK_HOME" rev-parse HEAD)" = dd43959ae5c08d8a28d38a1acf7b04e86b14a344
git -C "$QMK_HOME" submodule update --init lib/chibios lib/chibios-contrib lib/lufa lib/printf
cp -R Atelier65-USB13/FIRMWARE/atelier65_usb13 "$QMK_HOME/keyboards/"
(cd "$QMK_HOME" && qmk lint --strict -kb atelier65_usb13 -km default && \
 make -j4 SKIP_GIT=yes BUILD_DIR=.build-usb13 atelier65_usb13:default DFU_SUFFIX_ARGS=)
python3 Atelier65-USB13/FIRMWARE/verify_usb13.py
cmp "$QMK_HOME/.build-usb13/atelier65_usb13_default.bin" Atelier65-USB13/FIRMWARE/Atelier65-USB13.bin
```

核验程序从 ELF 重构 BIN，逐个比对 PCB 的 12 路 GPIO、出厂键码和描述符，再在模拟 Cortex-M 上逐帧验证 7 个普通键同时按下、逐一释放，以及按键、改键、冷启动、恢复出厂、灯控与挂起流程。正式发布前应进行独立双构建，核对两次生成的 BIN、ELF 逐字节一致。[实物首件表](../FAB/YWF-first-article.md)另记录两向枚举、12 键、NKRO、Caps、挂起电流与断电后恢复。
