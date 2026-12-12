---
name: scientific-chart-generation-editing
description: 科研数据图表生成与编辑：从源数据表生成可编辑 SVG 矢量图（每个图元带源字段/行号/数值/哈希）、PNG/PDF 预览、图元到源数据的双向映射、标注校验（轴/单位/图例/误差线/显著性/样本量）、按指令编辑与版本回退。用于柱状图/折线图/散点图/热图/多面板图的生成、样式调整、标注校验、源数据关联与可编辑导出场景。输入为源数据文件与图型配置，输出为结构化运行目录。
---

# 科研数据图表生成与编辑 Skill

## 用途与核心主张

把「源数据表 → 一张能进论文的图」变成**可机器核验的事实**，而不是"画得像"。科研图失败往往不在画不出来，而在"画得像但不准"：柱高与源数据对不上、单位量级写错、图例与系列错配、误差线含义不明、中文标注乱码、导出位图无法再编辑、没人说得清每根柱子来自哪一行。

本 Skill 用一条主链解决：

```
源数据 → dataset.json(带行列坐标) → chart_spec.json(每个图元带 row/col/field/value/sha)
       → figure.svg(可编辑矢量,图元带 data-* 溯源属性) + PNG/PDF 预览
       → validation.json(图元↔源数据/标注/可编辑性真校验) → evidence_map.json
```

判定做对的三件事：**每个图元能回到源数据字段与行号**；**标注（轴、单位、图例、误差线、显著性、样本量）与数据一致**；**交付物可编辑（原生 SVG 图元、文字不转曲）、可复核（证据映射 + 版本链）、可直接用（合规 PNG/PDF 预览）**。

## 何时使用（触发条件）

- 用户要从表格/统计结果/实验记录出科研图（柱状、分组柱状、折线、散点、热图、箱线）。
- 用户要按目标期刊/模板调样式（配色、字号、线宽、图例、面板），且要可复用样式配置。
- 用户要校验标注（轴/单位/量级/图例/误差线/显著性/样本量）或与源数据核对。
- 用户要按指令编辑已有图（改标题/轴/单位/配色/图例/图型/系列），并要逐页 diff 与回退。
- 用户强调"可编辑源文件""能回溯到源数据列/行""中文不能乱码""导出要 300dpi"。

不适用：统计方法选择与显著性计算本身（属数据分析）；实验方案设计；纯装饰性示意图（无数据映射）。

## 运行环境与依赖

- Python 3.8+，仅依赖 **Pillow**（`pip install pillow`）与标准库。PDF 文本抽取用 `pypdf`（可选，缺失时 PDF 源退化为告警）。
- **不依赖** matplotlib / cairosvg / pandas / openpyxl：xlsx 用标准库 zip+xml 读取，SVG 用标准库生成。评测机无绘图库也能跑。
- 中文字体：自动探测 msyh.ttc / simhei.ttf / simsun.ttc / Noto Sans CJK / wqy-zenhei，缺失时标注告警 `cjk_safe=false`，不静默出方框。

## 调用方式

### A. 本地/命令行流水线

```bash
python scripts/run_pipeline.py \
  --source data.csv \
  --config chart_config.json \
  --out-dir ./run_out \
  --dpi 300
```

常用参数：`--chart-type bar|grouped_bar|line|scatter|heatmap|boxplot`、`--title`、`--x-label`、`--y-label`、`--value-columns A B`、`--label-column G`、`--error-column E`、`--style-preset default|nature|cell`、`--annotations ann.json`、`--vocab vocab.json`、`--instructions edits.json`（按指令编辑）、`--skip-edit`、`--skip-export`。

`--config` 是一个 JSON，可含上述除 source 外的所有字段；命令行显式给的 `--chart-type/--title` 等会覆盖 config。

### B. 评测环境（Harbor / Playground）

评测将本 Skill 装到 `/skills/weekly-skill`，输入 `/input/case.json` + `task.md`，产物写到 `/app/output`：

```bash
python scripts/harbor_run.py --case-json /input/case.json --out-dir /app/output
```

`harbor_run.py` 会自动从 case.json 探测：源数据路径（source/data/dataset/table 等键，或任意 .csv/.xlsx/.json/.pdf 文件）、`case_id`、`output_contract`、编辑指令（`edit_instructions/edits/instructions`）。若探测不到源数据，`result.json.status=failed` 且给出 `source_candidates` 清单，此时按 case.json 实际字段手动指定：

```bash
python scripts/harbor_run.py --case-json /input/case.json --out-dir /app/output \
  --source /input/actual_data.csv --chart-type grouped_bar --case-id XXX \
  --instructions /input/edits.json
```

`result.json` 一定含 `case_id`、`output_contract` 全部字段（按产物路径填入真实 `status: present/missing`）、`status`、`sources`（含 sha256）、`verification`、`change_records`、`uncertainty`。

## 关键方法与保证

1. **源数据坐标化**（`read_source.py`）：每个单元格记录 `row/col/field/raw/value/unit/flags`。分类标签列不会被误判为异常；空值/NA/量级异常/负值分别标注，不擅自改数。
2. **图元映射单一事实源**（`build_chart.py`）：`chart_spec.json` 中每个图元含 `id/kind/series/label/value/error/row/col/field/raw/unit/source_sha256`。多系列柱状图强制并排（禁止堆叠造成误读），y 轴基线锁 0。
3. **可编辑矢量源**（`render_svg.py`）：原生 `<rect>/<circle>/<polyline>`，每个图元带 `data-row/data-col/data-field/data-value/data-series/data-error/data-source-sha256`；文字为 `<text>` 不转曲；图层分组 `layer-grid/axes/ticks/axis-labels/primitives/legend/notes`。图例项带 `data-series` 可与图元机器对齐。
4. **预览**（`render_preview.py`）：PIL 按同一 spec 渲染 PNG（默认 300dpi、sRGB）与 PDF，记录分辨率/色彩空间/字体文件；长标签截断、图例横排避免遮挡柱顶、脚注与轴标签分离。
5. **真校验**（`validate_chart.py`）：不是"文件存在"式假检查，而是逐图元比对 SVG `data-value` ↔ spec ↔ 源数据 row/col/value + 源哈希一致性；检查轴/单位/图例↔系列 field/误差线/显著性/样本量、SVG 无位图无转曲、字体非默认、导出分辨率与色彩空间。失败项写入 `validation.json.checks[].status=fail`。
6. **按指令编辑与版本链**（`edit_chart.py`）：支持 set_title/set_x_label/set_y_label/set_note/set_footnote/set_style_preset/set_palette/require_significance/require_sample_size/drop_series/rename_series/change_chart_type/set_value_columns。禁止直接改数值（会篡改数据），拒绝并写明原因。每次编辑写 `revisions/vNNN_spec.json` 与 `revision_diff.json`（changed_keys + unified diff），支持 `--rollback-to vNNN`。编辑只改样式/标注/映射，图元 row/col/value 与源哈希保持不变。
7. **科学实体真核对**（`validate_chart.scientific_entities_checked`）：提供 `--vocab` 时，从图面全部文字提取实体 token，用别名表 + 编辑距离≤1 近形检测错拼（如 EGF-R→EGFR），替换旧的"写死 pass"假检查。
8. **使用增益客观对照**（`baseline_compare.py`）：在同一源数据上生成 naive 基线画法 vs Skill 产物，从实际文件算 9 维差异，产出 `compare_report.json`（含诚实边界声明，不伪造平台分数）。
9. **运行稳定性自测**（`stability_test.py`）：4 图型/规模×2 次，校验 pass + 可编辑 SVG + 图元映射指纹一致（4/4）。

## 验收自查清单

- `validation.json.overall` 为 `pass`，`passed == total_checks`（含 `error_value_traceable`/`annotations_within_canvas`/`labels_not_placeholder`；提供 vocab 时含 `scientific_entities_checked`）；
- `compare_report.json` 存在且 `improved_dimensions` 接近 `total_dimensions`（增益对照）；
- `evidence_map.json.primitives` 每条含 row/col/field/value，条数 = 图上图元数；
- `figure.svg` 含 `data-source-sha256` 与 `data-value`，`grep '<text'` 数量 ≥ 3（文字可编辑）；
- `export_report.json.dpi >= 300`、`color_space` 为 sRGB/RGB、`cjk_safe=true`；
- 有编辑时：`edit_report.json.applied + rejected == instructions_total`、`revision_diff.json.count == applied`、`revisions/` 含 v000~vNNN；
- Harbor 运行：`result.json` 含 `case_id` 与 `output_contract` 全部字段，每个字段 `status` 为 present，`status=completed`。

## 最小示例

见 `examples/minimal_example/`：最小输入、调用命令、配置、编辑指令与（标注为示例的）示意输出。`self_test_record.md` 记录自测结果。示例输出不是平台正式案例答案。
