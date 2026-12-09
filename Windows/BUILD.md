# 构建 Windows 便携启动器

在本目录运行 Python 3 和 Go 1.27.5。脚本使用 Go 标准库，把当前 `web/` 全部资源编入 Windows x64 的图形应用。构建可以在 Windows 或 Linux 上完成，依赖包下载已关闭。

```sh
python verify_launcher.py
```

生成的 `Atelier65-Configurator.exe` 可单独复制。脚本运行本机 HTTP 测试和 Windows 目标静态检查，将两个输出路径的编译结果逐字节比较，再读取 PE 头核对 x64、PE32+ 和 GUI 子系统。源代码、网页资源及 EXE 的 SHA-256 写入 [verification.json](verification.json)。

启动器优先打开已安装的 Edge，其次使用 Chrome。每次运行使用独立临时浏览器配置，Windows 的 Job Object 管理本次启动的浏览器进程。点页面退出按钮或关闭配置窗口后，启动器关闭本地服务并清理临时配置。浏览器的设备授权需在每次启动时重新选择。Windows 实机上的设备枚举、授权、按键改写及退出后进程、临时目录的清理见[使用说明](README.md)。
