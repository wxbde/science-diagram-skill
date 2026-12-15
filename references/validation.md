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
| C20_source_verbatim | 每个图元的 quote（材料逐字原句）在源材料全文逐字出现 | 实体/关系写了出处但原文没有（捏造/张冠李戴） |

## 使用
```bash
python scripts/validate_diagram.py --spec diagram_spec.json --svg figure.svg \
  --export-report export_report.json --source-text material.md \
  --out validation.json --verification verification.json
# 退出码 0=pass, 2=fail
# --source-text 给源材料全文（文件路径或内联文本），启用 C20 逐字原文锚定
```

## 修复原则
校验 fail 时**回到 mechanism.json 修正实体/关系/区室/图例说明**，重跑流水线；不要改校验脚本让它"放过"，也不要手工改 SVG 绕过溯源一致性。校验是"画得对"的最后防线。

## 案例自带 16 点自检（own16rubric）

若案例自带一份 16 点自检表（或要求自查），在机器校验之外逐点核对并在 `result.json` 的 `verification.rubric` 落盘（每点：item / pass / fail / evidence）。16 点模板（每点对应机器检查）：

1. 每个实体有声明类型 → C2/C5（gene 斜体、protein 正体不混用）
2. 基因/RNA 斜体、蛋白/复合物正体 → C5_nomenclature
3. 每个实体有来源或显式 inferred → C2_node_provenance / C5
4. 每条关系有类型+方向+来源（或 inferred）→ C2_edge_provenance / C7
5. 激活/抑制/结合/修饰/转运在视觉上可区分 → C3_edge_semantics
6. 边两端都指向已声明实体 → C18_graph_integrity
7. 受体在膜、配体在胞外、转录因子在核 → C6_compartment
8. 上下游方向正确、无反向流 → C7/C18
9. 分支与反馈环已表达 → C1_structure / C16_feedback_flow
10. 图例列出实际用到的每种箭头与节点形状 → C4 / C15_marker_legend
11. 颜色/大小/线宽编码有图例映射 → C10_data_encoding / C14
12. 图面数值能溯源到来源值 → C10 / evidence_map
13. 交付可编辑 SVG（`<text>`）→ C9_editable
14. PDF（嵌入字体）与 PNG（≥300 dpi）非空 → C8_export
15. 源保留编辑：改一个标签再重导出 → edit_diagram/edit_chart 或 Step 6
16. result.json 完整、状态/不确定/限制诚实 → run_pipeline/harbor_run 的 result 字段

判断性条目（命名是否混用、区室是否对、方向是否颠倒、分支反馈是否到位、标签重导出是否成立）由 Agent/LLM 依材料与图面复核，机器检查负责可核验部分——两者都记入 `verification.rubric`，不互相替代。
