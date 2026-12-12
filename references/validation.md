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
