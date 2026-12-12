# Atelier65 4×4 G0B1 · 首件工程审核资料（未放行）

没有提交厂家、未下单、未做实物装配。本工程现统一以 Atelier65-4x4 命名；该板为 G0B1，不得复用旧 F446 制造文件或固件。

本版 CPL 已同步 U5、D221、D222，仍为 86 个常规贴装位号＋J1。见[当前空间净空及 CAM 复核](../Verification/CURRENT-POSITION-REVIEW.md)。

## 工程核对资料

- 此目录不含可下单的 Gerber/钻孔文件。现行制板、BOM 和贴装坐标见[完整试样包](../../FAB/First-Article/README.md)；上一轮工程回读文件见 [仅评审包（历史）](https://github.com/isarmg/keyboard/blob/bfe96be34ecd8341a91221527664bc1074dc2831/Atelier65-4x4/Verification/Engineering-review-NOT-ORDERABLE.zip)。数字回读的工程尺寸：单一闭合外形 **70.94 × 70.20 mm**，普通四层 **0.80 mm FR‑4**，ENIG；KiCad 名义层间介质 0.10/0.48/0.10 mm、铜厚 35/15/15/35 µm。工厂默认叠层及实测阻抗未确认。PTH、NPTH 分离，两份钻孔均为 mm 绝对坐标。
- 试样上壳 SW20 卡扣槽已转 90°，背板保留 14.2×14.2 mm、R1 主槽并局部避让。不要将旧 F446 整机 STEP 当作新版器件就位证据。
- 元器件逐位号与当前 PCB/原理图核对：STM32G0B1CEU6、16 颗 1PS79SB30-Q，R5 是 **6.8 kΩ**（旧 4.7 kΩ 采购行不能沿用）。无外部晶振或 VCAP。料号是设计身份，不代表有库存。
- CPL 为 KiCad 原生中心、Y 向上及原生角度，**87 行含特殊 J1**。J1 几何原点不是吸嘴中心，须以实物确认吸取、夹持、焊壳脚工序或手工装配。8 个 TP、4 个 M2 孔不贴装；16 个凯华轴用户自备后焊。不得直接沿用工厂库的归零旋转，核对 U1 1 脚、逐键二极管阴极及 USB 连接器实物槽位。

## 不放行的原因

1. **USB‑C 特殊工艺。** J1 两个导向 PTH 为孔 Ø0.52、铜盘 Ø0.76，即单边铜环 **0.12 mm**；后壳脚 **0.55×1.90 mm、0.175 mm** 铜环，前壳脚 **0.50×1.55 mm、0.180 mm** 铜环。嘉立创多层 1 oz 插件孔铜环建议 ≥0.20、公开极限 0.15 mm；两导向孔低于极限，四壳脚高于极限但低于建议值。不能视作普通过孔或无验证改 NPTH。常规 PTH 直径公差 +0.13/−0.08 意味着 Ø0.52 可能为 **0.44～0.65 mm**，不保证项目要求 **0.50～0.54 mm**。圆形压接孔公开选项从 Ø0.55 起且公差 ±0.05，不覆盖所需 ±0.02。四槽孔名义尺寸在加工下限之上，但不代表可保证项目 ±0.05。0.8 mm 普通板厚公差 ±0.10（0.7～0.9），接口局部目标 ±0.05（0.75～0.85）。请工厂确认，或用同批原件、孔规、量厚和插装首件筛选。
2. **背板与轴。** 现版 Ø3.90 mm 局部圆弧修补，对 Ø3.40 mm 焊点包络有 0.25 mm 名义侧向净空。上壳 SW20 卡扣与 PCB 方向吻合。实物仍要验收。
3. **贴片开窗与夹持。** 全板焊膏/过孔复核见 [fabrication-checks.json](../Verification/fabrication-checks.json)；两处既有焊膏重叠已处理；其他位置仍须核对制造公差，不按无填孔默认直接放行。QFN 5.60×5.60 mm 裸露焊盘采用分窗。标准 SMT 名义下限 70×70 mm，短边仅多 0.20 mm，且靠边有器件；尺寸够不等于可夹持，工艺边由贴片方确认，不擅改板框。
4. **实物检查。** 裸板开短路，J1 六孔同轴试插、两种插向枚举、SWD、4×4 单键/组合键、背光电流，再试装、插拔和检查四颗 M2。以上均未实测。

资料：[嘉立创大陆工艺能力](https://www.jlc.com/portal/vtechnology.html)、[嘉立创制造工艺要求](https://www.jlc.com/portal/1/serviceGuide)、[嘉立创贴片标准尺寸](https://www.jlc.com/portal/server_guide_26.html)、[YWF 原厂图纸](https://www.szywf.com.cn/digikey-lib/drawing/PTCFW-H22A-132.pdf)、[立创商城 C55338454](https://item.szlcsc.com/59268379.html)、[ST STM32G0B1 数据手册](https://www.st.com/resource/en/datasheet/stm32g0b1ce.pdf)、[Nexperia 1PS79SB30-Q](https://www.nexperia.com/product/1PS79SB30-Q)、[YAGEO RC0402FR-076K8L](https://yageogroup.com/component-documentation/download/specsheet/RC0402FR-076K8L)。

## 早期布线数字校验（历史，非实物试验）
- 主电源及 USB 走线按试样几何核验，不照搬 70 键版。调整 C8 方向和局部连线、将两处盘中/贴近焊膏的过孔移至开窗外；没有改变原理图、键轴、板框、USB 接口位置或差分路径。矩阵线全部统一 0.15 mm，3V3 最窄段已增至 0.18 mm，3V3_A 统一 0.18 mm，LED_5V_SW 最窄 0.25 mm；电源主干和支路的合理宽度差异保留。
- KiCad 10.0.8：0 条 DRC 错误、0 未连接、0 原理图差异、0 ERC 违规；去除悬空段与一处冗余过孔后，剩 110 条既有装配外框/丝印警告，不再报走线或过孔悬空。
- 四层 Gerber + Excellon 与 IPC-D-356A 几何回读：391 个站点、94 个网络，0 开/短。并非 USB 阻抗或眼图实测。
- 两个原焊膏重叠已消除。新孔到同面同时暴露的焊膏包络几何余量：U3 地孔约 0.120 mm、C22 3V3 孔约 0.265 mm。全板标称零正面积重叠，但其余位置的最小间隙仅约 0.027 mm，不代表已覆盖制造偏差。
- C8 静态包络扫描见 ../Verification/C8-case-sweep.json；其他壳体、接口和背板校验仍属基线工程记录。组件带公差和实物插装未验证。
- 已核对 16 键矩阵和布局源文件，并用理想开关与二极管的电气连接模型穷举 65,536 种按键状态（不含延迟、抖动或噪声）；固件、原理图及其引脚均未改。未重新执行实机或 USB 信号完整性仿真。
- 现行装配与最新制板指纹见 [装配验证](../../progress/verification/g0b1-current/assembly-fit/README.md)。CAM 文件只供工程评审。

当前 BOM / CPL 已更新 R901 并加入 U901/C901/R902。U901 必须使用 -1 锁断型号；确认 WSON 焊盘和贴装角度。[核验](../Verification/USB-Short-Protection.md)。

本版移除 U902，恢复受保护的 5 V 直接使能 U3，配套上壳取消专用槽。[本次改版复核](../Verification/Direct-Enable.md)。
