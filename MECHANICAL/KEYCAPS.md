# 键帽与 3u 空格键首件

本板有 67 个 1u 和一个 3u 空格键（SW61）。定制帽的下裙是加工基准 Z=0，坐标原点在中心轴线上。以下两个 STEP 各含一个闭合实体，可分别用于制作尺寸样件。两款帽的连接柱都是向下开口的十字母座。[1u 键帽 STEP](review/Atelier65-keycap-1u.step) · [3u 键帽 STEP](review/Atelier65-keycap-3u.step) · [68 键布局](../FIRMWARE/layout-reference.json)

| 尺寸（mm） | 1u | 3u |
| --- | ---: | ---: |
| 下裙宽 × 深 | 17.00 × 17.00 | 55.00 × 17.00 |
| 帽总高 | 3.75 | 3.75 |
| 座中心 X，相对中心轴 | 0 | −19.05、0、+19.05 |
| 母座外径 | 5.20 | 5.20 |
| 十字孔两向外跨 × 臂宽 | 4.08 × 1.36 | 4.08 × 1.36 |

## 帽轴配合与按压

凯华 CPG1353S01D01-07 的原厂图 KHA-PG1353S-001 第 1 页右侧轴测图显示，活动护圈内是**向上凸出的公十字**。两向外跨标称 4.00 ±0.05，臂宽 1.30 ±0.03。总行程 2.80 ±0.25，工作点 1.30 ±0.30。图上未给出中心十字的完整侧剖、注塑保持筋及其公差。[凯华原厂图与规格书](https://p.globalsources.com/IMAGES/PDT/SPEC/713/K1220306713.pdf?ver=6093997872)

两个 STEP 的 4.08 × 1.36 是**滑配尺寸样件**。名义单边最近间隙 0.030。厂商确定帽料、成型收缩和模具工艺后，须用当批开关与帽样确定保持筋或有效过盈、压装与拔出力的上下限。用推拉力计沿轴线记录压入力和拔出力，确认多次拆装后帽座保持、护圈回弹及十字根部完好，再冻结投产孔型。凯华规格书的轴柄破坏拉力属于轴体强度测试，不能作为键帽拔出力标准。

从帽 STEP 回读实体，沿最坏 3.05 mm 行程测得 1u、3u 帽裙距定位板面均至少 0.40。相对固定轴壳的全行程保守净距分别为 0.0553、0.1023。计算用 32 个等长区间的两端测距，减半个采样步长覆盖区间内的竖直位移。轴壳内部未标尺寸处采用标称包络。实体行程验证不包含装配保持力、偏心按压和卫星轴。运行 `python -m MECHANICAL.keycaps` 可导出键帽并生成行程记录。[行程与 STEP 哈希](review/keycap-motion.json) · [模型源](model/components.py)

## 3u 平衡器采购接口

SW61 轴心的机壳坐标为 (107.00, 12.00)。左右导向中心为 (87.95, 12.00)、(126.05, 12.00)，横跨 38.10。原生 PCB 外缘有两个 7.50 宽的开口，从 KiCad Y=94.40 延伸到 Y=80.20，封闭端内角 R0.90。两个开口的中心都没有安装螺钉用孔。上壳各有一段厚 1.20 的 T 形导向，主体 6.00 × 12.50、短端键口 1.70 × 1.10；每处的上下入口是不同标高的轮廓。发询价时须同时给供方板框、上壳、底壳和 3u 键帽 STEP。[上壳实测截面](review/Atelier65-stabilizer-window.png) · [机加工图](review/Atelier65-case-machining.pdf) · [原生主板](../PCB/Atelier65-F446-1k.kicad_pcb)

| 一手资料 | 已能用于采购判断的信息 |
| --- | --- |
| Signature Plastics DSA 3u，白色 WAN，SKU SPS2894S | 厂家写明两个外柱距中心各 0.750 英寸，等于 19.05 mm。可作为三柱间距样品。资料未证明其裙边高度、十字座和本项目 3.05 mm 行程的配合。[制造商产品页](https://spkeyboards.com/products/sp-dsa-3-space?variant=46668397871382) |
| Chosfox Cross-Core Low-Profile Stabilizers | 供方的低矮十字滑块有实物图，套件提供 2u 与 6.25u 规格。其 3u 钢丝和与本项目 T 孔匹配的滑块尚无确认料号。[供方产品及实物图](https://chosfox.com/products/chosfox-cross-core-satellite-switch-for-low-profile-keyboards) |
| Chosfox 销售的 Kailh 1350 系列，1 × 3U | 同一料页注明仅适用于 Choc V1。须区分该系列和十字芯低矮系列。现有资料没有证明该套件能用在本板。[供方规格及安装件详图](https://chosfox.com/products/kailh-1350-choc-switch-6-25u-stabilizer-set) |
| Keebio Kailh Choc V2 Stabilizers，销售 SKU DXC、DXC-5 | 商品列明支持 Choc V2、Gateron KS-33，采用定位板安装，并要求 PCB 开槽。可订一套作端座样件。单套与五套是包装数量，页面未列 3u 钢丝料号或 1.20 mm 卡口容差。[商品和开槽资料入口](https://keeb.io/products/kailh-choc-v2-stabilizers) |
| Gateron Low Profile Plate Mounted Stabilizer，黑色 | 原厂两张 Rev.2 机构图给出的滑块中心距分别为 2u 的 24.00 ±0.15 和 6.25u 的 100.00 ±0.15。两图均标注钢丝标称 Ø1.00、侧视图安装位置 1.20、导向部标称长 12.40 和端座宽 5.85。黑款商品选项为 2u、6.25u 和 60% 套装。可用黑款 2u 样件核对端座、钢丝折弯及卡口，再请原厂确认 38.10 跨距的配套料号、公差及板厚范围。[原厂商品页](https://www.gateron.com/products/gateron-low-profile-plate-mounted-stabilizer) · [2u 原厂图](https://ueeshop.ly200-cdn.com/u_file/UPAW/UPAW819/2408/08/photo/GATERON-LowProfile-Plate-Mounted-Stabilizer-keyboard-switch-black1.webp) · [6.25u 原厂图](https://ueeshop.ly200-cdn.com/u_file/UPAW/UPAW819/2408/08/photo/GATERON-LowProfile-Plate-Mounted-Stabilizer-keyboard-switch-black3.webp) |

Keebio 商品链接的定位板生成器将 3u 两端设在 ±19.05。其 Choc V2 端窗由 5.95 × 7.95 和 4.55 × 6.25 两个矩形并合而成，相对轴心的 Y 偏移分别为 −0.3441、−6.7559。两端之间另有宽 1.40、Y 偏移 −8.2809 的钢丝避让通道。1.40 指开槽宽度。采用该方案需要修改本版上壳 T 形孔，并重新对照 PCB 缺口、钢丝运动空间和 1.20 承靠厚度。采购单须写明批准的端座、钢丝料号和装配图修订版。[生成器的间距规则](https://github.com/keebio/kb-plategen/blob/9b315dd5e9810d3e1e5434f92c46053bb8b2f38a/src/maker_models/StabilizerCutout.ts#L46-L65) · [端窗与通道尺寸](https://github.com/keebio/kb-plategen/blob/9b315dd5e9810d3e1e5434f92c46053bb8b2f38a/src/maker_models/StabilizerCutout.ts#L177-L196)

**整机首件仍缺已批准的 3u 钢丝与左右滑块。** 供方需提交配套料号与图纸，标出 38.10 mm 轴距及公差、滑块帽端十字尺寸、上下极限位置、板厚适配范围、外壳卡舌、钢丝线径和两端折弯尺寸。将图纸或实测 STEP 与上述两个实际缺口、两处 T 孔及底壳钢丝槽叠合。钢丝中心距、长度与端部弯折须在同一套件上确认。

首件装入指定两只滑块、钢丝、SW61 和 3u 帽。中心、左端、右端各自按到底再松开，记录实际行程、两端同步和自由回位。检查钢丝全行程是否碰底壳及 PCB 边、两端插座是否脱出，按双方限值记录插拔力；通过后记录滑块、钢丝、键帽的图号版本及样品批次。当前整机名义 STEP 含三座键帽，缺少已定料的钢丝与滑块实体。
