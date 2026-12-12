# 4×4 工程验证更新（未放行）

> 以下为本轮装配修订前的工程记录。当前文件、更新后的 CAM 和模型结果见[装配修订复核](../../progress/verification/g0b1-current/assembly-fit/README.md)。
- 主电源及 USB 走线按试样几何核验，不照搬 70 键版。调整 C8 方向和局部连线、将两处盘中/贴近焊膏的过孔移至开窗外；没有改变原理图、键轴、板框、USB 接口位置或差分路径。矩阵线全部统一 0.15 mm，3V3 最窄段已增至 0.18 mm，3V3_A 统一 0.18 mm，LED_5V_SW 最窄 0.25 mm；电源主干和支路的合理宽度差异保留。
- KiCad 10.0.8：0 条 DRC 错误、0 未连接、0 原理图差异、0 ERC 违规；去除悬空段与一处冗余过孔后，剩 100 条原有装配外框/丝印警告，不再报走线或过孔悬空。
- 四层 Gerber + Excellon 与 IPC-D-356A 几何回读：480 个站点、58 个命名网络，0 开/短。USB 参考地对原版 6641 个样点逐点相同，覆盖 6127 点，不是阻抗或眼图实测。
- 两个原焊膏重叠已消除。新孔到同面同时暴露的焊膏包络几何余量：U3 地孔约 0.120 mm、C22 3V3 孔约 0.265 mm。全板标称零正面积重叠，但其余位置的最小间隙仅约 0.027 mm，不代表已覆盖制造偏差。
- C8 静态包络扫描见 Verification/C8-case-sweep.json；其他壳体、接口和背板校验仍属基线工程记录。组件带公差和实物插装未验证。
- 已核对 16 键矩阵和布局源文件，并用理想开关与二极管的电气连接模型穷举 65,536 种按键状态（不含延迟、抖动或噪声）；固件、原理图及其引脚均未改。未重新执行实机或 USB 信号完整性仿真。
- 旧轮次 PCB SHA-256 `7f52e6ed8b5968f62a5a6b15418ca1e9c8e96add32a7d145e8816acf0cf134b0`。CAM 文件用于评审，不可下单。USB 定位孔铜环、公差、贴片夹持及背板焊点侧壁限制仍未放行。

当前试样见 [两版布线复核](../../progress/verification/g0b1-current/routing-cleanup/README.md)和 [首件完整包](../../FAB/First-Article/README.md)。

最新 4×4 PCB SHA-256：`d22326e2f562a59215f971f691ae4e442fcd0f2c045806f59763bc1d683a62df`。矩阵主干已重新布线，前序报告仅作为历史记录；装配几何没有改动。

本轮 4×4 源 PCB SHA-256：`97d6dace2fe1865fce4aaee9fc7f38cf497c389facf06400e1a8936ec9b3a03b`。USB‑C 入口按完整版复用，图纸及贴装坐标已更新。

最新 PCB SHA-256：`6afa0dccc9cca4a7fc90ee9208adfd6fed0d33d335eb0350e3458fa2c5f99886`，见[轴孔、锡膏及分层复查](../../progress/verification/g0b1-current/solder-and-layer-review/README.md)。
