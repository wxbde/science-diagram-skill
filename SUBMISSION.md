# 提交说明 — 科研示意图生成与编辑 Skill

## 作品
`science-diagram-skill` v3.7.0：依据科研材料生成可编辑、可溯源、图例自洽的科研图（科研流程/结构关系/概念机制/生物通路 + 数据图表），输出分层 SVG 源文件 + PNG/PDF 导出，支持数值数据编码、按指令编辑与版本回退、**数据图表流水线（柱状/分组柱状/折线，图元与坐标逐项映射源数据）**，提供**候选→复核→定稿协议**（LLM 科学判断写回图面并留差异日志，且为**硬闸**：未复核即标 partial）、**规则抽取候选质量修正**（实体 kind 上下文判定/小分子/状态前缀剥离/手段状语源靶/同名基因蛋白不合并/药物干预）、**20 项真校验（含 C20 逐字原文锚定）**、**8 项反例验证（negative_controls_test.py，含 C20 捏造引用坏例）**、六类异常处理真检查，并提供增益对照（图/表两侧 8 维）、效率量化与稳定性自测证据。

## 提交材料清单
- `SKILL.md`：主说明（含 YAML frontmatter、五个方向硬规则、调用流程、异常处理）。
- `config/`：`interaction_map.json`（关系→端点语义）、`compartments.json`（区室布局）、`style_presets.json`（配色/线宽/图例/`data_encoding` 数值编码）、`synonyms.json`（同义名/旧名/物种前缀归一表）。
- `scripts/`：`common.py`、`extract_mechanism.py`、`review_curate.py`（候选→复核→定稿协议）、`build_diagram.py`、`render_svg.py`、`render_preview.py`、`validate_diagram.py`、`edit_diagram.py`、`run_pipeline.py`、`harbor_run.py`、`baseline_compare.py`、`stability_test.py`、`data_change_test.py`、`negative_controls_test.py`；`chart/`：`read_source.py`、`build_chart.py`、`render_svg.py`、`render_preview.py`、`validate_chart.py`、`edit_chart.py`、`baseline_compare.py`、`run_pipeline.py`。
- `references/`：命名规范、相互作用语义、通路布局、图例编码、校验清单、编辑回退 六篇。
- `assets/`：`glyph_library.md`（图元库）、`layout_templates.md`（布局模板）。
- `docs/`：usage.md、CHANGELOG.md、innovation_evidence.md（创新边界与证据）。
- `examples/minimal_example/`：材料、机制、编辑指令、文本产物与自测记录；`examples/case_bank/`：可复用题集。
- `SCORE_ALIGNMENT.md`：评分点逐分对齐表（得分点→脚本→自检→产物证明）。
- `GITHUB_URL.txt`：公开作品链接（第一行）。

## 评分点覆盖
- **实际效果 (40)**：读材料→候选抽取→**LLM 复核定稿**→定布局图例→出源文件导出件的完整闭环；实体/关系/方向/编码正确；20 项真校验（含数据编码 C10、命名歧义 C11、数据矛盾 C12、可读性 C13、线宽-证据强度 C14、端点图例 C15、反馈环 C16、字体可替换 C17、图结构 C18、**C20 逐字原文锚定**）保证可核验，逐分证明见 SCORE_ALIGNMENT.md。
- **使用增益 (25)**：`baseline_compare.py` 在同一机制上客观对照 naive 基线 vs Skill 产物（8 维差异，实测 8/8 改善）；规则抽取+复核+局部编辑减少重画轮次。
- **创新增益 (15)**：关系词→端点语义映射与定语/否定句陷阱规避；区室泳道+全局列布局+跨膜约束；图例-图面-数据同源校验；数值编码带来源（无来源判 fail）；创新边界与证据见 docs/innovation_evidence.md。
- **可靠体验 (10)**：`stability_test.py` 线性/分支/反馈/多区室/前向环/层级 7 拓扑×2 次运行 7/7 通过（校验pass+可编辑+重复指纹一致）；unknown/uncertainties 处理缺方向/歧义/矛盾；编辑白名单+科学事实拒绝（图/表两侧）；`negative_controls_test.py` 8 个结构反例（含 C20 捏造引用）逐项证明坏例 fail。
- **生态贡献 (10)**：完整规范文档、图元库/布局模板/配色关系配置/题集等可复用资源、GitHub 公开分享。
- **GitHub (5)**：公开仓库链接见 GITHUB_URL.txt。

## 自测结论
最小样例端到端 20/20 真校验通过（含 C20 逐字原文锚定：12 实体/11 关系 quote 全部逐字命中材料原文），含可编辑 SVG 与 300dpi PNG/PDF；数值编码样例、故意删来源后 C10 正确判 fail；复核协议实测把误判的 activation 更正为 recruitment 并自动重算端点/线宽、curation_log 留差异；C11/C12/C13（名称歧义/数据矛盾/重叠）、C14-C18（线宽篡改/端点图例缺失/反馈环直线/字体不可替换/悬空边）与 C20（quote 写成原文没有的句子）各造反例均正确判 fail；关系抽取 12/12（含"通过去磷酸化…抑制"主干修正）；增益对照 8/8 维改善（已自动接入流水线与 Harbor 产物）+ 效率量化、稳定性 4/4 拓扑通过；规则抽取、编辑/拒绝/回退、Harbor 两种输入模式均验证通过。详见 `examples/minimal_example/self_test_record.md` 与 `SCORE_ALIGNMENT.md`。

## 依赖与限制
Python 3.9+ 与 Pillow（必需）；无需 matplotlib/cairosvg/网络。规则抽取为候选，正式结果须由 Agent 依据材料复核；不臆造数据、方向、区室或实体 ID。
