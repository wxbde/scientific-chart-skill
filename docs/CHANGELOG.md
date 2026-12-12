# 变更记录

## 1.1.0 — 2026-12-12（按评分标准多轮优化）
- **修复假检查**：`scientific_entities_checked` 旧版写死 pass，改为别名表 + 编辑距离≤1 近形拼写真核对（反例 EGF-R→EGFR 实测 fail）。
- **新增 4 项真校验**（17→21 项，按需项另计）：`error_value_traceable`（误差线数值溯源）、`annotations_within_canvas`（标注在画布内）、`labels_not_placeholder`（标题非占位）、`scientific_entities_checked`（科学实体拼写）。
- **使用增益证据**：新增 `baseline_compare.py`，同一源数据上 naive 基线 vs Skill 产物 9 维客观对照（实测 9/9 改善），接入流水线与 harbor_run 产物。
- **稳定性证据**：新增 `stability_test.py`，4 图型/规模×2 次，校验 pass + 指纹一致（实测 4/4）。
- **逐分对齐与生态**：新增 `SCORE_ALIGNMENT.md`、`docs/innovation_evidence.md`、`examples/case_bank/README.md`。
- `PIPELINE_VERSION` 升 1.1.0。四反例（错拼/误差篡改/标注出画布/占位标题）均实测 fail，正常样例 21/21 通过。

## 1.0.0 — 2026-12-12（科研数据图表生成与编辑）
- 首版。零绘图库依赖路线：标准库读源数据(xlsx 用 zip+xml)、生成带 data-* 溯源属性的可编辑 SVG、PIL 渲染 300dpi PNG/PDF。
- 核心能力：源数据坐标化(dataset.json) → 图元映射(chart_spec.json) → 可编辑矢量源(figure.svg) → 真校验(validation.json) → 证据映射(evidence_map.json)。
- 图型：bar/grouped_bar/line/scatter/heatmap（多系列柱强制并排、y 轴基线锁 0）。
- 标注校验：图元↔源数据数值/哈希一致性、轴/单位、图例↔系列 field、误差线、显著性、样本量、中文回退、导出 dpi/色彩空间。
- 按指令编辑：14 类动作、禁止改数值、版本快照 vNNN + unified diff + 回退。
- Harbor 入口 harbor_run.py：探测 case.json 源数据/契约/编辑指令，产出 result.json（全部契约字段 + 真实状态/来源/不确定性/变更记录）。
- 自测：最小样例 17/17、5 条编辑 17/17、line/scatter/heatmap 各 17/17、异常数据（空值/量级）识别正确、Harbor 生成与编辑模式均 completed。
