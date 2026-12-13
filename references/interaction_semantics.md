# 相互作用语义

## 核心原则
一条边就是一句科学论断。"促进"画成箭头、"抑制"画成 T 形端点、"结合"画成无向线、"包含"用菱形端点（标在容器端）——端点画错等于给出错误论断。判不出就画成 unknown（虚线灰端点 + 图例"待确认"），绝不默认激活或默认方向。

## relation → 端点/线型/颜色
完整映射见 `config/interaction_map.json`。要点（生物机制图）：

- activation（激活/促进/上调/诱导）：箭头，activation 色（蓝）。
- inhibition（抑制/下调/阻断）：T 形端点，inhibition 色（红）。
- binding（结合/互作）：无向，binding 色（灰）。
- phosphorylation / ubiquitination：箭头，modification 色（紫）。
- recruitment（募集/招募）：箭头 + 虚线，recruitment 色（橙）。
- translocation（转位/入核）：箭头 + 虚线，translocation 色（青）。
- expression（表达/转录）：箭头，expression 色。
- unknown：虚线 + 灰端点，图例标"待确认"。

通用示意图（科研流程/结构/概念）另有五类通用关系：

- containment（包含/由…组成/分为）：**菱形端点，标在容器端（源端）**，containment 色（紫）。
- parallel（并列/并行/同时）：无向，parallel 色（金）。
- upstream_downstream（上游/下游/先于）：箭头，upstream_downstream 色（深青）。
- causal（导致/引起/进而/从而）：箭头，causal 色（红橙）。
- temporal（然后/随后/接着/继而）：箭头，temporal 色（靛蓝）。

## 常见误判（必须复核）
1. **定语当谓语**："激活的 EGFR 通过 GRB2 募集 SOS"——"激活的"修饰 EGFR，主关系是 EGFR→GRB2 的 recruitment，不是 activation。
2. **否定句的句尾词**："PTEN 抑制 AKT 的活化"——主关系 inhibition，不能被"活化"带成 activation。
3. **双重关系**："EGF 结合 EGFR，诱导其磷酸化"——两条边：binding（EGF–EGFR）+ phosphorylation（EGFR 自磷酸化，或 EGFR→下游）。
4. **药物干预**："MEK 抑制剂阻断 MEK→ERK"——inhibition 边 + uncertainty 注明外源干预。
5. **无向 vs 有向**：材料只说"A 与 B 相互作用/结合"→ binding 无向；说"A 激活 B"→ activation 有向。不要给结合边乱加箭头。
6. **包含 vs 并列（通用图）**："A 包含 B、C"是 A→B、A→C 两条 containment（菱形在 A 端）；"B 与 C 并列"是 B–C 的 parallel（无向）。不要画成一条边串三个点，也不要把包含画成并列。
7. **上下游 vs 因果/时序（通用图）**：材料说"A 是 B 的上游/下游"→ upstream_downstream；说"A 导致 B"→ causal；说"A 完成后随后做 B"→ temporal。三种都画箭头但颜色/图例不同，不要一律当"流程箭头"。

## 方向（direction）
- forward：材料有明确上下游/层级词（上游、受体、配体、胞外 → 下游、核内、效应），或实体区室/泳道层级可推出（膜→胞内→核；上游泳道→下游泳道）。
- reverse：材料明确反向（如"负反馈 X 抑制上游 Y"，此时用 feedback=true + 相应关系，方向按边实际指向）。
- unknown：两者皆无。图例明示待确认。

## 证据强度（confidence）
high/medium/low；low 的边用更细线宽，并在 uncertainties 说明证据弱点。不要把推断当 high。
