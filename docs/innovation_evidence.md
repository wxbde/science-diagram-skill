# 创新证据：能力边界与相对价值

本文件逐项说明本 Skill 相对"基础 Agent 直接画机制图"与"现有通用绘图方案"的新增能力、方法改进及证据。**不虚报平台分数**，只给可复核的能力边界与本地实测证据。

## 创新点 1：机制文字 → 图元与边的结构化映射

- **基础 Agent 现状**：读一段机制文字，把名词平铺成节点、随意连线，关系常画错（激活画成抑制）、上下游颠倒。
- **本 Skill**：`extract_mechanism.py` 按 interaction_map 做"关系词→边语义"判定，按分句判定关系、动词优先于定语、处理否定句与定语陷阱；产出 entities/relations/uncertainties 三段式 mechanism。v3.4.0 起加入**实体 kind 上下文判定**（全大写拉丁名在机制语境默认蛋白，仅"基因/gene/mRNA"语境判 gene）、小分子识别、状态前缀剥离、手段状语源/靶修正、同名基因/蛋白不合并、药物干预识别。
- **证据**：最小样例中"激活的 EGFR 募集 SOS"正确判为 recruitment（非 activation）；"PTEN 去磷酸化 PIP3 抑制 AKT"判为 inhibition 且取主干 PTEN→AKT（非 PTEN→PIP3）；"SOS 促进 RAS 由 GDP→GTP"判 activation（非 binding）；"MEK 抑制剂阻断 MEK→ERK"判药物→MEK inhibition（非 MEK 抑制 ERK）。EGF-MAPK 规则候选 8 条关系全部语义正确，候选直跑 19/19 通过。剩余规则局限在 SKILL.md 明示须由 Agent 复核。
- **边界**：规则抽取是候选，最终实体/关系由 Agent 依据材料确认；本 Skill 不替代科学判断（题目明确 scientific judgement remains native/LLM Judge）。

## 创新点 2：箭头类型的语义判定 + 可区分端点

- **新增能力**：9 类关系映射为可区分端点（箭头/T形/无向/虚线/灰端点），`validate_diagram.py` C3 逐边核对 relation↔marker，激活错画成抑制会被判 fail。
- **证据**：C3 端点语义校验实测通过；feedback 弧走外侧不压主路径；unknown 边强制虚线图例。
- **边界**：只保证"图面端点与声明的 relation 一致"，relation 是否正确仍依赖上游复核。

## 创新点 3：区室与跨膜位置约束布局

- **新增能力**：泳道自上而下=胞外→膜→胞质→核；跨膜受体必须落 membrane 且画跨膜标记（C6 校验）；全局列布局让主通路左→右、跨室连线竖向对齐。
- **证据**：`stability_test.py` 4 类拓扑（线性/分支/反馈环/多区室）×2 次运行 4/4 通过，含重复确定性；最小样例目视检查主链方向、跨膜标记、核内事件位置正确。
- **边界**：布局传达层级但不替代材料证据；材料未给定的分支汇合点写入 uncertainties，不臆造连接。

## 创新点 4：图例与数据编码一致性校验

- **新增能力**：颜色/端点/节点大小/填充深浅由统一色表与 data_encoding 配置驱动，图例只列实际使用的编码；`validate_diagram.py` C10 逐节点核对图例-图面-数据一致，且**数值必须有材料来源**，无来源数值判 fail。
- **证据**：带数值样例 C10 pass（4 节点编码、图例/图面/数据一致）；故意删除某节点 data_source 后 C10 fail 并列出具体实体与字段——证明是真校验非空转。
- **边界**：无数据的节点用默认样式，不臆造数值；值域外数据夹到边界并记入 encoding_report。

## 创新点 5：可编辑源文件自动生成 + 导出校验

- **新增能力**：原生 SVG 五图层、每个图元带 data-* 溯源，不嵌位图不转曲；PIL 零绘图库依赖渲染 300dpi PNG/PDF；C8/C9 校验导出分辨率、CJK 字体、可编辑性。
- **证据**：`edit_diagram.py` 支持 10 类编辑动作、禁止改科学事实、版本快照+diff+回退实测通过；**`chart/edit_chart.py` 在图表侧同样拒绝改数值/误差/字段/单位/来源/图型（`edit_report.rejected_detail`）**；SVG 改标签后其余语义属性保留。
- **边界**：复杂版式（如多亚基复合物超级结构）需人工在矢量编辑器微调，Skill 保证语义可编辑与可核验。

## 创新点 6：候选→复核→定稿的 LLM 判断通道（v1.2.0）

- **新增能力**：题面明确 "scientific judgement remains native/LLM Judge"。`review_curate.py` 把规则抽取候选变成可复核工作表：每条附材料证据原句 + 自动高亮的易错 `risk_flags`（binding 却含"促进"、activation 却含"磷酸化"、方向未定、旧名归一、同名基因/蛋白等）；Agent 逐条 confirm/correct/reject 后 `apply` 定稿，**改 relation 自动重算 marker/线型/配色**，逐条写 `curation_log.json`。基础 Agent 直接照规则抽取画会误判且无差异可查，这是本 Skill 独有的能力。
- **证据**：实测把误判的 e004 activation 更正为 recruitment，端点自动变 arrow/dashed/recruitment、误抽关系被 reject、14/14 校验通过；curation_log 逐条记录 from/to/reason/evidence。
- **边界**：复核判断由 Agent/LLM 依材料做出，Skill 不代替科学判断、不臆造关系；无证据时保留 unknown。

## 创新点 7：异常处理从文字声明升级为真检查（v1.2.0）

- **新增能力**：C11 同名基因/蛋白歧义、C12 数值与来源文本矛盾（含上/下调方向）、C13 节点重叠/元素过多，把题面"异常处理"中三类原本只写在文档里的处置变成可执行校验，失败即标 partial 并给出具体项。
- **证据**：三项反例（同名 STAT1 gene+protein、expression=3.8 来源写"下调 9.9 倍"、两节点完全重合）分别被 C11/C12/C13 判 fail。
- **边界**：仅拦截可形式化检查的异常；领域语义矛盾仍由 Agent 复核。

## 创新点 8：图例-图面-数据三者自洽的可执行校验（v1.3.0）

- **新增能力**：题面反复强调"图例、颜色映射与图形本身是否自洽""线宽→置信度映射三者一致""端点样式可区分""字体可替换""反馈环走向"。通用绘图库只画不校验；本 Skill 新增 C14 线宽-证据强度一致（边 `data-line-width-key` ↔ stroke-width ↔ style 配置 ↔ 图例线宽项）、C15 端点样式图例覆盖、C16 反馈环弧线+线宽、C17 字体栈可替换、C18 图结构完整（边端点指向存在实体）。`render_svg.py` 把 `marker_legend` 真正画进图例层并新增线宽图例。
- **证据**：五项反例分别被抓——边 stroke-width 篡改为 5.5→C14 fail；图例删 tbar 端点→C15 fail；feedback 边改直线→C16 fail；字体改单一非通用字体→C17 fail；spec+SVG 同步改悬空端点→C18 独立抓到（C2 因两者一致而 pass，只有 C18 能抓）。
- **抽取 bug 修复**：手段状语"通过去磷酸化 PIP3 抑制 AKT"由误判 phosphorylation 改判 inhibition（12 组用例含不误伤项全通过）；复核改 relation 同步重算 confidence→线宽随之自洽。
- **边界**：自洽性只保证"图上声明与图面/数据一致"，科学判断（relation 是否正确）仍由 Agent 依材料复核。

## 创新点 9：逐字原文锚定（C20）+ 否定句/被动句语义修正（v3.7.0）

- **新增能力**：把"scientific judgement remains native/LLM Judge"里最关键的"这条论断是否真的在材料里"从 LLM 主观判断下沉为**机器逐字核验**。每个 entity/relation 携带 `quote`（材料逐字原句），`validate_diagram.py` C20 把 quote 去引注/全角转半角/标点空白后比对源材料全文，捏造/张冠李戴直接 fail。配合 `harbor_run.py` 复核硬闸（规则抽取未复核定稿、或全缺 quote 时标 partial）——规则候选不再能冒充定稿。
- **否定句语义修正**：`_has_negation` 在关系动词前检测否定词（不/并不/未/无法…），"PTEN 不激活 AKT"不再画成 activation、"RAS 并不抑制 RAF"不再画成 inhibition，降级 unknown 并注明"否定句"。
- **被动语态方向修正**：`_is_passive`/`_source_target_passive` 识别"ERK 被 MEK 磷酸化"与"ERK is phosphorylated by MEK"，施动者作 source——修复前方向画反（ERK→MEK）或整条边丢失。
- **复核 quote 同步**：`review_curate` 白名单加入 quote、make-sheet 展示 quote；复核改语义字段未同步 quote 时 uncertainty 明确 flag"锚点可能失配"。
- **证据**：C20 坏例（quote 写成原文没有的句子）fail、逐字命中 pass；否定句→unknown（非 activation/inhibition）；被字句/英文被动方向 MEK→ERK；改 relation 未同步 quote→flag。`negative_controls_test.py` 26 项全部 pass，最小样例端到端 20/20（23 处 quote 逐字命中）。
- **边界**：C20 只核验"引用是否逐字在材料"，"引用是否真的支撑这条边"仍由 LLM 复核（quote 同步 flag 负责暴露失配）；并列源/靶、名词化、纯中文实体分词是已知边界，见 SKILL.md 与 CHANGELOG。

## 相对增益的可验证性

`baseline_compare.py` 在**同一 mechanism** 上生成 naive 基线（平铺成圈/同色箭头/无区室图例溯源）与本 Skill 产物，从实际文件计算 8 个维度的客观差异，输出 `compare_report.json`。**`chart/baseline_compare.py` 在图表侧同样生成 8 维 naive 对照（数值溯源率/误差棒覆盖/单位/图例-系列对齐/轴-数值一致/可编辑可溯源/导出合规/源版本哈希），由 `chart/run_pipeline.py` 自动生成**。最小样例实测：Skill 在实体溯源率、关系语义种类、端点种类、区室、图例一致、可编辑可溯源、数值溯源、不确定性标注 8 个维度全部优于基线。`efficiency` 字段另行量化人工操作减少估计（约 29 项）、真实流水线耗时与复核/编辑计数，诚实标注为估计值非平台工时。

**诚实声明**：以上为方法能力差异的本地证据，用于"增益可验证性"；质量增益、效率增益的最终分数由平台用固定案例与对照白板判定，本 Skill 不提供也不伪造平台分数。
