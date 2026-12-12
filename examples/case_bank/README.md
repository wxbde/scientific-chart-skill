# 题集（case bank）与复用指引

本目录沉淀可复用的图表场景题集，供他人按同样的输入契约构造新案例、复用样式配置与校验清单。
这些都是**合成示例**，不是平台固定案例；平台案例由评测时下发。

## 题集分类

| 编号 | 场景 | 图型 | 建议配置 | 关注检查点 |
|---|---|---|---|---|
| CB-01 | 基因型分组表达量对比 | grouped_bar | label_column=分组, value_columns=处理组/对照组, error_column=误差 | 图例 field 对齐、误差线溯源、单位 |
| CB-02 | 时间序列信号 | line | label_column=时间点, value_columns=信号 | 刻度量级、轴标签、确定性 |
| CB-03 | 剂量-效应散点 | scatter | value_columns=效应 | 点位置溯源、轴单位 |
| CB-04 | 基因表达热图 | heatmap | value_columns=多列 | 色阶与数值一致、图例 |
| CB-05 | 处理条件（长中文标签） | bar | label_column=处理条件, error_column=误差 | 长标签不遮挡、画布内、中文回退 |
| CB-06 | 科学实体命名核对 | any | 附 `--vocab vocab.json` | 近形拼写真核对 |

## 复用方式

1. 按场景准备源数据（csv/tsv/xlsx/json），首行为列名。
2. 写 chart_config.json（chart_type/title/x_label/y_label/label_column/value_columns/error_column/style_preset）。
3. 运行 `python scripts/run_pipeline.py --source data.csv --config chart_config.json --out-dir OUT --dpi 300`。
4. 需要科学实体核对时加 `--vocab vocab.json`，格式见 `docs/usage.md`。
5. 检查 `OUT/validation.json`（应全 pass）、`OUT/compare_report.json`（增益对照）、`OUT/stability_report.json`（稳定性，另跑 stability_test.py）。

## 判分要点映射

见根目录 `SCORE_ALIGNMENT.md`（逐分：得分点→脚本→自检→产物证明）。
