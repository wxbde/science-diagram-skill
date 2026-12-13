# 通路方向与拓扑布局

## 泳道 = 层级（生物机制图）
自上而下：`extracellular → membrane → cytoplasm → nucleus → other → unknown`（见 `config/compartments.json`）。泳道顺序本身就是机制结构：配体在胞外、受体在膜、信号转导在胞质、转录响应在核内。

## 泳道 = 阶段/模块（通用示意图）
通用流程图/结构图/概念图的泳道名**取自材料**（如「上游/中游/下游」「阶段一/二/三」「模块A/B」），写到实体的 `compartment` 字段，不要套用上面的生物区室预设。`build_diagram.py` 会渲染任何出现在 `compartment` 里的泳道（含材料自带泳道，不止生物预设）。

## 三条硬规则
1. **跨膜受体在 membrane 泳道**，标 `transmembrane=true`，画跨膜双线标记；不得画进 cytoplasm。例：EGFR 在膜泳道，其下游 GRB2 在胞质，二者用跨膜边连接。
2. **核内事件在 nucleus 泳道**；入核用 translocation 边（ERK→ELK1）。不要把胞质 ERK 直接画成核内 ERK。
3. **方向由左→右**：全局列布局按主通路（最长 forward 链）分配列号，跨泳道节点在同列垂直对齐，读者一眼看出上游在左、下游在右。

## 全局列布局算法（build_diagram.py）
- 求主链：从入度 0 节点出发，沿 forward 且非 feedback 的边走最长路径。
- 主链节点按序占列 0..N；旁支（不在主链）按材料原顺序附加列。
- x 由列号决定（所有泳道共享列），y 由泳道中心决定。
- 同泳道边：源右边界→目标左边界的水平线；跨泳道边：源底/顶边界→正交折线→目标边界；反馈边：外侧弧线。

## 反馈环
`feedback=true` 的边走外侧弧（bow=34px），避免与主路径重叠造成误读。负反馈用 inhibition + T 形端点，正反馈用 activation + 箭头，通用图的回环可用 causal/temporal/upstream_downstream + 箭头，均在 evidence 标注。

## 旁支过多
若旁支与主干混入同一泳道造成拥挤，可让旁支占更右的列（默认行为）；仍不可读则标 partial 并在 uncertainties 说明，不为美观牺牲科学正确性。
