# 评分点逐分对齐表（SCORE_ALIGNMENT）

按 `task.md` 评分维度逐条列出：得分点 → 负责脚本/规则 → 自检项 → 产物证明。
原则：每一分写清"谁负责、怎么验、哪份文件证明"；做不到的如实写边界，不假装覆盖。
本表随版本更新；本地实测数据见 `examples/minimal_example/self_test_record.md` 与 `local-test` 记录摘要。

---

## 一、实际效果（40 分）

| 得分点 | 分值 | 负责脚本/规则 | 自检项 | 产物证明 |
|---|---|---|---|---|
| 任务完成度 | 15 | `run_pipeline.py` 串起 读材料→候选抽取→**LLM 复核定稿**→布局图例→源文件+导出件 全闭环；`review_curate.py` 协议；**`harbor_run.py` 双模式分派（示意图/机制图 ↔ 数据图表），覆盖题面 3 固定案例（figure03 生物、charts 源数据图表、own16rubric 结构）** | 流水线每阶段 log；`status=completed`（生物/通用/图表三类实测） | `run.log`、`version_log.json`、`result.json.status`；图表另有 `dataset.json`+`chart_spec.json` |
| 结果正确性 | 15 | `extract_mechanism.py` 关系词→语义映射（生物激活/抑制/结合/修饰 + 通用包含/并列/上下游/因果/时序/负向，按分句、定语/否定/手段状语陷阱）+ `synonyms.json` 命名归一；**`review_curate.py` 让 LLM 依材料纠正误判（改 relation 自动重算端点）**；`build_diagram.py` 区室/材料泳道/方向布局 + **相对比例→节点大小、p→填充深浅的数据编码（含单位 unit）**；`render_svg.py` 基因斜体蛋白正体 + 包含菱形端点 + **图例渲染单位**；**`chart/` 把每柱/折线点/误差棒/刻度逐项映射源数据（图例—颜色—坐标—单位一致）** | C3 端点语义、C5 命名规范、C6 区室跨膜、C7 方向不确定、C10 数据编码（含单位）、C11 命名歧义；图表 20 项（数值/标注/坐标/图例/可编辑性） | `validation.json`（逐项 pass）、`figure.svg`（data-* 语义）、`evidence_map.json`、`curation_log.json` |
| 结果完整性 | 5 | `build_diagram.py` 生成全部实体/边/分支/反馈/图例；`render_preview.py` 出 PNG/PDF/SVG；**`subfigure` 子图编号 + `note` 图注（声明即渲染）** | C1 结构完整（nodes/edges/legend + 五图层 + 子图编号）、C8 导出件 | `figure.svg`、`render/figure.png`、`figure.pdf`、`diagram_spec.json` |
| 结果可核验性 | 5 | `run_pipeline.build_evidence` 逐元素证据映射；`version_log` 记脚本/配置/spec/SVG 哈希；`export_report` 记导出参数；**`curation_log` 记 LLM 定稿差异**；**`data_change_test.py` 证改动数据后同步重绘** | C2 节点/边溯源、C10 数值来源+单位、C12 数据来源矛盾、data_change 6 项断言 | `evidence_map.json`、`version_log.json`、`export_report.json`、`validation.json`、`curation_log.json`、`data_change_report.json` |

## 二、使用增益（25 分）

| 得分点 | 分值 | 负责脚本/规则 | 自检项 | 产物证明 |
|---|---|---|---|---|
| 质量增益 | 15 | 结构化机制映射 + **LLM 复核定稿纠正误判**、语义端点、区室约束、图例一致、可编辑源 | `baseline_compare.py` 8 维客观对照 | `compare_report.json`（8/8 维度改善）、`curation_log.json`（定稿纠正） |
| 效率增益 | 5 | `run_pipeline.py` 一键出全套产物；`edit_diagram.py` 局部编辑+回退免重画；**`baseline_compare.efficiency` 量化人工操作减少** | 人工操作减少估计、真实耗时、编辑数 | `compare_report.json.efficiency`、`edit_report.json`、`version_log.json` |
| 增益可验证性 | 5 | `baseline_compare.py` 在**同一 mechanism** 上生成 naive 基线 vs Skill 产物，从实际文件算差异；**`chart/baseline_compare.py` 在图表侧同样生成 8 维 naive 对照**；**`review_curate` 留 from→to 差异** | 对照报告逐维度 baseline/skill/delta + curation 差异 | `compare_report.json`（图/表两侧）、`_baseline/naive_baseline.*`、`curation_log.json` |

> 边界：质量/效率增益最终分数由平台固定案例 + 对照白板判定；本 Skill 提供客观对照工具与实测证据，不伪造平台分数。

## 三、创新增益（15 分）

| 得分点 | 分值 | 负责脚本/规则 | 自检项 | 产物证明 |
|---|---|---|---|---|
| 新增能力 | 5 | 文字→图元边结构化映射、箭头语义判定、区室约束布局、图例数据编码校验、可编辑源生成、**候选→LLM 复核定稿通道** | 能力各有对应校验项 | `docs/innovation_evidence.md` + `validation.json` + `review_curate.py` |
| 方法改进 | 5 | 同义名保守归一、实体消歧、分句关系判定+**手段状语主干判定**、全局列布局、**改关系自动重算端点/线宽(置信度)**、**20 项真校验（含 C20 逐字原文锚定）** | C3/C5/C6/C10/C11-C18/C20 | `references/`、`config/synonyms.json`、`extract_mechanism.classify_relation`、`review_curate._remap_relation_fields` |
| 创新证据 | 5 | 逐项写清相对基础 Agent 的能力边界与价值 | 边界声明 + 实测反例 | `docs/innovation_evidence.md`（含"故意删 data_source→C10 fail"等反证） |

## 四、可靠体验（10 分）

| 得分点 | 分值 | 负责脚本/规则 | 自检项 | 产物证明 |
|---|---|---|---|---|
| 调用与易用性 | 3 | `SKILL.md` frontmatter(name/description) 写清触发条件；调用流程与示例 | 按说明能否独立跑通最小样例 | `SKILL.md`、`docs/usage.md`、`examples/minimal_example/README.md` |
| 运行稳定性 | 4 | `build_diagram.py` 确定性的全局列布局（含前向环防递归 + id/label 端点归一解析） | `stability_test.py` 7 拓扑（4 生物 + 通用流程/材料泳道 + 前向环 + 层级 id≠label）×2 次，校验pass+可编辑+重复指纹一致 | `stability_report.json`（7/7 通过） |
| 异常处理 | 3 | 六类均已落地：缺方向 C7、**同名基因/蛋白 C11**、**数据矛盾 C12**、字体 C8/C17、导出失败 partial、**元素过多/重叠 C13** + 悬空边/重复ID C18 + **捏造引用 C20** + `edit_diagram.py` 拒绝改科学事实 + **`chart/edit_chart.py` 拒绝改数值/误差/字段/单位/来源/图型**；**`negative_controls_test.py` 8 个结构反例逐项证明坏例 fail（含跨膜区室错位、悬空边、C20 捏造引用）** | 缺方向/歧义/矛盾/字体不可替换/导出失败/元素过多六类均有可执行检查，反例实测 fail；图/表两侧编辑拒绝均有反例实测 | `validation.json` C7/C11/C12/C13/C17/C18/C20、`result.json.uncertainty`、`edit_report.json.rejected_detail`、`negative_controls_report.json` |

## 五、生态贡献（10 分）

| 得分点 | 分值 | 负责脚本/规则 | 自检项 | 产物证明 |
|---|---|---|---|---|
| 文档完整性 | 3 | SKILL.md + references(6) + docs(usage/CHANGELOG/innovation_evidence) + SUBMISSION.md | 使用/依赖/配置/示例/规范/范围/限制/维护齐全 | 上述文件 |
| 资源可复用性 | 4 | 图元库、布局模板、配色/关系配置、**同义名表**、复核协议、校验脚本、题集 | 他人能否按模板构造新案例并复用图元/别名表/复核流程 | `assets/`、`config/`（含 `synonyms.json`）、`scripts/review_curate.py`、`examples/case_bank/` |
| 分享推广价值 | 3 | GitHub 公开仓库 + 沉淀案例/规范/题集 | 免登录可打开、可复用 | `GITHUB_URL.txt`、`examples/case_bank/README.md` |

## 六、GitHub 公开链接（附加 5 分）

- 负责：`GITHUB_URL.txt` 第一行写公开仓库链接。
- 自检：匿名 API 核验 `private=false`、文件可读。
- 证明：`https://github.com/wxbde/science-diagram-skill`（提交前匿名确认可打开）。

---

## 覆盖缺口与诚实边界

1. **本地已用 `local-test/` 实测两种案例格式**：生物 inline-mechanism case 与 material case（20/20 通过，material case 含 C20 逐字原文锚定）、数据图表 grouped_bar case（20/20 通过）；own16rubric 为结构/流程类，由通用关系（包含/并列/上下游/因果/时序）+ 材料泳道覆盖。正式案例效果仍以平台下发后为准，本表不伪装为已覆盖全部隐藏细节。
2. **科学判断归属**：relation 是否正确、图表数值是否可信由 Agent/LLM 依材料复核，本 Skill 保证"图面与声明/数据一致"而非代替科学判断（题目明确禁止臆造）。
3. **增益分数归属**：平台对照白板判定，本 Skill 提供可核验对照工具，不伪造分数。
4. **统计边界**：数据图表只做数值→图元映射，不计算均值/误差/显著性、不选统计方法（题面「不负责」项）。
5. **复杂版式**：多亚基超级结构等仍需在矢量编辑器人工微调，Skill 保证语义可编辑与可核验。
