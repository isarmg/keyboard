# PCB＋贴装 · 两套首件审核完整包

| 版本 | 当前完整包 | 每板贴装 |
| --- | --- | --- |
| 70 键完整版 | [Atelier65-70-key-FIRST-ARTICLE-REVIEW.zip](Atelier65-70-key-FIRST-ARTICLE-REVIEW.zip) | 顶面 244 个常规贴装位号＋需要专项审核的 J1 |
| 4×4 试样 | [Atelier65-4x4-FIRST-ARTICLE-REVIEW.zip](Atelier65-4x4-FIRST-ARTICLE-REVIEW.zip) | 顶面 86 个常规贴装位号＋需要专项审核的 J1 |

4×4 当前包已同步 U5、D221、D222 移位及制造文件；外壳、70 键包和两版固件不变。见[三处移位与复核](../../Atelier65-4x4/Verification/CURRENT-POSITION-REVIEW.md)。

两版均为四层普通 FR‑4、0.80 mm、ENIG。每一包独立包含 PCB Gerber/钻孔、BOM、CPL、锡膏、KiCad 工程、固件源码、核验记录和装配参考 STEP。**不能将两版混用，也不能把外层总包直接当成 Gerber 上传。** 用内层单独的 Gerber/钻孔 ZIP 做制板审核。凯华轴用户自购，不是代贴件；`.bin` 已单独构建并放在 [刷写固件与说明](Firmware/README.md)，两个外层 ZIP 仍保留源码。

## 厂家确认后才开工

本包不是生产放行。两版 J1 的报审项目包括两个 Ø0.52±0.02 mm 成品定位 PTH、0.12 mm 铜环、局部板厚 0.80±0.05 mm、四个成品镀槽目标 ±0.05 mm；这些条件不能用嘉立创的默认公差直接替代。J1 料号为宇文发 PTCFW‑H22A‑132（立创 C55338454），半沉板座与穿孔钢脚需独立核查模板、夹持和贴装角度。BOM 严禁默认换料，工厂要核对料号和库存；CPL 是 KiCad 原坐标，厂方须确认角度。14.2 mm 背板主槽保留，已补 2 号脚侧向圆弧避让；真实焊点仍须试装量测。

此前清理两版布线，见[逐层检查与 CAM 回读](../../progress/verification/g0b1-current/routing-cleanup/README.md)。器件位置和板框未动，仍沿用[已核验的装配几何](../../progress/verification/g0b1-current/assembly-fit/README.md)。完整包内有逐项校验清单。复核包与 Git 中现行 KiCad、固件源码是否一致：

```sh
python3 FAB/first_articles.py verify
```

源文件几何/模型核对见 [联合验证报告](../../progress/verification/g0b1-current/README.md)。旧测试和工程归档只留在[历史提交](https://github.com/isarmg/keyboard/tree/bfe96be34ecd8341a91221527664bc1074dc2831/progress)，不得用于当前制板或贴装。

4×4 随后更新为[矩阵主干重布版](../../progress/verification/g0b1-current/4x4-matrix-reroute/README.md)；70 键包保持原版。

4×4 最新为[完整版 USB‑C 入口复用版](../../progress/verification/g0b1-current/4x4-usb-template/README.md)；应使用同包更新后的 Gerber、钻孔及 CPL。

两版随后更新了[轴孔、锡膏净距及分层](../../progress/verification/g0b1-current/solder-and-layer-review/README.md)。贴装位置、板框和 USB‑C 槽不变。

当前版本基于用户手改，详见[两版最新线宽、过孔与分层复查](../../progress/verification/g0b1-current/manual-routing-review/README.md)。

最新内层轴孔避空和整段线宽核验见[圆形避空复查](../../progress/verification/g0b1-current/round-hole-clearance/README.md)。

70 键完整版外层已改为[三个独立圆形避空](../../progress/verification/g0b1-current/full-board-circular-clearance/README.md)，4×4 包不变。

两版最新供电线宽和未统一之处见[供电线宽逐网复核](../../progress/verification/g0b1-current/power-width-review/README.md)。

最新供电改路和各网线宽见[供电改路复核](../../progress/verification/g0b1-current/power-reroute/README.md)。

4×4 顶层背光两侧改线见[复核记录](../../progress/verification/g0b1-current/4x4-backlight-side-reroute/README.md)。70 键审核包不变。

70 键完整版移除指定右侧 GND 过孔，见[核查记录](../../progress/verification/g0b1-current/right-ground-via/README.md)。4×4 包不变。


4×4 完整包已按新版重新生成；验收记录见 [4×4 重设计](../../Atelier65-4x4/Verification/4x4-Redesign.md)。70 键包不变。

4×4 首件包现采用四层同尺寸圆形避空，走线、贴装坐标及钻孔不变。70 键包不变。

4×4 当前版含 USB 入口阻尼和持续短路锁断；70 键包未变。[电气及核验](../../Atelier65-4x4/Verification/USB-Short-Protection.md)。

4×4 现已移除 U902、恢复受保护 VBUS 直接使能，并同步更新上壳 STEP、PCB、Gerber、钻孔、贴装与钢网。[本次复核](../../Atelier65-4x4/Verification/Direct-Enable.md)。70 键首件包与两版固件不变。

70 键首件包已同步 U5、D214、D221、D222、D257 的位置和相关制造资料，上壳、背板、固件及 4×4 版本不变。见 [五处移位与复核](../../PCB/Verification/CURRENT-POSITION-REVIEW.md)。
