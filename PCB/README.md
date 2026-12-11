# Atelier65 70 键 · G0B1 KiCad 工程

用 KiCad 10 打开 [Atelier65-G0B1-70key.kicad_pro](Atelier65-G0B1-70key.kicad_pro)。板框 260.65 × 89.25 mm；0.80 mm 普通四层。70 键逐键二极管，5 行×15 列 COL2ROW；[矩阵及机械孔位表](key-pin-map.csv)由当前 PCB 和固件配置对应生成。

源自 [47bfa5f 的完整版设计](https://github.com/isarmg/keyboard/commit/47bfa5f40b1f5bae6ffefcf54b893ffa331db1fe)。不得使用旧 F446 固件或制板文件。

本轮重排主控附近 24 段、键区 28 段连续走线，整板线段数 2,419 → 2,371。保留线宽、钻孔、器件、板框及 USB 差分走线；In1 接地铜和沿 USB 走线的 3,387 个参考地采样点无变化。KiCad DRC 无错误、无未连、无原理图差异，保留原有 207 条警告；四层 Gerber、钻孔及 IPC-D-356 独立回读覆盖 178 个网络，未发现开路或短路。此更新仅为工程源码，尚未完成实板验证，不作生产放行。
