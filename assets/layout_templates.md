# 布局模板（Layout Templates）— 可复用拓扑骨架

`build_diagram.py` 用"全局列布局"自动生成坐标：主通路按最长 forward 链从左到右排列，跨室连线成竖向/斜向，旁支附加右侧列。以下模板说明各类拓扑如何由 mechanism 的 relations 触发，任何人可按此构造新案例的 mechanism.json。

## 泳道（自上而下 = 层级）

`config/compartments.json` 定义顺序：extracellular（胞外）→ membrane（膜）→ cytoplasm（胞质）→ nucleus（核内）→ other → unknown。
实体靠 `compartment` 字段落到对应泳道；跨膜受体必须 `compartment=membrane` 且 `transmembrane=true`。

## 模板 A：线性通路

```
[胞外] L
          ↓ binding
[膜]   R (transmembrane)
          ↓ activation
[胞质] M1 → M2 (phosphorylation)
          ↓ translocation
[核内] TF → GENE (expression)
```
mechanism：entity 按上表填 compartment；relations 串成单链，direction 全 forward。
关键：核内事件用 translocation 边表示入核，不把胞质形式直接画进核。

## 模板 B：并行分支

```
[膜]   R
        ├─activation→ X ─┐
        └─activation→ Y ─┴→ Z (expression)
```
mechanism：R→X、R→Y 两条 forward；X→Z、Y→Z 汇聚。
布局：X/Y 在同列不同行或相邻列，Z 在下游列；两条边端点同为 arrow。

## 模板 C：反馈环

```
A →activation B →activation C
↑                    │
└──── inhibition ────┘  (feedback=true)
```
mechanism：C→A 边设 `feedback=true` + relation=inhibition + marker=tbar。
布局：反馈弧走外侧 bow 偏移，不与 A→B→C 主路径重叠。`stability_test.py` 已覆盖此类。

## 模板 D：多区室 + 未知方向

```
[胞外] L →binding R[膜] →phosphorylation M[胞质] →translocation N[核]
                                  M ⇢ N  (unknown，虚线待确认)
```
mechanism：方向判不出的边设 `direction=unknown` + `color_key=unknown` + marker 灰；
`uncertainties` 写明"关系方向材料未明确"。校验 C7 要求 SVG 含"待确认"提示。

## 设计原则

1. **主链最长化**：`_main_chain` 只走 forward 非 feedback 边，取入度 0 起点的最长路径作主干，保证左→右流向。
2. **旁支右置**：非主链节点按原顺序附加右侧列，不打断主干。
3. **端点语义优先**：relation→marker 由 interaction_map 固定，校验 C3 保证激活不会被画成抑制。
4. **标签避让**：同泳道短边标签移到节点下方空白区，跨泳道标签放折线中点，白底衬防压线。
5. **可读性上限**：实体过多时列宽缩小、节点宽自适应；仍不可读则 status=partial 并说明。
