# 最小示例

本目录用一份**合成的示例数据**演示完整调用流程。所有输出均为**示例**，不是平台正式案例答案。

## 输入

- `data.csv`：4 个基因型分组、处理组/对照组数值、误差列。
- `chart_config.json`：分组柱状图配置（grouped_bar、nature 样式、误差列）。
- `edit_instructions.json`：5 条编辑指令（改标题、换样式、要求样本量、改脚注、重命名系列）。

## 调用

不编辑：
```bash
python scripts/run_pipeline.py --source examples/minimal_example/data.csv \
  --config examples/minimal_example/chart_config.json --out-dir <运行目录>
```

带编辑：
```bash
python scripts/run_pipeline.py --source examples/minimal_example/data.csv \
  --config examples/minimal_example/chart_config.json \
  --instructions examples/minimal_example/edit_instructions.json --out-dir <运行目录>
```

## 示意输出（`run_demo/`，文本文件记录）

- `dataset.json`：带行列坐标的源数据模型
- `chart_spec.json` / `deck_spec_edited.json`：图元映射（编辑前/后）
- `validation.json`：17/17 真校验通过
- `evidence_map.json`：图元→源字段/行号证据映射
- `verification.json`：汇总校验结果
- `export_report.json`：导出 dpi/色彩空间/字体检查（示意值）
- `edit_report.json` / `revision_diff.json` / `revisions/v000~v005`：编辑与版本链
- `version_log.json`：脚本哈希与步骤记录

运行时的 `figure.svg`（可编辑矢量）、`render/figure.png`、`figure.pdf` 为二进制/矢量产物，未随提交包提供；按上述命令即可重新生成。

详细结果见 `self_test_record.md`。完整说明见 `docs/usage.md`。
