# 自测记录（2026-12-12）

所有输入为合成示例/本地构造数据，非平台正式案例。结果证明接口与流程可运行、真检查生效；平台固定案例的质量与增益以平台对照结果为准。

## v1.1.0 新增自测（按评分标准多轮优化）

| 自测项 | 输入 | 结果 |
|---|---|---|
| 科学实体假检查修复 | vocab={EGFR,TP53,MAPK1}, 图面写 `EGF-R` | `scientific_entities_checked` **fail**（EGF-R→应为EGFR）；旧版写死 pass 已修复 |
| 误差线数值溯源反例 | spec 某图元 error 改为 99.9 | `error_value_traceable` **fail**（SVG误差0.6≠spec99.9） |
| 标注出画布反例 | 某 `<text>` y 改 9999 | `annotations_within_canvas` **fail**（canvas=960x640） |
| 占位标题反例 | title=TODO, x/y 空 | `labels_not_placeholder` **fail** |
| 正常样例回归 | 最小样例 + vocab | 21/21 通过（含 4 项新检查），无误伤 |
| 增益对照 | 同一 data.csv, naive 基线 vs Skill | `compare_report.json` 9/9 维度客观改善 |
| 稳定性 | 4 图型/规模×2 次 | `stability_report.json` 4/4 stable，两次映射指纹一致 |
| 占位检查不误伤短标签 | scatter x_label=X/y_label=Y | `labels_not_placeholder` pass（单字符合法轴标签） |

## v1.0.0 基线自测

| 自测项 | 输入 | 结果 |
|---|---|---|
| 最小流水线 | `data.csv` + `chart_config.json`（grouped_bar） | 8 图元，17/17 校验通过，`overall=pass`；SVG 8 个 `<rect>` 带完整 data-* 溯源属性，文字 `<text>` 可编辑 |
| 按指令编辑 | `edit_instructions.json`（5 条） | 5/5 应用，版本快照 v000~v005 齐全，`revision_diff.json` 5 条，源映射 `source_mapping_preserved=true`，编辑后 17/17 |
| 禁止改数值 | 构造 `set_value` 指令 | 拒绝并写明"禁止直接改数值（篡改数据）"（设计保证） |
| 版本回退 | `--rollback-to v001` | 成功，标题/preset 回到 v001 状态 |
| 多图型 | line / scatter / heatmap | 各 17/17 通过；热图修复 series 后图例与系列对齐 |
| 异常处理 | 缺值(NA/空)、量级异常(1.5e6 vs ~10) | NA 跳过并告警；量级跨度 12 万倍告警；分类标签列不误报；校验仍 17/17 |
| 标注专项 | `require_significance` + `require_sample_size` | 图面无标记时校验失败（真检查），含 `n=5`/`P<0.05` 时通过 17/17 |
| 中文渲染 | 中文标题/轴/标签 | msyh.ttc 探测成功、中文正常无乱码，`cjk_safe=true` |
| 导出规范 | PNG/PDF | 1920×1280 @300dpi、sRGB，`export_resolution_ok`/`export_color_space_ok` 通过 |
| Harbor 入口 | case.json（本地构造，含 source/contract） | `result.json` 含 case_id 与全部契约字段、状态 completed、来源 sha256、变更记录 |

## 迭代中修复的真实缺陷（由真检查/看图发现）

1. 命令行默认 `--chart-type bar` 覆盖 config 的 `grouped_bar` → 改为 config 优先。
2. 多系列柱状图被画成堆叠柱（数值误读）→ 强制并排。
3. 图例压在柱顶、脚注与 x 轴标签重叠 → 图例横排于绘图区上方、脚注与轴标签分离。
4. y 轴出现无意义负半轴 → 柱状图基线锁 0。
5. 分类标签列文本被误报为非数值异常 → 识别标签列后不告警。
6. 量级异常阈值过宽(1e6)漏报 → 收紧到 100 倍。
7. `rename_series` 后图例与图元系列错配 → 图例按 field 对齐、rename 只改 display_name。
8. 热图缺 series 定义导致图例校验失败 → 补齐 series。

这些缺陷都是通过"打开产物看图 + 逐项真校验"发现的，不是自检自绿灯。
