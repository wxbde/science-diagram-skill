# 图元库（Glyph Library）— 可复用图元与语义对照

本库把"生物学语义 → 图元视觉"的映射固化成他人可直接复用的规范。所有图元在 `render_svg.py` / `render_preview.py` 中实现，配置在 `config/style_presets.json` 与 `config/interaction_map.json`。复用者无需重画，只需按 mechanism 数据字段调用。

## 1. 实体图元（节点）

| kind | 形状 | 填充/描边 | 字体 | 语义与使用场景 |
|---|---|---|---|---|
| gene | 椭圆 | 蓝系 `#EAF2FB` / `#2E6F9E` | **斜体** | 基因（如 FOS）；基因名按物种规范书写，斜体区分于蛋白 |
| protein | 椭圆 | 红系 `#FDEDEA` / `#C6533F` | 正体 | 蛋白（如 EGFR、RAF）；默认实体类型 |
| complex | 圆角矩形 | 紫系 `#EFE9F7` / `#7B5EA7` | 正体 | 复合物（如 PI3K 复合物）；成员另立节点 |
| cell_type | 矩形 | 绿系 `#E9F5EC` / `#3F8F57` | 正体 | 细胞类型（如 T 细胞） |
| compartment | 矩形 | 灰 `#F1F1F1` / `#777` | 正体 | 亚细胞区室标注节点 |
| small_molecule | 菱形 | 黄 `#FFF6DA` / `#B8901F` | 正体 | 小分子（如 PIP3、ATP） |

**跨膜标记**：`transmembrane=true` 的节点（必须落在 membrane 泳道）在框下方画虚线双线 `data-transmembrane-mark`，表示受体跨膜。

## 2. 关系统一图元（边）

| relation | 端点 marker | 线型 | 颜色 key | 含义 |
|---|---|---|---|---|
| activation | arrow（箭头） | 实线 | activation | 激活/促进/上调/诱导 |
| inhibition | tbar（T 形） | 实线 | inhibition | 抑制/阻遏/下调/阻断 |
| binding | none（无向） | 实线 | binding | 结合/相互作用/形成复合物 |
| phosphorylation | arrow | 实线 | modification | 磷酸化 |
| ubiquitination | arrow | 实线 | modification | 泛素化 |
| recruitment | arrow | 虚线 | recruitment | 募集/招募 |
| translocation | arrow | 虚线 | translocation | 转位/转运/入核 |
| expression | arrow | 实线 | expression | 表达/转录调控 |
| unknown | 灰端点 | 点线 | unknown | 关系或方向待确认（不臆造） |

**反馈环**：`feedback=true` 的边走外侧弧线，线宽取 feedback 预设，不与主路径重叠。

## 3. 数据编码图元

| 视觉通道 | 数据字段 | 值域配置 | 溯源要求 |
|---|---|---|---|
| 节点大小缩放 0.82–1.30 | `data.expression` | min/max_value | `data_source.expression` 必填材料原句 |
| 节点填充深浅（浅→深） | `data.significance` | max_p/min_p | `data_source.significance` 必填材料原句 |
| 边线宽 | `confidence` | high/low | confidence 来自证据强度判定 |

无数据的节点退回 kind 默认填充与基准尺寸——**不臆造数值**。带编码的图例由同一配置生成，`validate_diagram.py` 的 C10 逐节点核对图例-图面-数据一致且数值有来源。

## 4. 图层结构（可编辑源）

SVG 固定五层：`layer_title` / `layer_lanes` / `layer_edges` / `layer_nodes` / `layer_legend`。每个图元带 `data-*` 溯源属性。在 Inkscape / Illustrator / draw.io 中按层选择、改单个 `<text>` 标签即可重新导出，其余语义属性保留。
