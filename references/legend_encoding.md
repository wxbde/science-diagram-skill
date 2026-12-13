# 图例与数据编码一致性

## 单一色表原则
颜色只在一处定义：`config/style_presets.json` 的 `edge_colors`。
- 图元按 `relation` 的 `color_key` 取色；
- 图例由图中**实际出现的 color_key** 生成（不多不少）；
- 校验 C4 逐项比对图例颜色 == 色表[color_key]，且图例项集合 == 图面 color_key 集合。

因此不会出现"图例说红色是抑制、图面红色却画激活"的自相矛盾。

## 编码通道
| 视觉通道 | 编码 | 来源 |
|---|---|---|
| 边颜色 | 关系类型 | edge_colors[color_key] |
| 端点形状 | 激活/抑制/结合 | interaction_map.markers |
| 线宽 | 证据强度 confidence | line_width.high/low/base |
| 线型 | 低置信/未定方向/募集/转位 | line_style |
| 节点形状/填充 | 实体类型 kind | node[kind] |
| 基因斜体 | gene vs protein | node[kind].italic |
| 跨膜双线 | transmembrane | 节点 transmembrane 标记 |

## 若材料含定量数据
当材料给出表达量/显著性/置信度/时间点，且任务要求编码到图面（如节点大小、颜色深浅）：
1. 在 mechanism 里为每个实体/边写 `value`/`value_label` 与 `encoding`（如 node_size=expression）；
2. 在图例中明确写出映射（如"节点越大=表达越高"）；
3. render_svg/render_preview 需按同一映射施加；
4. 校验会核对图例映射与图面一致。
**没有材料依据的数值不画、不编造**。本 Skill 默认不臆造数值编码；若案例要求，Agent 需先补 mechanism 的 value 字段与图例说明。

## 不确定项
任何 unknown 关系、低置信边、判不出的区室，都在图例或 uncertainties 明示，不用确定性的颜色/端点伪装成已确证。
