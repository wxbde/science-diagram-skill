# 编辑与版本回退

## 允许的动作（只改图面表达，不改科学事实）
| action | 作用 |
|---|---|
| rename_label | 改节点 display_name（id/kind/来源不变；基因斜体风格保留） |
| set_relation_style | 改边线型（solid/dashed/dotted），不改 relation 语义 |
| set_node_style | 改节点配色/尺寸覆盖 |
| set_legend_label | 改图例文字（不改颜色映射） |
| hide_legend_item | 隐藏某图例项 |
| set_title / set_note | 改标题/图注 |
| set_display_language | 显示语言占位 |
| relayout | 请求重算布局 |

## 禁止的动作（拒绝并记入 edit_report.rejected）
`set_value` / `change_value` / `edit_data`（改数据）、`set_relation` / `change_relation`（改边的科学语义）、`set_kind` / `set_compartment` / `set_species`（改实体属性）、`set_confidence`（改证据强度）、`set_source` / `set_source_sha256`（改来源）。
这些是科学事实，必须由人依据材料确认，不能由编辑指令断言。

## 用法
```bash
python scripts/edit_diagram.py --spec diagram_spec.json --instructions edits.json \
  --out diagram_spec_edited.json --revisions revisions/ \
  --report edit_report.json --diff revision_diff.json
```
每次编辑生成 `revisions/vNNN_spec.json` 快照 + `revision_diff.json`（unified diff）。

## 回退
```bash
python scripts/edit_diagram.py --spec diagram_spec_edited.json \
  --rollback-to v000 --out restored.json --revisions revisions/ \
  --report rollback_report.json --diff rollback_diff.json
```

## 编辑后
把编辑后的 spec 当作最终 spec，重新渲染 SVG/预览与校验（run_pipeline 的 `--instructions` 会自动完成编辑+重渲染）。编辑记录进 version_log 与 Harbor result.json 的 change_records。
