#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""extract_mechanism.py — 从机制材料抽取结构化 mechanism.json。

输入：机制材料文本文件（.md/.txt/.json）或 --text 直接给出。
输出：mechanism.json，含：
  - entities: id,label,display_name,kind,species,synonyms,compartment,source_ref,evidence
  - relations: source,target,relation,marker,line_style,direction,confidence,evidence,phrase,feedback
  - uncertainties: 关系/区室/命名无法判定处，逐条记录（不臆造）

设计原则（对应"画得像却不对"的常见错误）：
  1. 关系词->边语义由 config/interaction_map.json 规则化判定，激活/抑制/结合/修饰/转运分开；
  2. 判定不出一律 relation=unknown + uncertainty，绝不默认激活或默认方向；
  3. 方向只由材料明确上下游词或实体区室层级推出，无证据标 direction=unknown；
  4. 基因/蛋白书写区分（species 前缀、guess_kind），同义名归一到主名；
  5. 每条实体/关系都带 source_ref（材料句子原文），可回溯。

注意：规则抽取是"候选"，Agent 应按 SKILL.md 对 entities/relations 复核后再绘图。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    read_json, read_text, write_json, sha256_file, split_sentences,
    guess_kind, species_prefix, strip_species, normalize_label, utc_now,
)

SKILL_ROOT = Path(__file__).resolve().parent.parent

_LATIN_TOKEN = re.compile(r"\b[A-Za-z][A-Za-z0-9\-]{1,24}\b")
_GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta"}
_ENT_HINT = re.compile(
    r"(?:因子|蛋白|基因|酶|激酶|受体|复合物|通路|信号|细胞|配体|转录|"
    r"kinase|receptor|factor|protein|gene|complex|ligand|enzyme|cyclin|"
    r"mRNA|RNA|DNA|ATP|GDP|GTP|PIP2|AKT|MAPK|ERK|JAK|STAT|"
    r"步骤|阶段|流程|过程|任务|模块|组件|材料|样本|方法|技术|结果|产物|"
    r"step|stage|process|module|component|material|method|sample|output|input)", re.I
)
_STOP = set("""the a an and or of to in on for by with from into via is are was were be been
this that these those it its their our his her as at we they he she not no but if then than
图 表 研究 结果 表明 显示 发现 提示 方法 数据 分析 实验 我们 他们 该 这 其 中 的 和 与 或 在 对 为 是 了
细胞 作用 过程 影响 水平 表达量 显著性 条件 处理 组 案例 材料 之下 以上 通过 采用 依据""".split())

# 英文生物类型/描述词（机制语境里是修饰语，不是独立实体）："EGF ligand" 的实体是 EGF、
# "receptor EGFR" 的实体是 EGFR。加入 _STOP 避免把描述词画成节点。
_STOP |= set("""ligand receptor protein gene kinase factor complex enzyme transcription
adaptor adapter adapters bound state dimer monomer subunit cofactor substrate product
inhibitor activator agonist antagonist signaling pathway nucleus membrane cytoplasm
cytosol plasma dimerization autophosphorylation target messenger effector
residue domain motif region site cell type""".split())

# 小分子/第二信使：机制图里它们是"实体但非基因/蛋白"，按 small_molecule 画（六边形）
_SMALL_MOLECULES = {"GDP", "GTP", "ATP", "ADP", "AMP", "CAMP", "CGMP",
                    "PIP2", "PIP3", "PIP", "DAG", "IP3", "CA2", "NADPH", "NADH", "FADH2"}


def _strip_state_prefix(base: str) -> str:
    """GTP-RAS / GDP-RAS / phospho-ERK / p-ERK → RAS/ERK（修饰状态非独立实体）。

    p-/P- 必须带连字符（避免把 PTEN 误拆成 TEN）；核苷酸/phospho 前缀可裸可连字符。
    """
    for pref in ("phospho-", "phospho", "GTP-", "GDP-", "ATP-", "ADP-", "p-", "P-"):
        if base.startswith(pref):
            rest = base[len(pref):]
            if len(rest) >= 2 and rest[0].isalpha() and rest.upper() not in _SMALL_MOLECULES:
                return rest
    return base


def _norm_token(tok: str) -> str:
    t = tok.strip()
    for g, e in _GREEK.items():
        t = t.replace(g, e).replace(g.upper(), e.capitalize())
    return t


def _entity_label(tok: str, sentence: str = "") -> Optional[Dict[str, Any]]:
    sp = species_prefix(tok)
    base = normalize_label(_norm_token(tok))
    if not base or base.lower() in _STOP or len(base) < 2:
        return None
    if re.fullmatch(r"[\d\.%]+", base):
        return None
    # 状态前缀剥离：GTP-RAS → RAS（GTP- 是结合状态，不是独立实体）
    base = _strip_state_prefix(base)
    # 剥离后可能剩描述词（GDP-bound → bound），再查一次 _STOP
    if not base or base.lower() in _STOP or len(base) < 2:
        return None
    # 小分子/第二信使
    if base.upper() in _SMALL_MOLECULES:
        kind = "small_molecule"
    else:
        kind = guess_kind(base)
        # 机制上下文：全大写拉丁名（EGFR/RAS/MEK/ERK）多为蛋白；仅紧跟"基因/gene/mRNA/转录本"
        # 语境才判 gene（如"FOS 基因的表达"）。避免把整条信号通路的蛋白全画成斜体基因。
        if kind == "gene":
            pos = sentence.find(tok)
            after = sentence[pos + len(tok): pos + len(tok) + 10] if pos >= 0 else ""
            if not re.search(r"基因|gene|mRNA|转录本|转录", after, re.I):
                kind = "protein"
    return {
        "id": re.sub(r"[^A-Za-z0-9\u4e00-\u9fff]+", "_", base).strip("_") or "entity",
        "label": base,
        "display_name": base,
        "species": sp or "",
        "kind": kind,
        "synonyms": [tok] if sp else [],
        "compartment": "unknown",
        "transmembrane": False,
        "source_ref": "",
        "evidence": "auto-extracted",
    }


def _extract_latin_entities(sentence: str) -> List[Dict[str, Any]]:
    out = []
    for m in _LATIN_TOKEN.finditer(sentence):
        tok = m.group(0)
        if tok.lower() in _STOP or len(tok) < 2:
            continue
        ctx = sentence[max(0, m.start() - 6):m.end() + 8]
        is_bio = (
            bool(species_prefix(tok))
            or (tok.isupper() and len(tok) >= 2)
            or bool(_ENT_HINT.search(tok))
            or bool(re.search(r"(蛋白|因子|受体|基因|酶|激酶|复合物)\s*$", ctx[: len(tok) + 2]))
        )
        if not is_bio:
            continue
        ent = _entity_label(tok, sentence)
        if ent:
            out.append(ent)
    return out


def _load_map() -> Dict[str, Any]:
    return read_json(SKILL_ROOT / "config" / "interaction_map.json", {})


def _load_compartments() -> Dict[str, Any]:
    return read_json(SKILL_ROOT / "config" / "compartments.json", {})


def _load_synonyms() -> Dict[str, Any]:
    return read_json(SKILL_ROOT / "config" / "synonyms.json", {})


def normalize_synonym(ent: Dict[str, Any], syn: Dict[str, Any]) -> None:
    """归一旧名/别名到 canonical，保留原写法到 synonyms。

    ERBB1/HER1→EGFR、FRAP1→MTOR 等是权威旧名，应归一以免画成多个节点。
    kind 由全大写猜测而来并不可靠，故归一时**采信别名表标注的 kind**（更权威），
    但把"原猜测 kind"写进 `alias_kind_hint`，供复核工作表提示 Agent 确认基因/蛋白。
    这样既不漏归一，也不把判断藏起来。
    """
    label = ent.get("label", "")
    for rule in syn.get("rules", []):
        canonical = rule.get("canonical", "")
        aliases = rule.get("aliases", [])
        if label == canonical:
            for a in aliases:
                if a not in ent.get("synonyms", []):
                    ent.setdefault("synonyms", []).append(a)
            return
        if label in aliases:
            # 同名基因/蛋白不合并：若上下文已判为蛋白（无"基因"语境）而规则目标是基因
            # 符号（如 AKT 蛋白 vs AKT1 基因、p53 蛋白 vs TP53 基因），保持蛋白写法不并入，
            # 由 C11 负责拦截真正的同名混淆。SKILL.md 明确"同名基因与蛋白不可合并"。
            if rule.get("kind") == "gene" and ent.get("kind") == "protein":
                return
            if label not in ent.get("synonyms", []):
                ent.setdefault("synonyms", []).append(label)
            ent["alias_kind_hint"] = {"alias": label, "guessed_kind": ent.get("kind", "")}
            ent["label"] = canonical
            ent["display_name"] = canonical
            ent["id"] = re.sub(r"[^A-Za-z0-9\u4e00-\u9fff]+", "_", canonical).strip("_")
            if rule.get("kind"):
                ent["kind"] = rule["kind"]  # 采信权威标注
            return


def classify_relation(sentence: str, imap: Dict[str, Any]) -> Dict[str, Any]:
    """按 interaction_map 判定关系。优先 phrases，再 keywords。

    关键修正：过滤"激活的 EGFR""抑制性 T 细胞"这类**定语**形式的误命中——
    定语修饰实体，不表达边动作。做法是把命中位置后面紧跟"的/性/状态"的
    匹配判为定语并跳过；同时"X 的活化/表达"里落在句尾且与 source 主语相连的
    抽象名词，也降权。宁可判 unknown 让 Agent 复核，也不把结合画成激活。
    """
    low = sentence.lower()
    # 状语结构优先："通过/经/借助 + 手段动词 + 宾语 + 核心调控动词"里，真正表达调控
    # 论断的是核心动词，而非手段动词。
    # 例："PTEN 通过去磷酸化 PIP3 抑制 AKT 的活化" 主论断是"抑制 AKT"（inhibition），
    # 不能被"去磷酸化"这个手段带成 phosphorylation——画错端点=错误论断。
    # 保守策略：仅当核心调控动词(抑制/激活/...)出现在手段动词(去磷酸化/磷酸化/泛素化)
    # 之后时才从核心动词处截取主干；否则保持整句。避免误伤"通过实验验证""蛋白经核转位"。
    _CORE_WORDS = ("抑制", "阻断", "激活", "促进", "募集", "招募", "结合", "转位", "转运", "下调", "上调")
    _MEANS_WORDS = ("去磷酸化", "磷酸化", "泛素化", "降解")
    search_text = sentence
    m_adv = re.search(r"通过|经由|借助|利用", sentence)
    if m_adv:
        after = sentence[m_adv.end():]
        core_hits = [(after.find(w), w) for w in _CORE_WORDS if after.find(w) >= 0]
        mean_hits = [(after.find(w), w) for w in _MEANS_WORDS if after.find(w) >= 0]
        if core_hits:
            core_pos = min(core_hits)
            mean_pos = min(mean_hits) if mean_hits else (10 ** 6, "")
            if core_pos[0] > mean_pos[0]:  # 核心动词在手段动词之后 => 主干论断
                tail = after[core_pos[0]:]
                if len(tail.strip()) >= 2:
                    search_text = tail
    # 英文状语 "X inhibits Y by dephosphorylating Z"：核心论断在 "by/via/through" 之前
    m_adv_en = re.search(r"\b(by|via|through)\b", sentence, re.I)
    if m_adv_en and search_text == sentence:
        before = sentence[: m_adv_en.start()]
        # 前段须含调控动词，否则保持整句（避免把 "phosphorylated by X" 被动句误截）
        if re.search(r"(activ|inhibit|suppress|recruit|bind|phosphorylat|ubiquitinat|translocat|express|promot|upregulat|downregulat)", before, re.I):
            search_text = before.strip()
    low = search_text.lower()

    # 名词化过程："X 促进/诱导/介导 Y 的 [磷酸化/泛素化/表达/募集/转运/结合/激活]" →
    # 关系是后面的过程名词（"EGFR 诱导 ERK 的磷酸化"= EGFR 磷酸化 ERK），不是泛化的"促进→activation"。
    # 仅当有促进类谓语时才把过程名词当主关系；"AKT 的活化"这类无谓语抽象名词仍走原过滤丢弃，
    # "抑制 AKT 的活化"（抑制不在促进清单）也仍走 inhibition，不受影响。
    _PROC_NOM = {"磷酸化": "phosphorylation", "泛素化": "ubiquitination", "表达": "expression",
                 "募集": "recruitment", "转运": "translocation", "结合": "binding",
                 "激活": "activation", "活化": "activation"}
    m_nom = re.search(r"的\s*([\u4e00-\u9fff]{2,6})[。；;！？]?$", sentence)
    if m_nom and re.search(r"促进|诱导|介导|导致|引起|触发|增强|上调|驱动", sentence):
        proc = m_nom.group(1)
        rel_nom = _PROC_NOM.get(proc)
        if rel_nom and rel_nom in imap.get("relations", {}):
            return _rel_result(rel_nom, proc, imap["relations"][rel_nom], search_text)

    # 特异性高的语义优先于泛化的 activation/expression：
    # "RAF 磷酸化 MEK"同时含"激活"语境时应判 phosphorylation，
    # "抑制 AKT 的活化"应判 inhibition 而非被句尾"活化"带成 activation。
    specificity = ["phosphorylation", "ubiquitination", "inhibition", "binding",
                   "recruitment", "translocation", "expression", "activation",
                   "containment", "parallel", "upstream_downstream", "causal", "negative", "temporal"]
    keys = [k for k in specificity if k in imap.get("relations", {})]
    keys += [k for k in imap.get("relations", {}) if k not in keys and k != "unknown"]
    order = keys + ["unknown"]
    attrib_suffix = ("的", "性", "状态", "作用", "程度")
    # 位置名词关系词（上游/下游）以"X 的上游/下游"表达关系，是合法论断，不适用
    # 下面的"的+句尾=抽象名词"过滤（该过滤针对"AKT 的活化""基因的表达"这类生物名词）。
    _POSITIONAL_REL = ("上游", "下游", "upstream", "downstream")

    def hit_pos(token: str):
        pos = low.find(token.lower())
        if pos < 0:
            return -1
        tail = low[pos + len(token): pos + len(token) + 2]
        # 关系词后紧跟"的/性"多为定语（"激活的EGFR""抑制性"）
        if tail and tail[0] in "的性":
            return -1
        # "结合状态/形式/型/能力/位点"是修饰状态（GDP 结合状态 = GDP-bound），
        # 不是结合关系（A 结合 B）；否则"SOS 促进 RAS 由 GDP 结合状态转换…"会被误判 binding。
        if token == "结合" and low[pos + len(token): pos + len(token) + 4][:2] in ("状态", "形式", "能力", "位点"):
            return -1
        # 关系词前紧跟"的"且已到分句尾部：多为抽象名词（"AKT 的活化""基因的表达"），
        # 不是独立动作，降权 —— 让句子里真正的动词（抑制/募集）胜出。
        # 但"上游/下游"例外："数据清洗是特征提取的上游"正是上下游关系的标准表达。
        head = low[max(0, pos - 1):pos]
        trailing = low[pos + len(token):].strip(" 。；，,;")
        if head == "的" and not trailing and token not in _POSITIONAL_REL:
            return -1
        return pos

    for rel in order:
        cfg = imap["relations"].get(rel, {})
        for phrase in cfg.get("phrases", []):
            pos = hit_pos(phrase)
            if pos >= 0:
                if _has_negation(search_text, pos):
                    return _rel_result("unknown", "否定:" + phrase, imap["relations"]["unknown"], search_text)
                return _rel_result(rel, phrase, cfg, search_text)
    for rel in order:
        cfg = imap["relations"].get(rel, {})
        for kw in cfg.get("keywords", []):
            pos = hit_pos(kw)
            if pos >= 0:
                if _has_negation(search_text, pos):
                    return _rel_result("unknown", "否定:" + kw, imap["relations"]["unknown"], search_text)
                return _rel_result(rel, kw, cfg, search_text)
    return _rel_result("unknown", "", imap["relations"]["unknown"], search_text)


def _rel_result(rel: str, phrase: str, cfg: Dict[str, Any], assertion: str = "") -> Dict[str, Any]:
    return {
        "relation": rel, "phrase": phrase, "marker": cfg.get("marker", "none"),
        "line_style": cfg.get("line_style", "solid"),
        "color_key": cfg.get("color_key", rel),
        "confidence": cfg.get("default_confidence", "low"),
        "assertion": assertion,
    }


_NEGATION_RE = re.compile(r"不|并未|并不|未|无法|无非|非|没有|别|莫|不再|不能|不会|无")


def _has_negation(text: str, verb_pos: int) -> bool:
    """检查关系动词前 1~6 个字符内是否有否定词（"不激活""并不抑制""未上调""无法磷酸化"）。

    "X 不激活 Y" 说的是"不发生激活"，不是"X 抑制 Y"——否定句不能画成正向边，
    应降级为 unknown（宁可 unknown 不臆造），由 Agent 依材料决定是否画成抑制/无效应。
    """
    before = text[max(0, verb_pos - 6):verb_pos]
    return bool(_NEGATION_RE.search(before))


def _split_clause(sentence: str) -> List[str]:
    return [c.strip() for c in re.split(r"[，,；;：:]", sentence) if c.strip()]


def _entity_pos(text: str, label: str) -> int:
    """词边界实体定位：EGF 不应匹配 EGFR 内部的 EGF（否则'autophosphorylation' 会误判 EGF→EGFR）。

    拉丁实体用词边界（前后不得是字母/数字/连字符），中文/通用名用普通子串。
    """
    if re.search(r"[A-Za-z]", label):
        m = re.search(r"(?<![A-Za-z0-9])" + re.escape(label) + r"(?![A-Za-z0-9])", text)
        return m.start() if m else -1
    return text.find(label)


def _source_target(clause: str, entities: List[Dict[str, Any]], imap: Dict[str, Any]
                   ) -> Tuple[Optional[str], Optional[str], str]:
    """在分句里按出现顺序取前两个不同实体作为 (source,target)。

    方向仅在明确下游词落在 target 侧、或上游词落在 source 侧时才声明 forward；
    否则 direction=unknown（不把叙述顺序默认为事实方向）。
    """
    found: List[Tuple[int, str]] = []
    for e in entities:
        idx = _entity_pos(clause, e["label"])
        if idx >= 0:
            found.append((idx, e["label"]))
    found.sort()
    # 只按"完全相同 label"去重：EGF vs EGFR、MEK vs MEK1 是不同实体（前缀关系，都保留）。
    # 状态前缀（GTP-RAS→RAS）已在实体抽取阶段剥离，这里无需再做子串去重。
    uniq: List[Tuple[int, str]] = []
    for pos, lab in found:
        if lab not in [o[1] for o in uniq]:
            uniq.append((pos, lab))
    if len(uniq) < 2:
        return None, None, "unknown"
    src, tgt = uniq[0][1], uniq[1][1]
    hints = imap.get("direction_hints", {})
    tgt_ctx = clause[clause.find(tgt):] if tgt in clause else clause
    src_ctx = clause[: clause.find(src) + len(src)] if src in clause else clause
    if any(w in tgt_ctx for w in hints.get("downstream_words", [])):
        direction = "forward"
    elif any(w in src_ctx for w in hints.get("upstream_words", [])):
        direction = "forward"
    else:
        direction = "unknown"
    return src, tgt, direction


def _source_target_means(clause: str, entities: List[Dict[str, Any]]
                         ) -> Tuple[Optional[str], Optional[str]]:
    """手段状语：'X 通过[手段] 核心动词 Y' / 'X inhibits Y by [手段]' 的主干是 X→Y。

    例：'PTEN 通过去磷酸化 PIP3 抑制 AKT 的活化' 主干 = PTEN→AKT（inhibition），
    不能取 PTEN→PIP3（那是手段对象）；'PTEN inhibits AKT by dephosphorylating PIP3'
    主干 = PTEN→AKT。
    """
    m = re.search(r"通过|经由|借助|利用", clause)
    if m:
        pre, post = clause[: m.start()], clause[m.end():]
        src = next((e["label"] for e in entities if e["label"] in pre), None)
        core = re.search(r"抑制|阻断|激活|促进|募集|招募|结合|转位|转运|下调|上调|诱导", post)
        if not core:
            return src, None
        tail = post[core.end():]
        tgt = next((e["label"] for e in entities if e["label"] in tail and e["label"] != src), None)
        return src, tgt
    m_en = re.search(r"\b(by|via|through)\b", clause, re.I)
    if m_en:
        before = clause[: m_en.start()]
        found = [e["label"] for e in entities if e["label"] in before]
        if len(found) >= 2:
            return found[0], found[1]
        return (found[0] if found else None), None
    return None, None


def _is_passive(clause: str) -> bool:
    """被动语态：'ERK 被 MEK 磷酸化' / 'ERK is phosphorylated by MEK'。
    主动句里'被'与'be+过去分词+by'是明确的施动方向（by/被后是施动者），
    须交换源/靶，否则把方向画反=错误论断。"""
    if "被" in clause:
        return True
    return bool(re.search(r"\b(is|are|was|were|be|been|being)\s+\w+\s+by\b", clause, re.I))


def _source_target_passive(clause: str, entities: List[Dict[str, Any]]
                           ) -> Tuple[Optional[str], Optional[str], str]:
    """被动句源/靶：'X 被 Y 动词' → source=Y,target=X；'X is verb-ed by Y' → source=Y,target=X。
    施动者显式给出，方向明确，故 direction=forward。"""
    labels = [e["label"] for e in entities]
    if "被" in clause:
        m = clause.find("被")
        tgt = next((l for l in labels if _entity_pos(clause[:m], l) >= 0), None)
        src = next((l for l in labels if l != tgt and _entity_pos(clause[m + 1:], l) >= 0), None)
    else:
        mbe = re.search(r"\b(is|are|was|were|be|been|being)\b", clause, re.I)
        mby = re.search(r"\bby\b", clause, re.I)
        tgt = next((l for l in labels if mbe and _entity_pos(clause[:mbe.start()], l) >= 0), None)
        src = next((l for l in labels if l != tgt and mby and _entity_pos(clause[mby.end():], l) >= 0), None)
    if not src or not tgt:
        return None, None, "unknown"
    return src, tgt, "forward"


_DRUG_MARK = re.compile(r"([A-Za-z][A-Za-z0-9\-]{0,24})\s*(抑制剂|阻断剂|拮抗剂|激动剂|inhibitor|blocker|antagonist|agonist)", re.I)


def _drug_intervention(clause: str) -> Optional[Tuple[str, str]]:
    """'MEK 抑制剂阻断 MEK→ERK 磷酸化' / 'MEK inhibitor blocks MEK' →
    (药物实体名, 靶点) = ('MEK抑制剂'/'MEK inhibitor', 'MEK')。

    药物/外源干预的主语是药物，不是内源蛋白：MEK 抑制剂抑制 MEK，而非 MEK 抑制 ERK。
    """
    m = _DRUG_MARK.search(clause)
    if not m:
        return None
    target = m.group(1)
    suffix = m.group(2)
    sep = " " if re.match(r"^[A-Za-z]", suffix) else ""
    return (target + sep + suffix, target)


def _infer_compartment(sentence: str, ent: Dict[str, Any], comp: Dict[str, Any]) -> Tuple[str, bool, str]:
    lanes = comp.get("lanes", {})
    order = comp.get("lane_order", [])
    low = (sentence + " " + ent.get("label", "")).lower()
    for lane in order:
        for hw in lanes.get(lane, {}).get("hint_words", []):
            if hw and hw.lower() in low:
                tm = bool(lanes.get(lane, {}).get("transmembrane")) and lane == "membrane"
                return lane, tm, "hint:%s" % hw
    return "unknown", False, "no_compartment_evidence"


def deduplicate_entities(entities: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    by_label: Dict[str, Dict[str, Any]] = {}
    out: List[Dict[str, Any]] = []
    for e in entities:
        key = e["label"].lower()
        if key in by_label:
            prev = by_label[key]
            if e.get("species") and not prev.get("species"):
                prev["species"] = e["species"]
            if e.get("compartment") != "unknown" and prev.get("compartment") == "unknown":
                prev["compartment"] = e["compartment"]
                prev["transmembrane"] = e.get("transmembrane", False)
            continue
        by_label[key] = e
        out.append(e)
    return out


def extract(text: str, source_path: Optional[str] = None) -> Dict[str, Any]:
    imap = _load_map()
    comp = _load_compartments()
    syn = _load_synonyms()
    sentences = [s for s in split_sentences(text) if s.strip()]
    entities_all: List[Dict[str, Any]] = []
    relations: List[Dict[str, Any]] = []
    uncertainties: List[str] = []

    for sidx, sent in enumerate(sentences, 1):
        # 生物命名实体（拉丁词）由规则抽取；通用示意图的中文实体由 Agent 依材料
        # 写入 mechanism.json（规则只负责关系词判定与生物实体候选，不臆造中文分词）。
        ents = _extract_latin_entities(sent)
        for e in ents:
            normalize_synonym(e, syn)
            # 归一后复核机制语境：synonyms.json 可能把 AKT(蛋白) 归到 AKT1(基因) 并强制
            # kind=gene；若本句无"基因/gene/mRNA"语境，信号通路的 AKT 是蛋白，改回 protein。
            if e.get("kind") == "gene" and not re.search(r"基因|gene|mRNA|转录本|转录", sent, re.I):
                e["kind"] = "protein"
            e["source_ref"] = "S%02d: %s" % (sidx, sent[:180])
            e["quote"] = sent
            lane, tm, _ = _infer_compartment(sent, e, comp)
            e["compartment"] = lane
            e["transmembrane"] = tm
            if lane == "unknown":
                uncertainties.append("S%02d 实体 %s 未从材料判定区室，布局落 unknown 泳道" % (sidx, e["label"]))
            entities_all.append(e)
        feedback = any(kw in sent.lower() for kw in imap.get("feedback_keywords", []))
        for clause in _split_clause(sent):
            # 药物/外源干预优先：'MEK 抑制剂阻断 MEK→ERK' 主语是药物，靶点是 MEK，
            # 不是 MEK 抑制 ERK。生成药物实体 + 药物→靶点 inhibition，并注明外源干预。
            drug = _drug_intervention(clause)
            if drug:
                drug_label, target = drug
                if target in [e["label"] for e in entities_all]:
                    drug_id = re.sub(r"[^A-Za-z0-9\u4e00-\u9fff]+", "_", drug_label).strip("_")
                    if drug_id not in [e["id"] for e in entities_all]:
                        entities_all.append({
                            "id": drug_id, "label": drug_label, "display_name": drug_label,
                            "kind": "small_molecule", "species": "", "synonyms": [],
                            "compartment": "unknown", "transmembrane": False,
                            "source_ref": "S%02d: %s" % (sidx, sent[:180]),
                            "evidence": "auto-extracted (drug)",
                            "quote": sent,
                        })
                    relations.append({
                        "id": "e%03d" % (len(relations) + 1),
                        "source": drug_label, "target": target,
                        "relation": "inhibition", "marker": "tbar",
                        "line_style": "solid", "color_key": "inhibition",
                        "direction": "unknown", "confidence": "medium",
                        "phrase": "药物干预", "feedback": False,
                        "source_ref": "S%02d: %s" % (sidx, clause[:120]),
                        "evidence": clause[:160],
                        "quote": clause,
                    })
                    uncertainties.append("S%02d 关系 %s->%s 为药物/外源干预，非内源调控，须复核靶点" %
                                         (sidx, drug_label, target))
                    continue
            # 关系按分句判定：整句判定会被"激活的 EGFR"这类定语或
            # "抑制 AKT 的活化"里句尾的"活化"带偏，把抑制画成激活。
            rel = classify_relation(clause, imap)
            # 被动语态优先于手段状语：'ERK 被 MEK 磷酸化'/'X is phosphorylated by Y' 的
            # by 是施动者不是手段，须交换源/靶，否则方向画反=错误论断。
            # 手段状语：'X 通过[手段] 核心动词 Y' / 'X inhibits Y by [手段]' 取主干 X→Y。
            if _is_passive(clause):
                src, tgt, direction = _source_target_passive(clause, ents)
            elif re.search(r"通过|经由|借助|利用|\b(by|via|through)\b", clause, re.I):
                src, tgt = _source_target_means(clause, ents)
                direction = "unknown"
            else:
                src, tgt, direction = _source_target(clause, ents, imap)
            if not src or not tgt or src == tgt:
                continue
            relations.append({
                "id": "e%03d" % (len(relations) + 1),
                "source": src, "target": tgt,
                "relation": rel["relation"], "marker": rel["marker"],
                "line_style": rel["line_style"], "color_key": rel["color_key"],
                "direction": direction, "confidence": rel["confidence"],
                "phrase": rel["phrase"], "feedback": feedback and rel["marker"] in ("arrow", "tbar"),
                "source_ref": "S%02d: %s" % (sidx, clause[:120]),
                "evidence": clause[:160],
                "quote": clause,
            })
            if str(rel["phrase"]).startswith("否定:"):
                uncertainties.append("S%02d 关系 %s->%s 为否定句（%s），未断言正向关系，标 unknown 待复核" %
                                     (sidx, src, tgt, clause[:60]))
            if direction == "unknown":
                uncertainties.append("S%02d 关系 %s->%s 缺方向证据，标 direction=unknown" % (sidx, src, tgt))

    entities = deduplicate_entities(entities_all)
    labels = {e["label"] for e in entities}
    valid = []
    for r in relations:
        if r["source"] in labels and r["target"] in labels:
            valid.append(r)
        else:
            uncertainties.append("关系 %s->%s 端点未落在已识别实体，已丢弃" % (r["source"], r["target"]))
    return {
        "schema_version": "science-diagram/mechanism-1.0",
        "source": source_path or "inline-text",
        "source_sha256": sha256_file(source_path) if source_path and Path(source_path).exists() else "",
        "extracted_at": utc_now(),
        "entities": entities,
        "relations": valid,
        "uncertainties": uncertainties,
        "note": "规则抽取候选，须由 Agent 复核 entities/relations 后绘图；不得视为标准答案。",
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="从机制材料抽取结构化 mechanism.json")
    ap.add_argument("--material", help="机制材料文本文件(.md/.txt/.json)")
    ap.add_argument("--text", help="直接给出机制材料文本")
    ap.add_argument("--out", required=True, help="输出 mechanism.json")
    args = ap.parse_args(argv)

    if args.material:
        raw = read_text(args.material)
        if args.material.lower().endswith(".json"):
            try:
                obj = json.loads(raw)
                def gather(o):
                    if isinstance(o, str):
                        yield o
                    elif isinstance(o, dict):
                        for v in o.values():
                            yield from gather(v)
                    elif isinstance(o, list):
                        for v in o:
                            yield from gather(v)
                raw = "\n".join(gather(obj))
            except Exception:
                pass
        source = args.material
    elif args.text:
        raw = args.text
        source = None
    else:
        ap.error("需要 --material 或 --text 之一")
        return 2

    result = extract(raw, source)
    write_json(args.out, result)
    print("[extract_mechanism] entities=%d relations=%d uncertainties=%d -> %s" %
          (len(result["entities"]), len(result["relations"]), len(result["uncertainties"]), args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
