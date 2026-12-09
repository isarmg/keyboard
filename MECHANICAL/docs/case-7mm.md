# Atelier65 7.00 mm 机壳评审版

从仓库根目录运行，使用与原机械工具相同的 Python、CadQuery 和 KiCad Python 环境：

```sh
python -m MECHANICAL.build --housing-only --output build/case-7mm
```

输出上壳、背板 STP 和尺寸记录。整机装配、PCB、固件和制造工具仍由现有入口生成。

- 上壳保留 14.20 mm 轴孔及两侧 0.50 mm 卡扣槽。
- USB-C 原外孔保留；内侧居中深槽留 2.00 mm 外壁。
- 背板外圈与内侧同一平面，配合面 Z=1.80 mm，保留 70 个避让槽。
- `model/case7.py` 管理加工几何，`model/base-pockets-7mm.csv` 存放背板避让槽中心。

这份模型用于评审。螺钉长度、螺纹及装配公差需在打样前确认。
