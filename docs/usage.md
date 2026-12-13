# 使用说明

## 依赖与安装
- Python 3.9+；依赖：`Pillow`（必需，PNG/PDF 渲染）。可选 `PyMuPDF`。
- 零绘图库依赖：不依赖 matplotlib / cairosvg / reportlab / networkx。SVG 由标准库生成，PNG/PDF 由 PIL 渲染。
- 字体：自动查找系统中文字体（msyh.ttc / simhei.ttf / Noto Sans CJK 等），缺失时回退并在 export_report 标注 `cjk_safe=false`。

## 文件结构
```
SKILL.md                  主说明（YAML frontmatter）
config/                   interaction_map.json / compartments.json / style_presets.json
scripts/                  extract/build/render_svg/render_preview/validate/edit/run_pipeline/harbor_run/common
references/               命名/语义/布局/图例/校验/编辑 六篇规范
examples/minimal_example/ 材料 + 机制 + 编辑指令 + 运行产物 + 自测记录
docs/                     本说明 + CHANGELOG
```

## 三种用法
1. **标准（推荐）**：审核/整理 mechanism.json → `run_pipeline.py --mechanism ...` → 读 validation.json。
2. **从材料起步**：`extract_mechanism.py --material ...` 得候选 → 逐条复核 → run_pipeline。
3. **Harbor 评测**：`harbor_run.py --case-json /input/case.json --out-dir /app/output`。

## 输出清单
`figure.svg`（可编辑源）、`render/figure.png`、`figure.pdf`、`mechanism.json`、`diagram_spec.json`、`evidence_map.json`、`validation.json`、`verification.json`、`export_report.json`、`version_log.json`、`run.log`；编辑时另有 `edit_report.json`/`revision_diff.json`/`revisions/`。

## 校验驱动修正
overall=fail 时看 validation.json 的失败 check 明细，回到 mechanism 修正后重跑。详见 references/validation.md。

## 适用范围与限制
- 适用：机制材料驱动的通路/调控/机制图生成与编辑，强调科学正确性与可编辑性。
- 不负责：数值统计结论、实验设计、论文排版。
- 规则抽取是候选，正式结果必须由 Agent/人依据材料复核；本 Skill 不臆造数据、方向、区室或实体 ID。
- 定量数据编码（节点大小/颜色深浅映射表达量）需案例明确要求并提供数值，默认不臆造。

## 维护
版本见 scripts/run_pipeline.py 的 PIPELINE_VERSION。配置（关系映射/区室/配色）是主要扩展点；新增关系类型改 interaction_map.json + style_presets.json，校验与图例自动适配。
