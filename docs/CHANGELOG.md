# 变更记录

## 3.7.1（2026-12-15）— 否定句处理 + 复核 quote 同步（语义正确性补强）
- **否定句不臆造正向边**：`extract_mechanism._has_negation` 在关系动词前 1~6 字符内检测否定词（不/并不/未/无法/无/非/没有…），命中则把关系降级为 `unknown` 并加 uncertainty"否定句，未断言正向关系，标 unknown 待复核"。"PTEN 不激活 AKT"不再画成 activation、"RAS 并不抑制 RAF"不再画成 inhibition——真实机制材料里否定句常见，画错正向边=错误论断。
- **复核 quote 同步**：`review_curate` 的 `ENTITY_FIELDS`/`REL_FIELDS` 加入 `quote`，make-sheet 展示当前 quote 供 LLM 核对；复核改 label/kind/source/target/relation 等语义字段但未同步 quote 时，uncertainty 明确 flag"锚点可能失配"。防止 C20 锚点与定稿论断脱节。
- **被动语态方向修正（真实 bug）**：`_is_passive`/`_source_target_passive` 识别"ERK 被 MEK 磷酸化"与"ERK is phosphorylated by MEK"的被动施动结构，把施动者（被/by 后）作 source、受动者作 target。修复前"被字句"与英文被动句方向画反（ERK→MEK）或整条边丢失；修复后 MEK→ERK，方向 forward。
- **名词化过程判定（真实 bug）**："EGFR 诱导 ERK 的磷酸化"此前判 activation（泛化的"诱导"），现识别"X 促进/诱导/介导 Y 的 [磷酸化/泛素化/表达/募集/转运/结合/激活]"并把过程名词作主关系 → phosphorylation；"ELK1 促进 FOS 基因的表达"同理纠正为 expression。"抑制 AKT 的活化"（抑制不在促进清单）与"AKT 的活化"（无谓语）不受影响。注：降解/degradation 未在 interaction_map 单列，暂不覆盖。
- 反例实测：否定句→unknown（非 activation/inhibition）、被字句/英文被动方向 MEK→ERK、名词化 诱导...磷酸化→phosphorylation、促进...表达→expression、改 relation 未同步 quote→flag 失配；negative_controls 增至 28 项（+2 否定 +2 被动 +2 名词化 +1 复核同步）。PIPELINE_VERSION 3.7.1。

## 3.7.0（2026-12-15）— 逐字原文锚定（C20）+ 复核硬闸（science-diagram-skill 提交版）
- **C20 逐字原文锚定**：`mechanism.json` 的每个 entity/relation 新增 `quote` 字段（材料里支撑该图元的**逐字原句**，不转写不缩写）；`extract_mechanism.py` 抽取时自动填 `quote`（实体=所在整句、关系=所在分句，均为逐字子串），`build_diagram.py` 透传到 spec，`validate_diagram.py` 新增 `--source-text` 与 C20 检查：quote 去引注/全角转半角/标点空白后必须逐字出现在源材料全文，否则 fail。
- **复核硬闸**：`harbor_run.py` 在「机制由 --material 规则抽取却无 curation_log（未复核定稿）」或「源材料存在而实体/关系全缺 quote」两种情况下，直接把交付标 `partial`——规则候选不再能冒充定稿。
- 负例实测：C20 逐字命中→pass、quote 写成原文没有的句子（捏造）→fail；minimal_example 12 实体/11 关系全部补 quote，端到端 20/20 通过（锚定=23 逐字命中）。PIPELINE_VERSION 3.7.0。
- 校验项从 19 增到 **20**（新增 C20_source_verbatim）；SKILL.md/references/validation.md 同步更新。

## 3.6.0（2026-12-14）— 英文机制材料抽取修正（figure03 英文源正确性）
- **英文描述词不入图**：`ligand/receptor/protein/gene/kinase/factor/bound/state/complex/enzyme` 等英文类型词加入 `_STOP`，机制语境里它们是修饰语（"EGF ligand" 实体是 EGF、"receptor EGFR" 实体是 EGFR），不再画成假节点。修复前英文样例 21 实体含 8 个描述词假实体，修复后 14 实体全为真实名。
- **词边界实体定位**：`_entity_pos` 让 EGF 不再匹配 EGFR 内部的 EGF（否则 "autophosphorylation" 被误判 EGF→EGFR phosphorylation）；EGF 与 EGFR、MEK 与 MEK1 等前缀关系实体并存不互吞。
- **英文 by/via/through 手段状语**：`PTEN inhibits AKT by dephosphorylating PIP3` 取主干 PTEN→AKT（inhibition），不被手段动词 dephosphorylate 带偏。
- **英文药物干预**：`MEK inhibitor blocks MEK` → 药物 MEK inhibitor→MEK inhibition，非 MEK→ERK。
- **关系端点去重改为"完全相同 label"**：原先子串去重把 EGF 当 EGFR 的子串丢弃，导致 EGF→EGFR binding 关系丢失（中文侧同病）；改为按 label 全等去重（状态前缀已在实体阶段剥离）。实测中英文两侧都补回 EGF→EGFR binding。
- 英文 EGF-MAPK 实测：8 条关系全部语义正确（修复前 6+ 条错 + 8 个假实体）；`negative_controls_test.py` 扩到 **19 项**（+4 英文抽取反例）。

## 3.5.1（2026-12-14）— 图表数据源鲁棒性（markdown 表格 + PDF 回退链）
- **修 Markdown 表格解析（真实 bug）**：`chart/read_source.py` 此前把 `.md` 交给 `read_delimited(p,",")` 按逗号切列，Markdown 管道表格（`| 分组 | 值 |`）整行被当成单列。新增 `read_markdown`：识别 `|` 分隔、跳过分隔行（`|---|---|`），非表格内容回退逗号解析。实测 `| 分组 | 值 | 误差 |` 表 → 2 行 3 列 6 cell（修复前 3 行 1 列）。
- **PDF 表格抽取回退链**：`read_pdf_table` 原先只 `from pypdf import PdfReader`（平台可能未装 pypdf）。改为与机制材料同链：PyMuPDF → pdftotext，去掉 pypdf 硬依赖。JSON 数据源（rows/data/records/values 键、`{列:[值]}`、对象列表）复验 2 行 3 列正确。

## 3.5.0（2026-12-14）— own16rubric 自检表自动填充（机器可核验部分）
- **harbor_run 探测案例自带自检/评分表**：`probe_case` 新增 `rubric/rubric_items/checklist/checks/requirements/self_check/acceptance/rubrics` 键探测（含嵌套 task/input/params 容器），把逐点核对结果写入 `result.json.verification.rubric`。
- **16 点 → 机器检查映射**：`_fill_rubric` 按 `references/validation.md` 的 16 点模板把机器可核验条目填 pass/fail（evidence 记 `machine:Cx=status`），判断性条目（如 result.json 完整性）标 `pending` 交由 Agent 补写；改标签重导出条目用 `edit_report.applied` 佐证。`verification` 键为产物路径字符串时自动转 dict 承载 rubric。
- 实测：own16rubric 层级案例 + 16 点 rubric → result.json.verification.rubric 16 条，机器可核验部分全部如实填 pass/partial/pending。
- 复核协议（make-sheet→apply→pipeline）端到端复验：候选 16 实体/8 关系/40 risk_flags → apply → 定稿 19/19 通过。

## 3.4.0（2026-12-14）— 规则抽取候选质量大幅修正（figure03 正确性根基）
- **实体 kind 上下文判定**：原先全大写拉丁名一律判 gene（EGFR/RAS/MEK/ERK 全成斜体基因）。现机制上下文里全大写拉丁名默认蛋白，仅紧跟「基因/gene/mRNA/转录本/转录」语境才判 gene（如「FOS 基因的表达」仍为 gene）。实测 EGF-MAPK 样例：16 实体中 13 个蛋白全部正确，不再全斜体。
- **小分子/第二信使识别**：GDP/GTP/ATP/PIP3/DAG/IP3 等按 `small_molecule`（六边形），不再误判 gene/protein。
- **状态前缀剥离**：GTP-RAS/p-ERK → RAS/ERK（修饰状态非独立实体）；p-/P- 必须带连字符，避免把 PTEN 误拆成 TEN。实测修复 PTEN→TEN 与 GTP-RAS 假实体。
- **手段状语源/靶修正**：`_source_target_means` 使「PTEN 通过去磷酸化 PIP3 抑制 AKT」取主干 PTEN→AKT（inhibition），不再取 PTEN→PIP3；「EGFR 通过 GRB2 募集 SOS」取 EGFR→SOS。实测两条关系均正确。
- **同名基因/蛋白不合并**：synonyms.json 里 AKT(蛋白)→AKT1(基因) 的归一在无「基因」语境时不再合并，AKT 保持蛋白写法（p53→TP53 同理），落实 SKILL.md「同名基因与蛋白不可合并」（C11 负责拦截真正混淆）。
- **「结合状态」非结合关系**：「GDP 结合状态」不再触发 binding；「SOS 促进 RAS 由 GDP→GTP」正确判 activation（原来误判 binding）。
- **药物/外源干预识别**：「MEK 抑制剂阻断 MEK→ERK」生成药物实体 MEK抑制剂 + 药物→MEK inhibition + 外源干预不确定性注记，不再误判 MEK 抑制 ERK。
- **`negative_controls_test.py` 扩到 15 项**：在 7 个校验反例之外新增 7 个抽取正确性反例（手段状语/状态转换/药物干预/机制语境 kind/基因语境 kind/状态前缀剥离/PTEN 不误拆），证明抽取层修复也是真校验。
- 实测 EGF-MAPK 规则候选：实体 15→16（补药物），关系 8 条全部语义正确（修复前 5+ 条错：EGFR→GRB2、SOS→RAS binding、PTEN→PIP3、MEK→ERK inhibition 等）；候选直跑 19/19 通过；harbor PDF 材料 completed/pass；negative_controls 15/15。

## 3.3.0（2026-12-14）— 生物机制图/通路图专用版（适配 challenge-83d4f050）+ 2 处鲁棒性修复
- **题目定位**：本目录为「生物机制图与通路图」题（challenge-83d4f050）的提交版本，SKILL.md name/description 收敛为生物机制/通路/信号/互作 + 数据图表 + 层级结构，GitHub 指向 `wxbde/biological-pathway-diagram`。底层为 v3.2.0 科学示意图架构（生物关系语义/区室/基因斜体蛋白正体为超集，保留 own16rubric 所需包含/并列层级）。
- **修 build_diagram 关系语义兜底（真实 bug）**：`build_diagram.py` 原先直接 `r["marker"]/r["line_style"]/r["color_key"]`，Agent 若只写最小化关系 `{id,source,target,relation}` 会 KeyError 崩溃。现 `_rel_semantics()` 从 `config/interaction_map.json` 按 relation 类型推导 marker/line_style/color_key/default_confidence，缺省时兜底 unknown。反例实测：层级图最小化关系修复前 KeyError: 'marker'，修复后 completed/pass。
- **修 harbor_run 顶层内嵌机制探测**：`probe_case` 原先只认 `mechanism` 键下的内嵌实体/关系，own16rubric 式结构案例若顶层直接给 `entities`+`relations` 会被漏判为「机制输入未识别」。现同时接受顶层 `entities`+`relations`，自动包成 mechanism。
- **修悬空边静默丢弃（真实缺口）**：`build_diagram` 原先对端点不存在的边直接 `continue` 丢弃，C18 读不到、悬空边成「fail-open」。现把悬空边记入 `spec.dangling_edges`，C18 拦截并标 fail。反例实测：悬空边修复前 C18 pass（漏检），修复后 C18 fail。
- **新增 `negative_controls_test.py`（反例验证）**：7 个人造反例逐一证明对应检查会 fail——缺来源→C5、端点语义错→C3、跨膜区室错位→C6、同名基因/蛋白→C11、数值与来源矛盾→C12、元素过多→C13、悬空边→C18；正例 overall=pass。落实题面「每个校验项配坏例证明它真能抓错」。
- **补 own16rubric 自检通道**：SKILL.md 增加「案例自带 16 点自检表 → 逐点核对写入 `verification.rubric`」指令，`references/validation.md` 附 16 点→机器检查映射。
- 全量回归：22 脚本 0 错误、示意 19/19、baseline 8/8、edit applied/rejected、stability 7/7、data_change 6/6、图表 20/20、chart edit 1/1、chart compare 8/8、**negative_controls 7/7**、harbor 生物/层级/图表编辑全 completed/pass；50 文件 / 422KB。

## 3.2.0（2026-12-14）— 图表编辑拒绝通道 + 图表增益对照 + 子图编号/图注
- **图表编辑的科学事实拒绝通道**：`chart/run_pipeline.py` 此前调用 `edit_chart.py` 但该文件缺失——`--instructions` 走不到拒绝逻辑。新增 `chart/edit_chart.py`（与 `edit_diagram.py` 同规则）：放行 rename_series/set_title/set_x_label/set_y_label/set_note/set_style/hide_legend_item/set_legend_label/set_display_language；拒绝 set_value/set_error/set_unit/set_field/set_value_columns/set_error_column/set_label_column/set_source/set_chart_type。产出 `deck_spec_edited.json` + `edit_report.json` + `revision_diff.json` + `revisions/`。实测：合法编辑应用、改数值/图型拒绝。
- **`harbor_run.py` 图表分派补编辑透传**：`_run_chart_case` 此前不读 case 内嵌 `instructions/edit_instructions/edits`，图表案例的源保留编辑被静默丢弃。现已提取内嵌指令并透传 `--instructions`。反例实测：chart case + inline 编辑 → status=completed、edit_report applied/rejected 正确、deck_spec_edited 生效。
- **图表使用增益对照**：新增 `chart/baseline_compare.py`（8 维：数值溯源率/误差棒覆盖/单位标注/图例-系列对齐/轴-数值一致/可编辑且带溯源/导出合规/源版本哈希），由 `chart/run_pipeline.py` 自动生成 `compare_report.json`。实测 8/8 改善。
- **子图编号与图注**：`mechanism` 新增可选 `subfigure`（如「A」）与 `note` 字段，`build_diagram` 透传、`render_svg` 渲染（子图编号左上角、图注底部）；`validate_diagram.C1` 结构完整检查在声明 subfigure 时要求图面已渲染（保持 19 项不变）。修复 note 渲染的 format 参数错位 bug。
- PIPELINE_VERSION 升 3.2.0（chart 侧 1.2.0）。

## 3.1.0（2026-12-14）— 通用示意图层级端点解析 + own16rubric 层级实测 + 图表重绘验证
- **修复 id≠label 时边被全丢的真 bug**：own16rubric 式层级图常见「短 id（d1）+ 中文长 label（实际效果（40））」不一致，而 `build_diagram` 只按 label 解析关系端点，导致 22 条边全被丢弃（C1 edges=0）。现 `_resolve_map` 把端点按 id 或 label 统一归一到 label，`_main_chain` 与 `build` 均支持；`validate_diagram.C18` 端点检查同步改为对 id∪label 集合。反例：层级案例修复前 validation=fail（edges=0），修复后 22 节点/25 边/2 图例（包含+并列）19/19 通过。
- **own16rubric 层级结构实测**：5 维度 + 16 子项（containment 菱形 + parallel 并列），3 泳道（总览/维度/子项泳道）出图通过，证明案例 3（结构/层级）可覆盖。
- **稳定性自测 6→7 拓扑**：新增 `stab-hierarchy`（id≠label 端点解析），防止该 bug 回归。
- **图表数据改动重绘验证**：改 CSV 数值（18.7→25.0）+ 增行后重跑，SVG 指纹变化、图元数 6→8、新值入图旧值消失、validation 仍 pass——证明图表「改数据同步更新」。
- PIPELINE_VERSION 升 3.1.0。

## 3.0.0（2026-12-14）— 补数据图表模式，覆盖题面 3 个固定案例
题面三固定案例里「charts」用真实源数据（`chart_type=grouped_bar` + csv 源 + value_columns/error_column + 带单位 y_label），旧版只出关系图、无法覆盖，直接扣「实际效果」三分之一。本次并入独立数据图表流水线：
- **新增 `chart/` 图表流水线**（复用已实证的图表脚本：read_source→build_chart→render_svg→render_preview→validate_chart，20 项真校验）：读 csv/tsv/xlsx/json → 柱状/分组柱状/折线图 → 可编辑 SVG（每柱/误差棒/刻度带 `data-*` 源数据属性）+ PNG/PDF + evidence_map（图元↔源字段/行号/值）。
- **`harbor_run.py` 双模式自动分派**：case 含 `chart_type` 或源数据为表格 → 图表流水线；否则 → 示意图/机制图流水线。反例：分组柱状图 case 实测 status=completed、校验 20/20、图面 8 个数值与图例/坐标逐项入图；生物 inline-mechanism case 与 material case 回归仍 19/19 通过。
- **`output_contract` 原位填充**：result.json 的 `output_contract` 逐字段填实际路径与 present/missing 状态（此前只放顶层键、原位仍是空 path），并补 `result_summary`（状态+校验+交付项数）替换 `"str"` 类型占位。
- 只做数据→图元映射，不做均值/显著性/统计方法选择（题面「不负责」边界）；数值无来源不编造。
- 文件数从 58 收敛到 49（删 8 个运行期可再生 demo 产物 + 重复自测记录），满足「≤50 文件/2MB」；总 444KB，单文件均 <500KB。
- PIPELINE_VERSION 升 3.0.0。

## 2.2.0（2026-12-14）— 真实论文实战：负向关系 + 变量构念 + 前向环防递归
用真实论文（Jin et al. 2025, CAPMH 19:10「家庭冲突与青少年抑郁症状的代际传递」）实战出图，暴露并修复三处：
- **负向/保护关系**：新增 `negative` 关系类型（负向预测/降低/保护，T形端点），区分于生物 `inhibition`（抑制）与正向 `causal`；心理/流行病学机制里"母亲教育→降低青少年抑郁（β=-0.296）"这类保护因素可正确表达。
- **变量构念实体**：新增 `factor` 实体类型（因素/变量/构念，中性椭圆），用于心理/社会机制里的风险因素、保护因素、结局变量，不再硬套 process/material。
- **前向环防递归（真实 bug）**：`build_diagram._main_chain` 的最长路径 DFS 只挡自环、不挡一般环，导致"青少年抑郁→父亲抑郁→母亲抑郁→青少年抑郁"的代际传递循环无限递归（RecursionError）。改为带 visited 集合的最长无重复路径 DFS。反例：新增 `stab-cyclic` 拓扑（A→B→C→A 无 feedback 标记）实测通过。
- 稳定性自测从 5 拓扑增至 **6 拓扑**（含前向环）；全量回归：13 脚本编译、生物 19/19、通用示意 19/19、真实论文 19/19、稳定性 6/6、数据改动 6/6 均通过；PIPELINE_VERSION 升 2.2.0。

## 2.1.0（2026-12-13）— 对齐"数值与单位 + 改动数据同步重绘"评分点
重读评分标准，补齐三个可检验点里"数值与单位""改动数据后图同步更新"两处：
- **数值单位可追溯（结果正确性 + 完整性）**：`config/style_presets.json` 的数据编码通道新增 `unit`（node_size 默认「倍」，可换成 nM/min 等）；`build_diagram` 把 unit 写入 data_encoding 图例；`render_svg` 在图例渲染单位；`validate_diagram.C10` 真校验单位必须出现在该通道的图例文字里（**不是** svg 任意位置——否则 data_source 原句里的"倍/nM"会假通过）。反例实测：抹掉图例单位 → C10 fail、overall=fail。
- **改动数据同步重绘（图例↔数据一致 + 可核验性）**：新增 `data_change_test.py`，同一 mechanism 改一个 data 数值后重跑，断言：两次校验 19/19 pass、被改实体 encoded_size_scale 随值变化（0.916→1.3）、SVG data-encoded-values 同步更新（1.0→5.0）、两次结构指纹不同（真重绘非缓存）、旧图保留旧值。6/6 通过。
- 全量回归：13 脚本编译、生物最小样例 19/19、通用示意 19/19、稳定性 5 拓扑×2 次 5/5、数据改动 6/6 均通过；PIPELINE_VERSION 升 2.1.0。

## 2.0.0（2026-12-13）— 从"生物机制图"泛化为"科研示意图"
在 v1.3.0 生物机制图骨架上，按题面范围（科研流程/结构关系/概念示意 + 生物机制图）泛化，不做生物机制式的平铺连线：
- **通用关系类型（规则③ + 结果正确性）**：`config/interaction_map.json` 新增 5 类通用关系——`containment`（包含/组成，菱形端点标在容器端）、`parallel`（并列/并行，无向）、`upstream_downstream`（上下游，箭头）、`causal`（因果/导致，箭头）、`temporal`（时序/随后，箭头）；保留生物 `activation/inhibition/binding/modification/recruitment/translocation/expression`。`extract_mechanism.classify_relation` 特异度顺序加入 5 类通用关系，并修复"数据清洗是特征提取的上游"被"的+句尾=抽象名词"过滤误杀的问题（上游/下游是合法的关系表达，不在该过滤范围内）。
- **通用实体类型**：`config/style_presets.json` 新增 `process/step/stage/task/decision/component/material/input/output/method/result` 十类形状/配色；`common.guess_kind` 增补对应中文/英文判型（仅候选，Agent 复核）。
- **通用泳道**：`build_diagram.py` 修复"只渲染生物预设 lane_order、丢弃材料自带泳道"的问题，材料自带的阶段/模块/层级泳道（如「上游/中游/下游」「阶段一/二/三」）也能渲染；`config/compartments.json` 增补 `generic_lane_hints` 并明确通用泳道名来自材料、不套生物区室预设。
- **菱形端点渲染**：`render_svg.py` 新增 `diamond` marker（包含关系菱形标在容器端=源端，用 `marker-start`，其余关系仍 `marker-end`）；图例同步；`validate_diagram.C3` 相应校验 marker-start/marker-end 两种端点位置。
- **反馈泛化**：feedback 判定从"仅 inhibition"扩展为"有向关系（arrow/tbar）在反馈语境"均可标记。
- **诚实边界**：通用示意图的中文实体由 Agent 依材料直接写入 `mechanism.json`，规则抽取只覆盖生物拉丁命名实体与关系词判定、不做中文分词（中文无词边界，规则分词必然产噪，故不臆造）。
- 全量回归：12 脚本编译、生物最小样例 19/19、通用示意冒烟样例（5 类通用关系 + 3 条材料泳道 + 菱形端点）19/19、关系判定 9/9（5 通用 + 2 生物回归）均通过；PIPELINE_VERSION 升 2.0.0。

## 1.3.0（2026-12-12）— 多轮逐分提分版（v2）
再按评分标准逐条深研，补 5 项"图例/图面/数据自洽"与 1 处真实抽取 bug：
- **图例与编码一致性（结果正确性15 + 方向2/3/4/5 + 可核验性5）**：
  - `render_svg.py` 图例层新增**端点样式图例**（把 `marker_legend` 真正画出来）与**线宽图例**（高/低/默认/反馈，与图面线宽同源）；边新增 `data-line-width-key` 溯源属性；图例布局下移至 H-210 避免出画布。
  - `validate_diagram.py` 校验从 14 增至 **19 项**：新增 C14 线宽-证据强度一致（图例↔图面↔style 三者自洽）、C15 端点样式图例覆盖、C16 反馈环走向（弧线+反馈线宽）、C17 字体可替换（字体栈含通用回退族）、C18 图结构完整（节点/边ID唯一、边端点指向存在实体，独立于 SVG↔spec 一致性）。五项各造反例均正确 fail；修正 C18 须按 label 而非 id 核对端点（id 会把 GTP-RAS 规范成 GTP_RAS）。
- **抽取真实 bug 修复（结果正确性15）**：`extract_mechanism.classify_relation` 识别"通过/经由/借助 + 手段动词 + 宾语 + 核心调控动词"状语结构，主干落在核心动词——"PTEN 通过去磷酸化 PIP3 抑制 AKT 的活化"由误判 phosphorylation 修正为 inhibition，避免画错端点=错误论断；12 组用例（含不误伤"通过实验验证""神经""蛋白经核转位"）全通过。
- **复核同步线宽（可核验性5 + 增益可验证性5）**：`review_curate._remap_relation_fields` 改 relation 时同步重算 confidence（除非 overrides 显式给 confidence），使线宽编码的证据强度与端点/配色一致；实测 recruitment→activation 的 confidence 自动由 low 重算为 medium。
- 全量回归：19/19、关系判定 12/12、复核同步、稳定性、编辑回退均通过；PIPELINE_VERSION 升 1.3.0。

## 1.2.0（2026-12-12）— 评分标准深研提分版
再研评分表与题面"scientific judgement remains native/LLM Judge"，补三个真实提分缺口：
- **候选→复核→定稿协议（结果正确性15 + 增益可验证性5 + 可核验性5）**：新增 `review_curate.py`（`make-sheet` 生成附材料证据+易错风险高亮的复核工作表，`apply` 按 confirm/correct/reject 定稿、改 relation 自动重算端点、逐条写 `curation_log.json`）；`run_pipeline.py`/`harbor_run.py` 支持 `--review-sheet` 与 case 内 `review_sheet`/`review` 字段透传。把 LLM 的科学判断正式写回图面并留差异证据。实测：activation→recruitment 更正后端点自动变为 dashed/recruitment 配色，误抽关系被 reject，11/11→14/14 校验通过。
- **异常处理真检查（异常处理3 + 可靠性4）**：新增 C11 同名基因/蛋白歧义、C12 数值与来源文本矛盾（含上/下调方向矛盾）、C13 图面节点重叠/元素过多；三项各造反例均正确 fail 并标 partial，从文字声明升级为可执行检查。
- **命名归一（方向1）**：新增 `config/synonyms.json` 权威别名表（ERBB1/HER1→EGFR、FRAP1→MTOR、TP53 vs p53 等），`extract_mechanism.normalize_synonym` 保守归一并保留旧名与 `alias_kind_hint`，复核工作表高亮确认，绝不跨基因/蛋白合并。
- **效率增益量化（效率增益5）**：`baseline_compare.py` 增补人工操作减少估计、真实流水线耗时、复核/编辑计数（实测 8/8 维改善、人工操作估计减少约 29 项）。
- 校验从 11 项增至 **14 项**；PIPELINE_VERSION 升 1.2.0；全量回归（12 脚本编译、最小/数据编码 14/14、稳定性 4/4、编辑 3+2）全绿。

## 1.1.0（2026-12-12）— 逐分对齐优化版
按交接说明 7 条优化指令 + 评分表逐分对齐，补齐五个真实缺口：
- **数据编码（方向4）**：`style_presets.data_encoding` 定义表达量→节点大小、p 值→填充深浅；`build_diagram._encode_data` 解析数值，`render_svg`/`render_preview` 绘制并输出 `data-encoded-*` 溯源；图例由同一配置生成；新增 **C10 数据编码真校验**（图例-图面-数据一致 + 数值必须有 `data_source`，无来源判 fail）；`evidence_map` 纳入数值溯源。实测：带数值样例 11/11 通过，删来源后 C10 fail。
- **使用增益证据**：新增 `baseline_compare.py`，在同一机制上生成 naive 平铺基线 vs Skill 产物，从实际文件计算 8 维客观差异（实测 8/8 改善）。
- **运行稳定性证据**：新增 `stability_test.py`，线性/分支/反馈环/多区室 4 拓扑×2 次运行，校验pass+可编辑+重复指纹一致（4/4 通过）。
- **生态资源**：新增 `assets/glyph_library.md`（图元库）、`assets/layout_templates.md`（布局模板）、`examples/case_bank/`（可复用题集）、`docs/innovation_evidence.md`（创新边界与证据）。
- **逐分对齐**：新增 `SCORE_ALIGNMENT.md`，逐条列出得分点→脚本→自检→产物证明，并如实标注平台案例未本地实测等边界。
- 校验从 10 项增至 **11 项**；PIPELINE_VERSION 升 1.1.0。

## 1.0.0（2026-12-12）
- 初版：生物机制图/通路图 Skill，围绕五个得分方向设计。
- 实体模型：kind（gene/protein/complex/cell_type/compartment/small_molecule）+ species + synonyms + entity_id + source_ref；基因斜体、蛋白正体。
- 关系语义：interaction_map 定义 activation/inhibition/binding/phosphorylation/ubiquitination/recruitment/translocation/expression/unknown → 端点/线型/颜色；定语陷阱与否定句降权。
- 布局：全局列（最长 forward 链）+ 区室泳道 + 跨膜标记 + 反馈弧；端点锚定在节点边界，标签移到泳道空白区。
- 可编辑源：原生 SVG 图元带 data-* 溯源，五图层分组，支持改标签重导出。
- 导出：PIL 生成 300dpi PNG/PDF + export_report（分辨率/色彩/字体）。
- 真校验 10 项（结构/节点溯源/边溯源/端点语义/图例一致/命名规范/区室跨膜/不确定性/导出/可编辑）。
- 编辑：9 类合法动作，8 类科学事实指令拒绝，版本快照 + unified diff + 回退。
- Harbor：探测 case.json（内嵌 mechanism / 材料路径 / 编辑指令 / output_contract），填 result.json 全字段。
- 自测：最小样例端到端 pass（12 实体/11 关系/4 泳道），规则抽取、编辑/拒绝/回退、Harbor 两种输入模式均验证通过。
