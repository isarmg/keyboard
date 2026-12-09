# 完整 70 键板：焊接余量

比较 `827e314` 和本版制板 ZIP 的铜、阻焊和钻孔图。SW7 的信号脚本身是镀通孔，本版直接从正面出线；SW3 直接从第二内层出线。两处各去掉一个 Ø0.20 mm 普通换层孔。[逐孔证据](switch-escape.json) · [制板包测量](solder-margins-70-key.json)

| 边到边距离（mm） | 改前 | 改后 |
| --- | ---: | ---: |
| SW7.1 正面孔壁至下一片独立铜区 | 1.989 | 3.519 |
| SW7.1 孔壁至最近的布线过孔孔壁 | 2.090 | 3.619 |
| SW3.1 孔壁至最近的布线过孔孔壁 | 7.125 | 10.177 |
| 140 个手焊轴脚的正面孔壁至独立铜区，全板最小值 | 1.989 | 2.184 |
| 140 个手焊轴脚的背面孔壁至独立铜区，全板最小值 | 2.175 | 2.175 |
| 140 个手焊轴脚的正面阻焊桥，全板最小值 | 2.217 | 2.217 |
| J1 正面定位孔至独立铜区 / 至相邻端子开窗的阻焊桥 | 0.244 / 0.124 | 0.244 / 0.124 |

“独立铜区”指这一面没有相连的铜，电气上仍可能同网。SW7.1 原来最近的就是自己的换层孔。两面阻焊图形、开窗内的裸铜和钢网开孔未变，没有新增露铜。J1 两侧各自共用开窗的接地槽保持原状。

此前 R166 移离 SW66.1，距其开窗 5.133 mm。[当次前后对照](https://github.com/isarmg/keyboard/blob/827e3140ebff87bd9f951cae984e799c32a45ec9/progress/SOLDER-MARGINS.md) 成品焊接情况以首件为准；不同阻焊颜色及铜厚应按[嘉立创制作能力](https://www.jlc.com/portal/vtechnology.html)选择。

```sh
python3 FAB/audit_solder_margins.py PCB/Atelier65-F446-1k.kicad_pcb FAB/Atelier65-PCB-fabrication.zip build/solder-margins.json --ref SW3 --ref SW7 --ref SW66 --ref R166
```
