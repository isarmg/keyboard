# USB13 Windows 配置器

[下载 x64 便携程序](Atelier65-USB13-Configurator.exe)。接上刷有本版 [USB13 Vial 固件](../FIRMWARE/README.md) 的键盘，双击运行，在 Edge 或 Chrome 窗口中点 **连接键盘** 并选择 USB13。界面与键码均内置，不需要联网。未连接时可预览，不能写入。

| 后排 | Tab | Win | Shift | Fn | Caps |
| --- | --- | --- | --- | --- | --- |
| 中排 | V | Esc | Enter | 1 | C |
| 前排 | 3U 空格左端 | Space 主轴 | 3U 空格右端 | Del | Backspace |

前排的 3U 空格在界面上是一颗宽键，左右支撑不是可改键位。出厂 **Fn + V** 开关背光；没有预设 F1–F12 组合。

- **单键**：选择实体键和输出，点 **写入键盘**。程序会再读一次核对。
- **Fn 组合**：在“按住”里选 Fn，例如将 **Fn + 1** 改成 F1，单按 1 仍输入数字 1。也可选 Space 作为自定义前缀：单点仍为空格，按住时临时切层。
- **恢复出厂键位**：确认后恢复四层。若另一个 Vial 工具提示进行物理解锁，请按其提示同时按住 **Esc + Backspace**。

本版只识别 USB13，不接受 70 键主板或旧的非 Vial 固件。实际 Windows USB 设备的枚举、写入及断电持久化留给首件检查。

## 从源码构建

Go 1.27.5、Python 3 和 Node.js。在本目录执行：

```sh
node --test protocol.test.mjs
python verify_launcher.py
```

构建脚本运行本机 HTTP 测试和 Windows 目标静态检查，两次构建比对后保存 EXE，并在 [verification.json](verification.json) 记录校验值。启动器只使用 Go 标准库。

[界面预览](configurator.png) · [浏览器与 ARM 固件联测记录](ui-check.json)。从完整仓库在本目录运行 `python test_ui.py --browser <Chromium路径>` 可复测；测试使用 Python Playwright 和 Unicorn，通过模拟的 WebHID 接口运行随附 ELF/BIN。
