# Atelier65 70 键 · 当前源码

| 目录 | 内容 |
|---|---|
| `MECHANICAL` | 7.00 mm 上壳、背板、整机建模和校验源码 |
| `PCB` | 完整 KiCad 工程、封装库、器件模型和 PCB 校验 |
| `FIRMWARE` | 70 键固件源文件、布局生成和构建验证 |
| `LAYOUT` | 绘制布局所需的原始 SVG 和键帽定义 |
| `FAB` | PCB 制造、采购、贴装和 USB-C 钢网工具 |
| `Windows` | Windows 配置器的 Go、HTML、JS 和测试源码 |

从此目录运行 `python -m MECHANICAL.build --housing-only --output build/mechanical` 可重建两个 STP。
这一套保留两侧卡扣槽、7.00 mm 外形、USB-C 单槽和单平面背板。
制造流程和固件、配置器依赖见各目录说明。历史试验、可执行程序和旧 STP 不放入此源码包。

[12 键样板](Atelier65-USB13/README.md)独立出包：三行四列，全 1U。两个版本分别交付源文件，不以数字验证替代工厂首件验收。

保留当前 PCB 对应的制板/贴装压缩包和固件 BIN，用于制造和回归测试；没有重新编译固件。配套工具的版本与构建方法见 `FIRMWARE/README.md` 与 `Windows/BUILD.md`。
