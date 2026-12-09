# USB 2.0 裸母座选型

本机的铝壳厚 7.30 mm。以外底面为 Z=0，主板背、正面铜层分别位于 Z=2.10、2.90 mm。精睿母座的舌片中心与侧壁导向孔中心都在 Z=2.90 mm，低于壳体中线 0.75 mm。后缘保持直线，母座下方从内侧局部铣至 Z=0.85 mm。

## 已选精睿 TCR31-16121602-01

采购精睿 KRCONN TCR31-16121602-01，立创编号 C55613534。原厂 C-DWG-TCR31-01 Rev B 第 1 页给出器件面焊盘图、端子功能表和带插头的 A–A 剖面。16 个端子落在一排 12 个焊盘上，四个宽盘分别承接两根电源或地尾脚。两组 D+/D− 在主板上对应并联，CC1 和 CC2 各有独立 5.1 kΩ 下拉。两侧各有一前一后两个金属固定脚，使用四个镀通长孔。原件直接装到主板，12 个电气焊盘回流焊接，四只壳脚随后选择焊。[原厂尺寸和焊盘图](https://datasheet.lcsc.com/datasheet/pdf/8beb4e0c92854d0ef9ced1bfba0c16bc.pdf) · [采购料号](https://www.lcsc.com/product-detail/C55613534.html)

舌片中心和回流焊脚的安装平面均距金属罩底面 1.58 mm，金属罩高度 3.46 mm。短罩沿插入方向长 3.90 mm，舌尖向前露出 2.45 mm。本机从侧壁外表面到舌尖留出 1.75 mm，厂图完全插入时从舌尖到止面为 4.45 mm，合计有效深度 6.20 mm。厂图给出插入力 5–20 N，额定寿命 10,000 次。0.80 mm 板上的壳脚焊接、装机导向、两面枚举和插拔载荷须用首件确认。[原厂 A–A 剖面及机械指标](https://datasheet.lcsc.com/datasheet/pdf/8beb4e0c92854d0ef9ced1bfba0c16bc.pdf) · [USB Type-C 规范 §3.2.1](https://www.usb.org/document-library/usb-type-cr-cable-and-connector-specification-release-25)

## 比较过的裸座

| 型号 | 电气焊盘与固定 | 与本机的配合 | 依据 |
| --- | --- | --- | --- |
| 品赞 GT-USB-7095B（C22387146） | 16 尾，14 个独立窄盘，最外侧 B12 和 B1 分别与根部壳脚共用接地铜；四个壳脚槽 | 露舌 2.45 mm，总长 6.65 mm，较精睿短 0.75 mm。原厂侧视图标明舌心比落板面低 0.10 mm，装机 Z=2.80 mm | [原厂图 Rev A0](https://datasheet.lcsc.com/datasheet/pdf/491d8eebf6a89d20426eba54c70be759.pdf) |
| 宇文发 PTCFW-H22A-132（C55338454） | 原厂第 2 页标出 8 个窄盘和 4 个宽盘，共 12 个电气盘，另有 4 个固定槽与 2 个定位孔 | 手机式半包，厂图标示沉板 0.52 mm。立创标注中心高 +0.35 mm，按本机板位估算 Z=3.25 mm。原厂图没有将八个中间信号焊盘逐一对应到端子，未采用 | [厂图 P-TCF-200 Rev A0](https://datasheet.lcsc.com/datasheet/pdf/e758431fb8b41bb5ba6c58e1eca03f75.pdf) · [立创参数](https://www.lcsc.com/product-detail/C55338454.html) |
| 新升跃 XSUA 101046-211150（C55608198） | 两排各 12 个独立电气盘，另有两个直槽与两个 L 形镀孔 | 适配 0.80 mm 板，露舌 2.40 mm，中心高 0 mm。使用本机 USB 2.0 时仍须为 24 尾制板和印锡 | [厂图 C-101046 Rev A](https://datasheet.lcsc.com/datasheet/pdf/f284bb749e9d01ca916378ad9ca70d4a.pdf) |
| 虹康 HK-TYCF-J79Y-0656 | 16 尾、12 电气盘，两个根部壳脚和两个带 Ø1.50 mm 孔的侧耳 | 露舌 2.45 mm，侧耳总宽 16.20 mm。两外角接近本机相邻轴的定位柱，若把螺耳改作贴焊应另行确认可焊面与强度 | [产品](https://www.shunhongkang.com/product_921.html) · [侧耳及焊盘图](https://www.shunhongkang.com/upload/month_2111/202111120951181021.jpg) |
| 虹康 HK-TYCF-D4W-0549 | 16 尾、12 电气盘，两对镀槽壳脚 | 半包，露舌 1.90 mm，沉板 1.60 mm，中心高 −0.02 mm | [尺寸、针表和推荐铜盘](https://www.shunhongkang.com/upload/month_2108/202108041022263459.jpg) |
| GCT USB4510-03-1-A、Amphenol 10174570-00C11LF | 两款均为 16 端子、12 电气盘，前后两对壳脚 | 全包，适配 0.80 mm 板，下沉 1.60 mm，前缘直接提供插合导向 | [GCT 图纸](https://gct.co/files/drawings/usb4510.pdf) · [Amphenol 图纸](https://cdn.amphenol-cs.com/media/wysiwyg/files/drawing/10174570.pdf) |
| 虹康 SHK-31584 / 31585 | 两款均有 12 个独立端子和单排 12 电气盘。31585 带宽翼 | 标称下沉 1.30 mm。图面板面至壳顶 1.875 mm，壳高 3.16 mm，轴心比板面高约 0.30 mm。公开图标有 PROPOSE ONLY，需以订货批次签样图确认 | [31584 图](https://www.shunhongkang.com/upload/month_2004/202004161459514661.jpg) · [31585 图](https://www.shunhongkang.com/upload/month_2004/202004161500433443.jpg) |
| 虹康 SHK-31641 | 16 端子、12 盘，前贴片壳脚和后插板壳脚 | 舌片外露 0.80 mm，标称下沉 1.10 mm | [原厂图](https://www.shunhongkang.com/upload/month_2007/202007181625457827.jpg) |
| ATTEND 217C-CB09 | 16 触点在座内并为 12 尾、12 盘，两个中段金属固定脚和两个定位柱 | 中心高 +0.30 mm，厂家推荐板厚 1.00 mm | [原厂图](https://www.attend.com.tw/data/download/file/1789434215146792832.pdf) |
| 卓越科 MK-TCF-CBX-012 | 16 独立盘、四只壳脚 | 半包，舌片外露 1.75 ±0.10 mm，中心高 +0.10 mm。厂家推荐板厚 0.50 mm | [原厂图](https://www.zhuoyueke.com/upload/month_2404/202404191432143377.png) |

宇文发图号 P-TCF-200 Rev A0 共三页。第 2 页左侧的器件面封装只把 A1/B12 和 B1/A12 引到最外两个宽盘。右侧列出 USB 触点的功能，但没有把 CC1、CC2、D+、D− 和 SBU 的八个焊尾分别引到中间八个窄盘。宇文发官网下载件、DigiKey 精确料号下所引文件、立创托管件和客户提供的 C55338454 规格书字节一致，SHA-256 为 `cafc7f8e16b5bf6ebc73b914482e40a2e9d61f672c168b5ab5ad0620d7f3874d`。[宇文发原厂图第 2 页](https://www.szywf.com.cn/digikey-lib/drawing/PTCFW-H22A-132.pdf#page=2) · [DigiKey 精确料号与文档](https://www.digikey.com/en/products/detail/ywf-electronics/PTCFW-H22A-132/29808888)

立创在该料号下同时列出宇文发 H22A-130、-086、-032、-056 等型号。它们各有单独的尺寸图与料号；其中 -032 的图号为 P-TCF-044，板孔和外壳轮廓均与 -132 不同。宇文发官网的 16P 沉板系列页列出 0.8、1.0、1.6、2.1 mm 四种规格。官网另一页的“舌片外漏”产品标为 H22A-085、24 针双排。现有公开资料未给出这些型号与 -132 共用引线架的声明。[宇文发 16P 系列](https://www.szywf.com.cn/product1-1/61.html) · [H22A-085 原厂型号图](https://www.szywf.cn/public/uploads/ckeditor/images/20230803/6627edb28dfc415855ae01fee724b496.jpg) · [H22A-032 厂图](https://datasheet.lcsc.com/datasheet/pdf/d327653ee41fcbab53bde7ea93b08b18.pdf#page=2)

若改用 -132，向宇文发索取“P-TCF-200、PTCFW-H22A-132 器件面俯视，12 个 SMT 焊盘从左到右各自连接的 A/B 端子编号”。也可用 A、B 触点独立引出的测试插头，对一颗未装板母座逐脚测通断，记录 16 个触点与 12 个焊盘的对应。普通数据线内部已将部分触点并接，不能代替这项测量。[宇文发官方联系方式](https://www.szywf.cn/list/111.html)

## 其余少针型号

| 型号 | 对键盘的含义 | 依据 |
| --- | --- | --- |
| 虹康 HK-TYCF-J7C-0165B | 旧版夹焊裸座，上下两面各 7 个端子，项目合并为 9 个电气焊盘编号，原生两个后固定耳。夹在当前 PCB 中面，中心 Z=2.50，低于壳体中线 1.15 mm。 | [原厂产品](https://www.shunhongkang.com/product_902.html) · [原厂图](https://www.shunhongkang.com/upload/month_2108/202108230918132349.jpg) |
| 虹康 SHK-31604 | 厂家展示的四焊点位于随附的小板末端。公开图未给出适合本机的半包裸座入口基准和双向数据至四个焊点的完整内部连接。 | [原厂图及实物](https://www.shunhongkang.com/product_634.html) |
| 宏煜盛 U5467-08PN1.6C6.8L | 8 电气盘，0.80 mm 板、1.60 mm 下沉。厂图只列 A6/A7 数据触点，B6/B7 明确留空，无法据此保证两个方向都能枚举。 | [原厂针表](https://hystypec.com/uploads/allimg/260930/1-260930110U41M.jpg) |
| 超讯 BNF01S2211R-W | 8 端子版本，针表只给出一面 D+ / D−。另一面有电源、地和 CC2。 | [原厂图](https://c-xun.com/static/upload/file/20250220/1740037483150603.pdf) |
| GCT USB4515 | 6 针沉板，0.80 mm 板、1.60 mm 下沉。只有电源、地和 CC，适合供电口。 | [原厂图](https://gct.co/files/drawings/usb4515.pdf) |
