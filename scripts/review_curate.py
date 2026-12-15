#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""review_curate.py — 候选→复核→定稿协议（把 LLM/Agent 的科学判断写回图面的正式通道）。

背景：题面明确 "scientific judgement remains native/LLM Judge"。规则抽取
（extract_mechanism.py）只是候选，会误判关系语义（如把"促进 RAS 由 GDP 转为 GTP"
判成 binding）。本脚本提供可核验的两阶段协议：

  make-sheet : 候选 mechanism.json -> review_sheet.json
    每条实体/关系列出候选值 + 材料证据原句 + 自动标注的 risk_flags（易错点高亮），
    供 Agent/LLM 逐条判定 decision = confirm / correct / reject。

  apply      : review_sheet.json + 候选 mechanism.json -> 定稿 mechanism.json + curation_log.json
    按 decision 覆盖字段、丢弃 reject 项、重算 marker/line_style/color_key，
    并逐条记录 from->to / reason / evidence 差异（curation_log 即"增益可验证性"硬证据）。

设计原则：不代替科学判断，只保证"判断能进入图面、且差异可被独立复核"。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_json, write_json, utc_now  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parent.parent

# 可被 correct 覆盖的安全字段白名单（科学事实字段允许 Agent 依材料纠正，
# 但每条覆盖都必须写 reason，并进入 curation_log）
ENTITY_FIELDS = {"label", "display_name", "kind", "species", "compartment",
                 "transmembrane", "entity_id", "source_ref", "synonyms", "quote"}
REL_FIELDS = {"source", "target", "relation", "direction", "confidence",
              "phrase", "feedback", "marker", "line_style", "color_key", "evidence", "quote"}
VALID_DECISION = {"confirm", "correct", "reject"}


def _imap() -> Dict[str, Any]:
    return read_json(SKILL_ROOT / "config" / "interaction_map.json", {})


def _relation_risk_flags(rel: Dict[str, Any], imap: Dict[str, Any]) -> List[str]:
    """自动高亮关系易错点——把 Agent 的注意力引到最可能"画得像却不对"的边上。"""
    flags: List[str] = []
    relation = rel.get("relation", "")
    phrase = (rel.get("phrase") or "").lower()
    evidence = (rel.get("evidence") or "").lower()
    conf = (rel.get("confidence") or "").lower()

    if relation == "unknown":
        flags.append("关系未判定：请依材料确定激活/抑制/结合/修饰；判不出才保留 unknown")
    if rel.get("direction") == "unknown":
        flags.append("方向未判定：确认上下游后再定方向；无证据才保留 unknown")
    if conf == "low":
        flags.append("低置信：核对证据强度，必要时升级/降级 confidence")
    # 已知误判模式：名词性"结合状态/表达上调"被当成动作关系
    if relation == "binding" and any(w in evidence for w in ("促进", "激活", "诱导", "上调")):
        flags.append("binding 但证据含'促进/激活/诱导'：核对是否应为 activation 而非名词'结合状态'")
    if relation == "activation" and any(w in evidence for w in ("结合", "募集", "磷酸化")):
        flags.append("activation 但证据含'结合/募集/磷酸化'：核对主谓动词，避免定语带偏")
    if relation == "phosphorylation" and any(w in evidence for w in ("抑制", "阻断", "下调")):
        flags.append("phosphorylation 但证据含'抑制'：核对主关系是否为 inhibition（修饰是手段）")
    if relation == "expression" and any(w in phrase + evidence for w in ("去磷酸化", "降解")):
        flags.append("expression 但证据含'去磷酸化/降解'：核对是否修饰或泛素化")
    if rel.get("feedback"):
        flags.append("反馈边：确认是内源负/正反馈还是外源药物干预，并在 uncertainties 说明")
    return flags


def _entity_risk_flags(ent: Dict[str, Any], synonyms_cfg: Dict[str, Any]) -> List[str]:
    flags: List[str] = []
    label = ent.get("label", "")
    kind = ent.get("kind", "")
    if ent.get("compartment") == "unknown":
        flags.append("区室未判定：确认胞外/膜/胞质/核内；跨膜受体须落 membrane")
    if ent.get("transmembrane") and ent.get("compartment") != "membrane":
        flags.append("跨膜标记与区室冲突：跨膜实体必须落 membrane")
    if not ent.get("species") and label and label[0].isupper() and len(label) <= 6 and label.isupper():
        flags.append("全大写基因名无物种前缀：确认物种（hsa/mmu...）与 gene/protein 书写")
    hint = ent.get("alias_kind_hint")
    if hint:
        flags.append("旧名%s已归一到%s，别名表判 kind=%s、原猜测=%s；请确认基因/蛋白书写" %
                     (hint.get("alias"), label, ent.get("kind"), hint.get("guessed_kind")))
    # 同名基因/蛋白歧义：命中别名表但 kind 可能与 canonical 冲突
    for rule in synonyms_cfg.get("rules", []):
        if label == rule.get("canonical") or label in rule.get("aliases", []):
            if kind and rule.get("kind") and kind != rule["kind"]:
                flags.append("命名歧义：%s 别名表标注 kind=%s，当前 kind=%s；请核对基因/蛋白" %
                             (label, rule["kind"], kind))
            if label != rule.get("canonical"):
                flags.append("旧名/别名：%s 建议归一到 %s（旧名存入 synonyms）" %
                             (label, rule.get("canonical")))
            break
    return flags


def make_sheet(mech: Dict[str, Any]) -> Dict[str, Any]:
    imap = _imap()
    syn = read_json(SKILL_ROOT / "config" / "synonyms.json", {})
    entities = []
    for e in mech.get("entities", []):
        entities.append({
            "id": e.get("id", ""), "label": e.get("label", ""),
            "kind": e.get("kind", ""), "species": e.get("species", ""),
            "compartment": e.get("compartment", ""),
            "transmembrane": bool(e.get("transmembrane", False)),
            "entity_id": e.get("entity_id", ""),
            "evidence": e.get("source_ref", "") or e.get("evidence", ""),
            "quote": e.get("quote", "") or "",
            "risk_flags": _entity_risk_flags(e, syn),
            "decision": "confirm", "overrides": {}, "reason": "",
        })
    relations = []
    for r in mech.get("relations", []):
        relations.append({
            "id": r.get("id", ""), "source": r.get("source", ""), "target": r.get("target", ""),
            "relation": r.get("relation", ""), "marker": r.get("marker", ""),
            "direction": r.get("direction", ""), "confidence": r.get("confidence", ""),
            "phrase": r.get("phrase", ""), "feedback": bool(r.get("feedback", False)),
            "evidence": r.get("evidence", "") or r.get("source_ref", ""),
            "quote": r.get("quote", "") or "",
            "risk_flags": _relation_risk_flags(r, imap),
            "decision": "confirm", "overrides": {}, "reason": "",
        })
    n_risk = sum(1 for x in entities + relations if x["risk_flags"])
    return {
        "schema_version": "science-diagram/review-sheet-1.0",
        "generated_at": utc_now(),
        "source": mech.get("source", ""),
        "source_sha256": mech.get("source_sha256", ""),
        "how_to": (
            "逐条判 decision：confirm=候选正确 / correct=用 overrides 覆盖字段并在 reason 写依据 / "
            "reject=删除该项并在 reason 写依据。带 risk_flags 的条目是易错高亮，必须重点核对材料原句。"
            "填完用 review_curate.py apply 生成定稿 mechanism 与 curation_log。"
        ),
        "summary": {"entities": len(entities), "relations": len(relations), "flagged": n_risk},
        "entities": entities,
        "relations": relations,
    }


def _remap_relation_fields(rel: Dict[str, Any], imap: Dict[str, Any],
                           keep_confidence: bool = False) -> None:
    """relation 改变时重算端点语义与证据强度，避免"改了关系没改箭头/线宽"的不自洽。

    marker/line_style/color_key 一律按新 relation 重算；confidence 也按新 relation 的
    default_confidence 重算（线宽编码证据强度，必须同步），除非人工在 overrides 里显式
    指定了 confidence（keep_confidence=True）。
    """
    cfg = imap.get("relations", {}).get(rel.get("relation", ""), {})
    if cfg:
        rel["marker"] = cfg.get("marker", rel.get("marker", "none"))
        rel["line_style"] = cfg.get("line_style", rel.get("line_style", "solid"))
        rel["color_key"] = cfg.get("color_key", rel.get("relation", "unknown"))
        if not keep_confidence and cfg.get("default_confidence"):
            rel["confidence"] = cfg["default_confidence"]


def apply_sheet(mech: Dict[str, Any], sheet: Dict[str, Any]) -> Dict[str, Any]:
    imap = _imap()
    changes: List[Dict[str, Any]] = []
    stats = {"entities_confirmed": 0, "entities_corrected": 0, "entities_rejected": 0,
             "relations_confirmed": 0, "relations_corrected": 0, "relations_rejected": 0}
    new_uncertainties = list(mech.get("uncertainties", []))

    # 实体
    ent_by_id = {str(e.get("id")): e for e in mech.get("entities", [])}
    keep_entities: List[Dict[str, Any]] = []
    rejected_ent_ids = set()
    for rv in sheet.get("entities", []):
        eid = str(rv.get("id", ""))
        e = ent_by_id.get(eid)
        if not e:
            continue
        decision = rv.get("decision", "confirm")
        if decision not in VALID_DECISION:
            decision = "confirm"
        if decision == "reject":
            rejected_ent_ids.add(e.get("label", ""))
            stats["entities_rejected"] += 1
            changes.append({"scope": "entity", "id": eid, "action": "reject",
                            "reason": rv.get("reason", ""), "evidence": rv.get("evidence", "")})
            new_uncertainties.append("复核删除实体 %s：%s" % (e.get("label", ""), rv.get("reason", "") or "无理由"))
            continue
        if decision == "correct":
            ov = rv.get("overrides") or {}
            for k, v in ov.items():
                if k in ENTITY_FIELDS and k in e:
                    changes.append({"scope": "entity", "id": eid, "field": k,
                                    "from": e.get(k), "to": v,
                                    "reason": rv.get("reason", ""), "evidence": rv.get("evidence", "")})
                    e[k] = v
            if any(k in ov for k in ("label", "kind", "species")) and "quote" not in ov:
                new_uncertainties.append("实体 %s 复核改语义字段但未同步 quote：请确认逐字原文仍支持定稿" % eid)
            stats["entities_corrected"] += 1
        else:
            stats["entities_confirmed"] += 1
        keep_entities.append(e)

    # 关系：reject 的实体连带删除引用它的边
    rel_by_id = {str(r.get("id")): r for r in mech.get("relations", [])}
    keep_rels: List[Dict[str, Any]] = []
    for rv in sheet.get("relations", []):
        rid = str(rv.get("id", ""))
        r = rel_by_id.get(rid)
        if not r:
            continue
        decision = rv.get("decision", "confirm")
        if decision not in VALID_DECISION:
            decision = "confirm"
        if decision == "reject" or r.get("source") in rejected_ent_ids or r.get("target") in rejected_ent_ids:
            stats["relations_rejected"] += 1
            changes.append({"scope": "relation", "id": rid, "action": "reject",
                            "reason": rv.get("reason", ""), "evidence": rv.get("evidence", "")})
            new_uncertainties.append("复核删除关系 %s->%s：%s" %
                                     (r.get("source", ""), r.get("target", ""), rv.get("reason", "") or "无理由"))
            continue
        if decision == "correct":
            ov = rv.get("overrides") or {}
            for k, v in ov.items():
                if k in REL_FIELDS and k in r:
                    changes.append({"scope": "relation", "id": rid, "field": k,
                                    "from": r.get(k), "to": v,
                                    "reason": rv.get("reason", ""), "evidence": rv.get("evidence", "")})
                    r[k] = v
            if "relation" in ov:  # 关系变了必须重算端点/线宽，防止箭头与语义脱节
                _remap_relation_fields(r, imap, keep_confidence="confidence" in ov)
            if any(k in ov for k in ("source", "target", "relation")) and "quote" not in ov:
                new_uncertainties.append("关系 %s 复核改语义字段但未同步 quote：请确认逐字原文仍支持定稿" % rid)
            stats["relations_corrected"] += 1
            if not (rv.get("reason") or "").strip():
                new_uncertainties.append("关系 %s 被 correct 但未写依据，请人工确认" % rid)
        else:
            stats["relations_confirmed"] += 1
        keep_rels.append(r)

    final = dict(mech)
    final["entities"] = keep_entities
    final["relations"] = keep_rels
    final["uncertainties"] = new_uncertainties
    final["curation"] = {
        "protocol": "candidate -> review -> curated",
        "curated_at": utc_now(),
        "stats": stats,
        "change_count": len(changes),
    }
    log = {
        "schema_version": "science-diagram/curation-log-1.0",
        "generated_at": utc_now(),
        "source": mech.get("source", ""),
        "source_sha256": mech.get("source_sha256", ""),
        "candidate_counts": {"entities": len(mech.get("entities", [])),
                             "relations": len(mech.get("relations", []))},
        "curated_counts": {"entities": len(keep_entities), "relations": len(keep_rels)},
        "stats": stats,
        "changes": changes,
        "note": "逐条记录规则候选与 LLM/Agent 定稿的差异，是'增益可验证性'与'结果可核验性'的证据。",
    }
    return {"mechanism": final, "log": log}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="候选→复核→定稿协议")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("make-sheet", help="生成复核工作表")
    p1.add_argument("--mechanism", required=True)
    p1.add_argument("--out", required=True)

    p2 = sub.add_parser("apply", help="应用复核定稿，产出定稿 mechanism + curation_log")
    p2.add_argument("--mechanism", required=True, help="候选 mechanism（原始）")
    p2.add_argument("--sheet", required=True, help="已填写 decision 的复核工作表")
    p2.add_argument("--out", required=True, help="定稿 mechanism.json")
    p2.add_argument("--log", required=True, help="curation_log.json")

    args = ap.parse_args(argv)
    mech = read_json(args.mechanism, {}) or {}
    if args.cmd == "make-sheet":
        sheet = make_sheet(mech)
        write_json(args.out, sheet)
        print("[review_curate] sheet: entities=%d relations=%d flagged=%d -> %s" %
              (sheet["summary"]["entities"], sheet["summary"]["relations"],
               sheet["summary"]["flagged"], args.out))
    else:
        sheet = read_json(args.sheet, {}) or {}
        res = apply_sheet(mech, sheet)
        write_json(args.out, res["mechanism"])
        write_json(args.log, res["log"])
        print("[review_curate] applied: changes=%d stats=%s -> %s" %
              (res["log"]["stats"] and len(res["log"]["changes"]), res["log"]["stats"], args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
