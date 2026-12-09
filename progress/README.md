# 主板迭代记录

[主控区布局记录](controller-layout.json)列出当前 C1、C102、C26 的位置、连接、局部空间和主板 SHA-256。正反面板图可从仓库根目录运行 `python3 progress/tools/board_views.py` 重新导出。

此前各轮的对比图、度量、候选板及实验脚本保留在本目录。对应基准提交和测量条件见[任务进度](../TASK_PROGRESS.md)。

当前主板在 [PCB](../PCB)，生产包从该板直接导出。当前外壳从[原生几何源](../MECHANICAL/model)重建。复现命令见[项目说明](../README.md)。生成新的普通信号线优化候选可使用[布线工具](../PCB/optimize_routing.py)。
