# Atelier65 · 70 键直焊键盘

268 × 97 mm，70 个独立 GPIO，0.80 mm 四层主板，USB 2.0，1 kHz 键盘轮询。70 枚 1u 键帽沿用 iOS G4 圆角外形、垂直侧壁和 19 mm 轴距。

**底排从左到右**为 Ctrl、Fn、Win、Alt、空格、PgUp、PgDn、Home、End、右 Alt、右 Ctrl、←、↓、→。新空格位于 PCB X=88 mm，原空格中心 X=107 mm 改作 PgUp，X=126 mm 为 PgDn。三处均使用相同的直焊轴、轴孔和单颗背光，底板在这一区域为连续平面。[正面布局](LAYOUT/Atelier65-Grid190-70-Front.svg) · [底排实物模型剖面](MECHANICAL/review/Atelier65-bottom-row.png)

## Windows 改键与 Fn 组合

按住 Fn 时，顶排的 **1、2、3、4、5、6、7、8、9、0、-、=** 依次输出 **F1 至 F12**。松开 Fn 后立即恢复数字和符号。在中文工具里选择按住的键、随后按的键和输出，即可修改对应关系。也可以保留空格的单点功能，将“按住空格 + J”设为左方向键。配置保存在键盘内。[下载 Windows 工具](Windows/Atelier65-Configurator.exe) · [操作说明](Windows/README.md) · [配套固件](FIRMWARE/README.md)

## 首件文件

[下载完整首件包](FAB/Atelier65-first-article.zip) · [首件工单](FAB/first-article.md)

| 工序 | 文件 |
| --- | --- |
| 制板、四层铜和钻孔 | [制板包](FAB/Atelier65-PCB-fabrication.zip) · [制造核对](FAB/release-check.json) |
| 贴装、采购、直焊 | [贴装包](FAB/Atelier65-PCB-assembly.zip) · [采购清单](FAB/sources/purchasing.csv) |
| 电路检查与调试 | [原生 KiCad 工程](PCB/Atelier65-F446-1k.kicad_pro) · [四页原理图](PCB/Atelier65-schematic.pdf) · [轴位到 MCU 引脚](PCB/key-pin-map.csv) |
| CNC 机壳 | [上壳 STEP](MECHANICAL/STP/ATELIER65_UPPER.stp) · [底壳 STEP](MECHANICAL/STP/ATELIER65_BASE.stp) · [加工检验图](MECHANICAL/review/Atelier65-case-machining.pdf) |
| 键帽和装配 | [1u 键帽 STEP](MECHANICAL/review/Atelier65-keycap-1u.step) · [整机 STEP](MECHANICAL/review/Atelier65-Assembly.step) · [键帽打样说明](MECHANICAL/KEYCAPS.md) |

![根据整机 STEP 生成的侧面彩色剖视](MECHANICAL/review/Atelier65-side-cutaway.png)

## 机壳和减薄余量

现行壳体厚 **7.70 mm**，含键帽名义总高 **16.00 mm**。上壳按裸 USB-C 母座金属轮廓开孔，口面与后壁齐平，两个根部耳焊在主板上。底板后缘齐直，接口两侧 PCB 各留 0.50 mm。主控区使用一个 33.20 × 33.20 mm 的 R5 铣槽。各轴孔四角 R1.00，卡扣肩为 R0.50。[USB 装配剖面](MECHANICAL/review/Atelier65-USB-port-section.png) · [主控区实体剖面](MECHANICAL/review/Atelier65-controller-pocket.png) · [机壳尺寸](MECHANICAL/CASE.md)

原 3u 钢丝槽已经取消。下一件减薄样壳建议评估 **7.30 mm**。按最长轴柱、最长裸焊脚和最大 USB 外形计算，至平底分别余 0.20、0.40、0.195 mm。须把实际锡峰、板翘和螺钉沉入量计入公差。更薄方案需要给柱、焊脚和 USB 壳局部避让。[各候选厚度及螺钉计算](MECHANICAL/THICKNESS.md)

样机 USB 标识为 `FEED:676D`。工程验收覆盖原生电路、生产 CAM 和整机实体；轴体及键帽配合、USB 插拔强度、供电电流和真实 Windows 主机需用首件记录。[进度与检验记录](TASK_PROGRESS.md)
