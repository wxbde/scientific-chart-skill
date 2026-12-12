# 使用说明

## 1. 安装依赖

```bash
pip install pillow          # 必须
pip install pypdf           # 可选：仅当源数据是 PDF 时需要
```

## 2. 准备源数据

支持 `.csv` / `.tsv` / `.json` / `.xlsx` / `.pdf`。推荐 CSV/XLSX，首行为表头。

示例 `data.csv`：
```
分组,处理组,对照组,误差
野生型,12.3,8.1,0.6
敲除组,18.7,9.4,0.9
```

单元格式：`12.3`、`1.2e3`、`12.3±0.6`（取主值并标记误差线）、`NA`/空（跳过并告警）、`＜0.05`（标记不等式）。分类列（如"分组"）自动识别为标签列，其文本不算异常。

## 五步走通一条流水线

见 SKILL.md「调用方式 A」。运行后 `out-dir` 产物：
- `dataset.json`：带 row/col/field/value/unit/flags 的源数据模型
- `chart_spec.json`：图元映射单一事实源
- `figure.svg`：**可编辑矢量源**（图元带 data-* 溯源属性，文字不转曲）
- `render/figure.png`、`figure.pdf`：预览件
- `export_report.json`：dpi/色彩空间/字体
- `validation.json`：真校验结果
- `evidence_map.json`：图元→源字段/行号证据
- `verification.json`：汇总状态
- `version_log.json`：脚本/配置哈希与步骤耗时
- `run.log`：逐步日志

## 3. 图型配置

`--config chart_config.json` 示例：
```json
{
  "chart_type": "grouped_bar",
  "title": "相对表达量（%）",
  "x_label": "基因型分组",
  "y_label": "相对表达量（%）",
  "label_column": "分组",
  "value_columns": ["处理组", "对照组"],
  "error_column": "误差",
  "style_preset": "nature",
  "notes": "误差线为标准差，样本量 n=3。"
}
```

图型：`bar`（单系列柱）, `grouped_bar`（多系列并排柱）, `line`, `scatter`, `heatmap`, `boxplot`。多系列柱状图无论配置 bar 还是 grouped_bar 都强制并排，避免堆叠造成误读。y 轴基线锁 0（有真实负值才出现负半轴）。

## 4. 样式预设

`config/style_presets.json` 提供 `default` / `nature` / `cell` 三套，规则化控制画布尺寸、dpi、字体、字号阶梯、线宽、配色、图例位置、网格。可复制新增预设并在 `--style-preset` 中引用。配色/字号集中配置，不做一次性手工调整。

## 5. 标注覆盖与专项校验

`--annotations ann.json`：
```json
{
  "title": "编辑后标题",
  "x_label": "处理条件",
  "y_label": "细胞活力（%）",
  "require_significance": true,
  "require_sample_size": true,
  "footnote": "n=5，* P<0.05，误差线为SD"
}
```

开启 `require_significance` 后校验器要求图面出现 `*`/`P<`/`P=`/`ns`/显著性字样；`require_sample_size` 要求出现 `n=数字`。未开启则跳过（记 pass）。

`--vocab vocab.json`：`{"entities": ["EGFR", "TP53", "Mus musculus", ...]}`，用于科学实体名核对的记录。

## 6. 按指令编辑与回退

`--instructions edits.json`：
```json
{"instructions": [
  {"action": "set_title", "value": "新标题"},
  {"action": "set_style_preset", "value": "cell"},
  {"action": "rename_series", "from": "对照组", "to": "野生对照"},
  {"action": "require_sample_size", "value": true}
]}
```

支持动作见 `references/editing.md`。禁止直接改数值：任何含 `set_value`/`change_value`/`edit_data` 的动作被拒绝并写明原因。每次编辑生成 `revisions/vNNN_spec.json` 与 `revision_diff.json`。回退：

```bash
python scripts/edit_chart.py --spec run/chart_spec.json --dataset run/dataset.json \
  --out-dir run --rollback-to v001
```

## 7. 评测环境

```bash
python scripts/harbor_run.py --case-json /input/case.json --out-dir /app/output
```

产物含 `result.json`（case_id + 全部 output_contract 字段 + 状态/来源/不确定性/变更记录）、可编辑 SVG、PNG/PDF 预览与全部证据文件。

## 8. 常见问题

- **中文乱码**：确认系统有中文字体；`export_report.json.cjk_safe` 为 false 时说明未找到，需安装 Noto Sans CJK 或微软雅黑。
- **PDF 源数据列错位**：PDF 文本抽取的列切分可能不准，校验会告警，建议提供 CSV/XLSX 源数据。
- **量级跨度告警**：同列数值跨度 >100 倍，多为单位混用或录入错误，请核对源数据（Skill 不擅自改数）。
- **图元缺失**：空值/NA 行被跳过并记录在 spec.warnings，核对是否为漏填。
