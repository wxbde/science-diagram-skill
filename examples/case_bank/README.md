# 题集（Case Bank）— 可复用机制图案例

本目录沉淀可分享的机制图练习案例与绘图规范，供他人复用与推广（对应"生态贡献：题集、案例与实践经验"）。案例均为教学示意，用经典通路结构演示不同拓扑类型，**不代表平台正式案例答案**。

## 案例清单

| 案例 | 拓扑类型 | 考察点 | 文件 |
|---|---|---|---|
| 01 EGF–MAPK | 线性 + 跨膜 + 核内 + 反馈 + 药物抑制 | 受体跨膜定位、磷酸化链、入核、未知干预标注 | `../minimal_example/` |
| 02 稳定性矩阵 | 线性/分支/反馈环/多区室 | 四类拓扑的确定性与可编辑性 | `../../scripts/stability_test.py` |

## 如何新增案例

1. 写材料 `material.md`（真实机制描述，含关系词，标出处）。
2. 人工/LLM 复核成 `mechanism.json`：每个 entity 必须有 kind/compartment/source_ref；每条 relation 必须有 relation/marker/color_key/direction/source_ref/evidence。
3. 需要编码数值时给 entity 加 `data` 与 `data_source`（每个数值对应材料原句），**没有来源的数值不要填**。
4. 跑 `python scripts/run_pipeline.py --mechanism <case>/mechanism.json --out-dir <case>/run --case-id <id>`。
5. 读 `validation.json`，overall 必须 pass；打开 PNG 目视检查；把结果记入案例的 `self_test_record.md`。

## 绘图规范（沉淀的经验）

1. 关系判定按分句，动词优先于定语；"激活的 X 募集 Y"主关系是募集不是激活。
2. 否定句"抑制 A 的活化"主关系是抑制，别被句尾"活化"带偏。
3. 方向判不出就标 unknown，虚线图例明示待确认——宁可 unknown 不臆造。
4. 基因斜体、蛋白正体；物种前缀只作显示，主名归一到 label，原写法进 synonyms。
5. 跨膜受体落膜泳道并标跨膜；核内事件用入核边表达，不把胞质形式搬进核。
6. 图例只列图里实际用到的编码，颜色/端点与图面共用一个色表。
