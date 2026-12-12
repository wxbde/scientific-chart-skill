# 标注校验清单

逐项检查（对应 `validation.json.checks[].name`）：

## 数值与映射
- `value_traceable_to_source`：每个图元的 SVG data-value 必须同时等于 spec 值与源数据对应 row/col 的 value，且源哈希一致。
- `primitive_count_match`：SVG 图元数量 = spec 图元数量。

## 标注
- `axis_labels_present`：标题 + x 轴 + y 轴标签都存在。
- `axis_unit_present`（warning 级）：源数据有单位的列，y 轴标签须含该单位。
- `legend_series_aligned`：图例 `data-series` 集合 = series field 集合，且覆盖所有图元系列。
- `error_bar_present_in_svg`：有误差列的图元在 SVG 中有 `data-error` 与误差线。
- `error_bar_meaning_declared`：误差线含义已声明（notes 或 error_field）。
- `error_value_traceable`：有误差线的图元，SVG `data-error` 必须等于 spec error，且与源误差列对应行数值一致。
- `scientific_entities_checked`（提供 vocab 时）：图面文字的科学实体拼写与词表一致，别名/编辑距离≤1 近形错拼被抓出（如 EGF-R→EGFR）；不提供词表时不加入本项。
- `annotations_within_canvas`：所有 `<text>` 坐标须在画布 viewBox 内（防图例/标注画到画布外却 pass）。
- `labels_not_placeholder`：标题/轴标签不得为 TODO/示例/占位/空（单字符轴标签如 X/Y 合法）。
- `significance_marked`（按需）：出现 `*`/`P<`/`P=`/`ns`/显著性。
- `sample_size_marked`（按需）：出现 `n=数字`。

## 可编辑与导出
- `svg_no_raster_image`：SVG 不含 `<image>`/`data:image`（非位图）。
- `svg_text_editable`：SVG 含至少 3 个 `<text>`（文字未转曲）。
- `svg_has_data_attributes`：含 `data-source-sha256` 与 `data-value`。
- `cjk_font_safe`：预览字体非 PIL 默认（中文不乱码）。
- `export_resolution_ok`：dpi ≥ 300。
- `export_color_space_ok`：色彩空间为 sRGB/RGB/CMYK。
- `dataset_no_fatal_warning`：源数据无解析失败/不支持格式。

## 结果判定

- 全部 pass → `overall=pass`
- 仅 warning 级失败 → `overall=pass_with_warnings`
- 有 error 级失败 → `overall=needs_review`

## 假检查 vs 真检查

本 Skill 刻意避免"文件存在即可"式假检查：
- 不只看 `figure.svg` 存在，而是解析它、逐个图元反查源数据；
- 不只看"有备注/标注"，而是检查标注内容与数据/需求一致；
- 不只看"导出了 PDF"，而是检查 dpi、色彩空间与字体。
