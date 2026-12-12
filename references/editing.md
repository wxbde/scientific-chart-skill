# 编辑指令参考

编辑指令文件为 JSON：`{"instructions": [ {...}, ... ]}`。每条指令含 `action` 与参数。按顺序应用，每条生成一个版本快照。

## 支持的动作

| action | 参数 | 作用 |
|---|---|---|
| `set_title` | `value`: 字符串 | 改图标题（只改显示，不动数据） |
| `set_x_label` / `set_y_label` | `value`: 字符串 | 改轴标签/单位 |
| `set_note` | `value`: 字符串 | 改图注（spec.notes） |
| `set_footnote` | `value`: 字符串 | 改脚注（叠加到图底部） |
| `set_style_preset` | `value`: default/nature/cell | 套用期刊样式预设 |
| `set_palette` | `value`: 颜色数组或单色 | 覆盖配色 |
| `set_significance` | `value`: 字符串 | 设置显著性标记文本 |
| `set_sample_size` | `value`: 字符串 | 设置样本量文本 |
| `require_significance` | `value`: true/false | 开启/关闭显著性标注校验 |
| `require_sample_size` | `value`: true/false | 开启/关闭样本量校验 |
| `drop_series` | `value`: 系列字段名 | 删除一个系列（连同其图元） |
| `rename_series` | `from`/`to` | 改图例显示名（field 不变，映射保留） |
| `change_chart_type` | `value`: 图型 | 改图型（bar/line/scatter/heatmap...） |
| `set_value_columns` | `value`: 列名数组 | 换数值列（重建图元映射，仍指向源列） |

## 禁止的动作

任何直接改数值的动作（`set_value` / `change_value` / `edit_data` / `overwrite_value` / `fake_value`，或含 `value` 且不含 `column` 的 action）会被拒绝，原因写明"禁止直接改数值（篡改数据）"。这是科研诚信底线：图可以改样式与标注，但数值必须来自源数据。

## 版本链与回退

- `revisions/v000_spec.json`：编辑前的原始 spec
- `v001`~`vNNN`：每条指令应用后的 spec
- `revision_diff.json`：每个版本的 `changed_keys` 与 unified diff
- 回退：`python scripts/edit_chart.py --spec <spec> --dataset <dataset> --out-dir <run> --rollback-to vNNN`

## 编辑不破坏溯源

编辑只改样式/标注/映射。`rename_series` 只改图例显示名（`display_name`），`field` 仍是源列名，图元 `row/col/value/source_sha256` 不变，`edit_report.json.source_mapping_preserved` 为 true。
