# 校验清单（真校验，非文件存在式）

`validate_diagram.py` 逐项核对，任一 fail 则 overall=fail，产物标 partial。

| 检查 | 内容 | 失败典型 |
|---|---|---|
| C1_structure | spec 含 nodes/edges/legend，SVG 含五图层 | 实体或关系为空 |
| C2_node_provenance | SVG 每节点 data-* 与 spec 逐字段一致 | 改了 SVG 没同步 spec |
| C2_edge_provenance | SVG 每边 data-*（含 source/target/relation/sha）一致 | 端点错连、哈希不符 |
| C3_edge_semantics | relation→marker 符合 interaction_map，SVG marker-end 一致 | 抑制画成箭头 |
| C4_legend_consistency | 图例颜色==色表，图例项==图面 color_key | 图例说红=抑制但图面红=激活 |
| C5_nomenclature | gene 斜体、protein 正体，每实体有 source_ref | TP53 没斜体、实体无来源 |
| C6_compartment | transmembrane 节点在 membrane 泳道且有跨膜标记 | 受体画进胞质 |
| C7_uncertainty | 未知方向边用虚线，有 uncertainties 时图例标待确认 | 臆造方向却画实线 |
| C8_export | PNG/PDF 存在、DPI≥300、CJK 字体可用 | 低分辨率或字体缺失未标注 |
| C9_editable | SVG 无 <image>、用 <text>、图元数==spec | 位图冒充、文字转曲 |

## 使用
```bash
python scripts/validate_diagram.py --spec diagram_spec.json --svg figure.svg \
  --export-report export_report.json --out validation.json --verification verification.json
# 退出码 0=pass, 2=fail
```

## 修复原则
校验 fail 时**回到 mechanism.json 修正实体/关系/区室/图例说明**，重跑流水线；不要改校验脚本让它"放过"，也不要手工改 SVG 绕过溯源一致性。校验是"画得对"的最后防线。
