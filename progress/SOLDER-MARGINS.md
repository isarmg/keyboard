# 完整 70 键板：焊接余量

[测量数据](solder-margins-70-key.json)来自制板 ZIP 的双面铜层、阻焊开窗和钻孔。数值是图档边到边距离，实际板以首件为准。

| 检查项 | 本次改版前 → 改版后 |
| --- | --- |
| 140 个手焊轴脚孔，正面孔边至独立铜区最小距离 | 1.989 → 1.989 mm |
| 140 个手焊轴脚孔，背面孔边至独立铜区最小距离 | 2.175 → 2.175 mm |
| 140 个手焊轴脚，正面相邻阻焊开窗最小间隔 | 2.217 → 2.217 mm |
| USB-C 正面，定位孔至邻近独立铜区最小距离 | 0.244 → 0.244 mm |
| USB-C 正面，定位脚开窗至相邻端子开窗最小间隔 | 0.124 → 0.124 mm |
| R137 的最近阻焊开窗间隔 | 0.479 → 0.479 mm |

J1 同侧的两个外壳接地槽共享开窗，左右两组保持分离；12 个电气焊盘没有与固定槽或定位孔合窗。若更换阻焊颜色或铜厚，需按[嘉立创当前制作能力](https://www.jlc.com/portal/vtechnology.html)复核首件选项，不能用图档最窄距离代替成品验收。

```sh
python3 FAB/audit_solder_margins.py PCB/Atelier65-F446-1k.kicad_pcb FAB/Atelier65-PCB-fabrication.zip build/solder-margins.json --ref R137
```
