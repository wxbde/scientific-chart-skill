# 图型与数据映射参考

## 支持图型

| 图型 | chart_type 值 | 数据映射 | 图元元素 |
|---|---|---|---|
| 柱状图 | `bar` | 单系列：每组一个值；多系列：自动并排 | `<rect>` 高度 = 数值 |
| 分组柱状图 | `grouped_bar` | 每组多列数值并排 | `<rect>` + 误差线 `<line>` |
| 折线图 | `line` | x=分类标签顺序，y=数值，按系列连点 | `<polyline>` + `<circle>` |
| 散点图 | `scatter` | x=分类标签顺序，y=数值 | `<circle>` |
| 热图 | `heatmap` | 行=分类，列=数值列，色阶=数值 | `<rect>` 填色 |

箱线图 `boxplot` 当前按柱状图降级映射（保留图元溯源），若需真正的四分位数箱体请提供已计算的 Q1/中位数/Q3 列。

## 图元溯源属性（每个图元都有）

- `id`：唯一图元编号
- `data-kind`：图型
- `data-row`：源数据行号（1-based，与电子表格一致）
- `data-col`：源数据列号（1-based）
- `data-field`：源数据列名
- `data-series`：所属系列（=源列名，用于图例对齐）
- `data-value`：图元数值（与源单元格一致）
- `data-error`：误差值（若有误差列）
- `data-unit`：单位
- `data-source-sha256`：源数据文件哈希（防止换数据后映射失效）
- `data-flag`：异常标记（negative_value / has_error_bar 等）

## 双向映射

- **图 → 数据**：从 SVG 图元的 `data-row`/`data-col` 直接定位源单元格。
- **数据 → 图**：`evidence_map.json.primitives` 按 field/row 列出所有图元。

## 校验规则

`validate_chart.py` 的每项检查都写 `checks[]`，失败项 `status=fail`：

1. `value_traceable_to_source`：SVG data-value ↔ spec ↔ 源 row/col/value + 哈希一致
2. `primitive_count_match`：SVG 图元数 = spec 图元数
3. `axis_labels_present` / `axis_unit_present`：标题、x/y 轴标签、单位（警告级）
4. `legend_series_aligned`：图例 data-series = series field 集 ⊇ 图元系列集
5. `error_bar_present_in_svg` / `error_bar_meaning_declared`：误差线与含义
6. `significance_marked` / `sample_size_marked`：按需校验
7. `svg_no_raster_image` / `svg_text_editable` / `svg_has_data_attributes`：可编辑矢量
8. `cjk_font_safe` / `export_resolution_ok` / `export_color_space_ok`：导出规范
