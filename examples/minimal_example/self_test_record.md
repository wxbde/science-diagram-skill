# 自测记录（2026-12-12，本地环境）

> 说明：以下为 Skill 自测结果，用于证明接口与流程可用，不是任何正式案例的答案或得分。

## 环境
Python 3.13.14；Pillow / numpy / PyMuPDF / lxml 可用；无 matplotlib / cairosvg / reportlab。中文字体 `C:\Windows\Fonts\msyh.ttc`。

## 测试 1：最小样例端到端（标准流程）
- 输入：`mechanism.json`（12 实体 / 11 关系 / 4 泳道；含 EGF–EGFR 结合、RAS–RAF–MEK–ERK 磷酸化级联、ERK 入核、ELK1→FOS 表达、PTEN⊣AKT 负反馈、MEK 抑制剂药物干预）。
- 命令：`run_pipeline.py --mechanism mechanism.json --out-dir run_demo --case-id minimal-demo-01`
- 结果：`status=completed`，流水线 2.6s。
- 校验：`validation overall=pass`，**19/19 项通过**（C1 结构、C2 节点溯源、C2 边溯源、C3 端点语义、C4 图例一致、C5 命名规范、C6 区室跨膜、C7 不确定性、C8 导出、C9 可编辑、C10 数据编码、C11 命名歧义、C12 数据矛盾、C13 可读性、C14 线宽-证据强度一致、C15 端点样式图例、C16 反馈环走向、C17 字体可替换、C18 图结构完整）。
- 导出：`figure.svg`(约 20KB，可编辑矢量)、`render/figure.png`(2360×1520, 300dpi)、`figure.pdf`(300dpi)，色空间 sRGB、CJK 字体可用。
- 目视检查：主链 EGF→EGFR→GRB2→SOS→RAS→RAF→MEK→ERK→ELK1→FOS 从左到右清晰；跨膜受体 EGFR 在膜泳道带跨膜标记；ERK→ELK1 转位跨室正确；关系词标签在图面空白区可读；PTEN⊣AKT 反馈弧不压主路径；图例完整。迭代中修复了"每泳道独立排布导致跨室连线错位/标签压节点"的布局问题，改为全局列布局 + 边界锚点 + 标签移位。

## 测试 2：从原始材料规则抽取
- 命令：`extract_mechanism.py --material material.md --out extracted.json`
- 结果：16 实体 / 8 关系（候选）/ 27 条不确定性。
- 语义判定检查：EGFR→GRB2 正确判 recruitment（募集），RAF→MEK/MEK→ERK 正确判 phosphorylation（磷酸化），MEK⊣ERK 正确判 inhibition。
- 仍存在的规则局限：分句切分会把"SOS 促进 RAS 由 GDP 转换为 GTP"误判（"结合状态"干扰）。按设计由 Agent 逐条复核，机制中已明确提示；这正是"规则抽取是候选、科学判断由 Agent 依据材料"的边界。

## 测试 3：编辑 / 拒绝 / 回退
- 命令：`edit_diagram.py`（5 条指令：rename_label / set_title / set_relation_style 合法，set_relation / set_value 应拒绝）。
- 结果：applied=3，rejected=2（两条改科学事实的指令均被拒绝并记入 edit_report.rejected）。
- 版本快照 `v000_spec.json` + `revision_diff.json`（unified diff）生成；`--rollback-to v000` 回退成功。

## 测试 4：Harbor 运行时（两种输入模式）
- 模式 A（内嵌 mechanism + 编辑指令 + 自定义 output_contract）：`harbor_run.py` → `status=completed`，`verification=pass`，edit_applied=1；result.json 的 output_contract 字段（editable_source/png_preview/pdf_export/evidence_map/validation_report）全部填 `status=present` 并指向正确路径；sources 含 mechanism 与 case；change_records 记录证据映射/校验/可编辑源。
- 模式 B（材料路径，无内嵌机制）：`status=completed`，`verification=pass`，16 实体 / 8 关系 / 27 条不确定性；修复了相对材料路径解析（增加相对 Skill 根目录与 cwd 的候选）。
- 异常材料（"X 与 Y 相关联"单字母变量）抽取 0 实体，符合保守策略（单字母可能是变量，不臆造实体）。

## 测试 5：数值数据编码（v1.1.0 新增）
- 输入：最小样例机制给 EGFR/RAF/MEK/FOS 加 `data.expression`/`data.significance` 与对应 `data_source` 材料原句。
- 结果：14/14 校验通过，C10 显示"编码通道=2 节点=4 图例/图面/数据一致且数值均有来源"；SVG 图元带 `data-encoded-values`/`data-encoded-size-scale`/`data-encoded-fill`。真实 JAK-STAT 通路（跨膜受体+磷酸化级联+入核+SOCS 负反馈+表达量/p 值）端到端 14/14 通过并目视检查图例在画布内。
- 反证：故意删除 EGFR 的 `data_source` 后 C10 判 fail 并列出具体实体与字段（"EGFR 编码字段[...]无材料来源"），证明是真校验非空转。

## 测试 6：增益对照与稳定性（v1.1.0 新增）
- `baseline_compare.py`：同一机制上 naive 基线 vs Skill 产物，8 个维度全部改善（实体溯源率 0→1、关系语义 1→N、区室/图例/可编辑溯源 False→True 等）。
- `stability_test.py`：线性/分支/反馈环/多区室 4 拓扑×2 次运行 4/4 通过（校验 pass + 可编辑 + 重复指纹一致）。

## 测试 7：候选→复核→定稿协议（v1.2.0 新增）
- `review_curate.py make-sheet` 生成 12 实体/11 关系工作表，自动高亮 3 处易错项（activation 却含"结合/磷酸化"、反馈边待确认）。
- Agent 判定 e004 由 activation 更正为 recruitment 并写明依据，reject 一条误抽关系 → `apply` 后 curation_log 逐条记录 from/to/reason/evidence；定稿机制中 e004 的 marker/line_style/color_key 自动重算为 arrow/dashed/recruitment（不会"改了关系没改箭头"），关系数 11→10，14/14 校验通过。
- 这套 from→to 差异日志即"增益可验证性/可核验性"证据，harbor_run 可透传 case 内 review_sheet。

## 测试 8：异常处理真检查（v1.2.0 新增，三项反例）
- C11：注入同名 `STAT1` 同时为 gene 与 protein → overall=fail，C11 列出"同名异义"，标 partial。
- C12：把 STAT1 expression=3.8 的来源改成"下调 9.9 倍" → C12 fail，同时报"数值找不到"与"下调却>1"。
- C13：把两个节点坐标改成完全重合 → C13 fail，报"节点框重叠 IFNG∩IFNGR=100%"。
- 三项证明异常处理从文字声明升级为可执行真检查，非空转。

## 测试 10：图例-图面-数据自洽真检查（v1.3.0 新增，五项反例）
- C14：把某边 SVG stroke-width 从配置值改成 5.5 → C14 fail，报"stroke-width≠配置"。
- C15：把图例 tbar 端点的 `data-legend-marker` 改成 none → C15 fail，报"图面端点缺 tbar 图例"。
- C16：造 feedback=true 的边但 path 为直线(2段) → C16 fail，报"反馈环非弧线/未按反馈线宽绘制"。
- C17：把字体栈改为单一 `WeirdFont` → C17 fail，报"字体非可替换栈"。
- C18：把 spec+SVG 的某边 target 同步改成 GHOST（SVG 与 spec 仍一致）→ C2 pass 但 C18 独立 fail，报"target=GHOST不存在"。
- 五项证明方向2/3/4/5"图例与编码自洽、字体可替换、反馈环走向、每条边可回溯"均为可执行真检查。

## 测试 11：手段状语抽取修复与复核线宽同步（v1.3.0 新增）
- 关系判定 12/12：其中"PTEN 通过去磷酸化 PIP3 抑制 AKT 的活化"由误判 phosphorylation 修正为 inhibition；同时不误伤"通过实验验证""神经细胞已活化""蛋白经核转位"。
- 复核同步：`review_curate apply` 把 recruitment(low) 改 activation，confidence 自动由 low 重算为 medium、marker→arrow、color_key→activation；显式给 `confidence=high` 时保留 high。

## 测试 9：命名归一与效率量化（v1.2.0 新增）
- 同义名：文本"ERBB1 与 HER1 是 EGFR 旧名，FRAP1 又称 mTOR" → 归一为 3 实体（EGFR/alias ERBB1、MTOR/alias FRAP1、TP53），拒绝把 p53 蛋白并入 TP53 基因。
- 效率：`baseline_compare.py` 输出人工操作估计减少约 29 项、流水线真实耗时 3.31s、复核改动 3 条（诚实标注为估计值非平台工时）。

## 结论
Skill 在最小样例上端到端可用：可编辑源 + 300dpi PNG/PDF + 19/19 真校验 + 数值编码溯源 + **LLM 复核定稿通道** + 证据映射 + 编辑/回退 + Harbor 契约 + 增益/效率对照 + 稳定性 + 三类异常真检查均验证通过。规则抽取为候选、需 Agent 复核、平台案例未本地实测的边界已在 SKILL.md 与 SCORE_ALIGNMENT.md 明确。
