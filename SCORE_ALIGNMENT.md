# 评分点逐分对齐表（SCORE_ALIGNMENT）

按 `task.md` 评分维度逐条列出：得分点 → 负责脚本/规则 → 自检项 → 产物证明。
原则：每一分写清"谁负责、怎么验、哪份文件证明"；做不到的如实写边界，不假装覆盖。
本表随版本更新；本地实测见 `examples/minimal_example/self_test_record.md`。

---

## 一、实际效果（40 分）

| 得分点 | 分值 | 负责脚本/规则 | 自检项 | 产物证明 |
|---|---|---|---|---|
| 任务完成度 | 15 | `run_pipeline.py` 串起 读源数据→图元映射→(可选编辑)→SVG→PNG/PDF→真校验→增益对照→证据 全闭环；`harbor_run.py` 适配平台 case | 流水线每阶段 log；`status=completed` | `run.log`、`version_log.json`（steps 含 read_source/build_chart/render_svg/render_preview/validate/baseline_compare）、`result.json.status` |
| 结果正确性 | 15 | `read_source.py` 源数据坐标化；`build_chart.py` 图元↔源单一事实源、多系列强制并排/y 基线锁 0；`validate_chart.py` 逐图元反查 + 误差线数值溯源 + 科学实体真核对 | `value_traceable_to_source`、`error_value_traceable`、`legend_series_aligned`、`scientific_entities_checked`、`axis_unit_present` | `validation.json`、`figure.svg`（data-*）、`evidence_map.json`（图元→row/col/field） |
| 结果完整性 | 5 | `render_svg.py` 可编辑矢量（7 图层）；`render_preview.py` 出 PNG/PDF；`build_chart` 生成全部系列/图元/图例 | `primitive_count_match`、`svg_text_editable`、`export_*` | `figure.svg`、`render/figure.png`、`figure.pdf`、`chart_spec.json` |
| 结果可核验性 | 5 | `run_pipeline` 逐图元证据映射；`version_log` 记脚本/配置/spec/SVG 哈希与各步耗时；`export_report` 记导出参数 | `value_traceable_to_source`、`svg_has_data_attributes`、`error_value_traceable` | `evidence_map.json`、`version_log.json`、`export_report.json`、`validation.json` |

## 二、使用增益（25 分）

| 得分点 | 分值 | 负责脚本/规则 | 自检项 | 产物证明 |
|---|---|---|---|---|
| 质量增益 | 15 | 图元溯源、图例 field 对齐、误差线含义、单位量级、可编辑矢量、出版级导出 | `baseline_compare.py` 9 维客观对照 | `compare_report.json`（9/9 维度改善） |
| 效率增益 | 5 | 一键出全套产物；`edit_chart.py` 局部编辑+回退免重绘；规则化样式配置免手工调 | 版本链快照 + 局部编辑 diff；真实耗时 | `version_log.json`（steps seconds）、`revisions/`、`edit_report.json` |
| 增益可验证性 | 5 | `baseline_compare.py` 在**同一源数据**上生成 naive 基线 vs Skill 产物，从实际文件算差异 | 对照报告逐维度 baseline/skill/improved | `compare_report.json`（含 baseline_note/honesty_note，`_baseline` 基线画法在脚本内可复现） |

> 边界：质量/效率增益最终分数由平台固定案例 + 对照白板判定；本 Skill 提供客观对照工具与实测证据，不伪造平台分数。

## 三、创新增益（15 分）

| 得分点 | 分值 | 负责脚本/规则 | 自检项 | 产物证明 |
|---|---|---|---|---|
| 新增能力 | 5 | 图元↔源数据双向映射校验、图例↔系列自动对齐、科学实体近形拼写核对、中文回退、可编辑矢量导出、期刊样式预设 | 能力各有对应校验项 | `docs/innovation_evidence.md` + `validation.json` |
| 方法改进 | 5 | 源数据坐标化建模、样式规则化、误差线数值溯源、**图例/标注在画布内与占位检测**、20 项真校验 | `error_value_traceable`/`annotations_within_canvas`/`labels_not_placeholder`/`scientific_entities_checked` | `references/validation.md`、`validate_chart.py` |
| 创新证据 | 5 | 逐项写清相对基础 Agent/通用绘图库的边界与价值 | 边界声明 + 实测反例 | `docs/innovation_evidence.md`（含"删图例对齐/错拼实体→对应检查 fail"等反证） |

## 四、可靠体验（10 分）

| 得分点 | 分值 | 负责脚本/规则 | 自检项 | 产物证明 |
|---|---|---|---|---|
| 调用与易用性 | 3 | `SKILL.md` frontmatter(name/description) 写清触发条件；调用流程与示例 | 按说明能否独立跑通最小样例 | `SKILL.md`、`docs/usage.md`、`examples/minimal_example/README.md` |
| 运行稳定性 | 4 | 确定性图元映射 | `stability_test.py` 4 图型/规模×2 次，校验 pass + 可编辑 SVG + 指纹一致 | `stability_report.json`（4/4 通过） |
| 异常处理 | 3 | 缺列/空值/量级异常/长标签/字体缺失/导出失败/标注遮挡均有识别与处置；非法编辑拒绝 | 分类列不误报、NA 跳过告警、量级>100倍告警、字体回退标注、导出失败保留 SVG；反例实测 fail | `validation.json`、`dataset.json.warnings`、`result.json.uncertainty`、编辑拒绝实测 |

## 五、生态贡献（10 分）

| 得分点 | 分值 | 负责脚本/规则 | 自检项 | 产物证明 |
|---|---|---|---|---|
| 文档完整性 | 3 | SKILL.md + references(3) + docs(usage/CHANGELOG/innovation_evidence) + SUBMISSION.md | 使用/依赖/字体来源/配置/示例/范围/限制/维护齐全 | 上述文件 |
| 资源可复用性 | 4 | 样式预设、字体配置、校验清单、编辑指令规范、图型案例、题集、增益对照与稳定性脚本 | 他人能否按模板构造新案例并复用 | `config/`、`references/`、`examples/case_bank/`、`scripts/baseline_compare.py`、`scripts/stability_test.py` |
| 分享推广价值 | 3 | GitHub 公开仓库 + 沉淀案例/规范/题集 | 免登录可打开、可复用 | `GITHUB_URL.txt`、`examples/case_bank/README.md` |

## 六、GitHub 公开链接（附加 5 分）

- 负责：`GITHUB_URL.txt` 第一行写公开仓库链接。
- 自检：匿名 API 核验 `private=false`、文件可读。
- 证明：`https://github.com/wxbde/scientific-chart-skill`（提交前匿名确认可打开）。

---

## 覆盖缺口与诚实边界

1. **平台固定案例未本地实测**：数据集因本机缺 bohr 登录态未下载，本地仅用最小样例 + 自建多图型/规模案例验证；正式案例效果由平台下发后决定。此为客观限制，不伪装为已覆盖。
2. **科学实体核对依赖词表**：`scientific_entities_checked` 在提供 `--vocab` 时生效；未提供词表时不加入检查项（避免误伤）。词表由案例或使用者提供，Skill 不臆造实体清单。
3. **增益分数归属**：平台对照白板判定，本 Skill 提供可核验对照工具，不伪造分数。
4. **统计方法不属本题**：显著性计算是否成立由数据分析方向负责，本 Skill 只校验标注呈现与源数据一致。
