# 创新证据与边界（innovation_evidence）

逐项说明相对"基础 Agent / 通用绘图库 / 现成模板"的新增能力与价值，并给出可复现的反证。
原则：只陈述本 Skill 真实实现并能现场验证的差异，不夸大为平台评分。

## 创新点 1：图元↔源数据的双向映射与真校验
- **基础方案**：matplotlib/Excel 画图后，图上的柱子无法说清来自源表哪一行哪一列；复核靠肉眼。
- **本 Skill**：`read_source.py` 把每个单元格坐标化(row/col/field/value/unit/flags)；`build_chart.py` 每个图元记录 row/col/field/series/value/sha；`render_svg.py` 把映射写成 SVG `data-*`；`validate_chart.py` 逐图元反查，SVG data-value 必须同时等于 spec 值与源数据对应行值，且源哈希一致。
- **反证**：改 SVG 的 data-value 或 spec 的 value，`value_traceable_to_source` 立即 fail（见 self_test_record 与 negative tests）。

## 创新点 2：图例↔系列 field 自动对齐（含 rename 场景）
- **通用方案**：图例文字与系列靠人工对齐，改名后常错配。
- **本 Skill**：图例项带 `data-series=field`，按 field 与图元系列比对；`rename_series` 只改 display_name 不改 field 映射。校验 `legend_series_aligned` 比对 legend_fields == series_fields 且覆盖所有图元系列。
- **反证**：把图例 data-series 改成不存在的值，`legend_series_aligned` fail。

## 创新点 3：误差线数值溯源 + 含义声明
- **通用方案**：误差线画了但说不清是 SD 还是 SEM，数值与源对不上。
- **本 Skill**：`error_value_traceable` 逐图元核对 SVG data-error ↔ spec error ↔ 源误差列；`error_bar_meaning_declared` 要求 notes/error_field 声明含义。
- **反证**：篡改 spec 某图元 error 为 99.9，`error_value_traceable` fail（实测）。

## 创新点 4：科学实体近形拼写真核对（本版新增）
- **通用方案**：把"实体名写过"当作验证（写死 pass），拼写错误漏检。
- **本 Skill**：`scientific_entities_checked` 用别名表 + 编辑距离≤1 近形检测，从图面全部文字里核对词表实体的错拼（如 EGF-R→EGFR）；旧版写死 pass 的假检查已被替换。
- **反证**：词表含 EGFR，图面写 EGF-R，`scientific_entities_checked` fail（实测）。

## 创新点 5：图例/标注在画布内 + 占位检测（本版新增）
- **通用方案**：只查"文字存在"，图例被画到画布外仍 pass；标题填 TODO 也算"有标题"。
- **本 Skill**：`annotations_within_canvas` 解析所有 text 坐标须在 viewBox 内；`labels_not_placeholder` 拒绝 TODO/示例/空标签。
- **反证**：把某 text 的 y 改到 9999，`annotations_within_canvas` fail；标题改 TODO，`labels_not_placeholder` fail（均实测）。

## 创新点 6：使用增益的客观对照工具（本版新增）
- **通用方案**：增益靠文字自述，无法核验。
- **本 Skill**：`baseline_compare.py` 在同一源数据上生成 naive 基线画法，对照 Skill 产物，从实际文件算 9 维差异；`stability_test.py` 4 图型×2 次验证确定性。
- **反证**：报告含 baseline/skill/improved 逐维度数值与诚实边界声明，可现场复跑。

## 边界与诚实声明
- 本 Skill 保证"图面与源数据/声明一致"，不代替统计学显著性检验是否成立。
- 增益对照工具量化方法能力差异，不伪造平台分数；最终得分由平台固定案例对照白板判定。
- 平台固定案例本地不可得（数据集因本机缺登录态跳过），本地以最小样例 + 自建多图型样例验证能力与真检查有效性。

详见 `SCORE_ALIGNMENT.md` 与 `examples/minimal_example/self_test_record.md`。
