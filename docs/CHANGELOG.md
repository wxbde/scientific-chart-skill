# 变更记录

## 1.0.0 — 2026-12-12（科研数据图表生成与编辑）
- 首版。零绘图库依赖路线：标准库读源数据(xlsx 用 zip+xml)、生成带 data-* 溯源属性的可编辑 SVG、PIL 渲染 300dpi PNG/PDF。
- 核心能力：源数据坐标化(dataset.json) → 图元映射(chart_spec.json) → 可编辑矢量源(figure.svg) → 真校验(validation.json) → 证据映射(evidence_map.json)。
- 图型：bar/grouped_bar/line/scatter/heatmap（多系列柱强制并排、y 轴基线锁 0）。
- 标注校验：图元↔源数据数值/哈希一致性、轴/单位、图例↔系列 field、误差线、显著性、样本量、中文回退、导出 dpi/色彩空间。
- 按指令编辑：14 类动作、禁止改数值、版本快照 vNNN + unified diff + 回退。
- Harbor 入口 harbor_run.py：探测 case.json 源数据/契约/编辑指令，产出 result.json（全部契约字段 + 真实状态/来源/不确定性/变更记录）。
- 自测：最小样例 17/17、5 条编辑 17/17、line/scatter/heatmap 各 17/17、异常数据（空值/量级）识别正确、Harbor 生成与编辑模式均 completed。
