# 生物实体命名规范

## 为什么
"画得像却不对"的常见错误之一：把基因和蛋白当同一类实体、物种前缀混进主名、同义名/旧名拆成多个节点、复合物与家族成员混画。读者据此判断机制是否成立，命名错一处就是错误论断。

## kind 取值
| kind | 含义 | 图面形状 | 书写 |
|---|---|---|---|
| gene | 基因/转录本 | 椭圆 | 全大写、斜体（TP53） |
| protein | 蛋白 | 椭圆 | 首字母大写、正体（p53/Ras） |
| complex | 复合物 | 圆角矩形 | 成员用 "A–B complex" |
| cell_type | 细胞类型 | 矩形 | 如 "CD8+ T cell" |
| compartment | 区室 | 矩形 | 如 "nucleus" |
| small_molecule | 小分子 | 菱形 | 如 ATP、GTP、PIP3 |

## 规则
1. **物种前缀**：`hsa:EGFR` → `species=hsa`、`label=EGFR`；显示时前缀保留为 `hsa:EGFR` 以示物种，但归一/去重按 `label`。
2. **同义名/旧名**：主名入 `label`，别名（含旧名、物种前缀写法）入 `synonyms`；同一实体只画一次。
3. **基因 vs 蛋白**：材料写 `TP53`（基因）斜体；写 `p53`（蛋白）正体。同一分子在表达层面是基因、在功能层面是蛋白时，按材料语境分别建实体并用 expression/结合边连接，不混为一谈。
4. **家族 vs 成员**：`MAPK 家族`不画成单节点；材料点名的成员（ERK1/ERK2）各自成实体。
5. **实体 ID**：材料给出 UniProt/NCBI Gene/Ensembl ID 写入 `entity_id`；没有留空，不编造。

## 校验
C5_nomenclature 检查：kind=gene 的节点在 SVG 中 `font-style=italic`，protein 不斜体；每个实体有 `source_ref`。判定不出 kind 时用保守默认 protein 并在 uncertainties 说明，交由 Agent 复核。
