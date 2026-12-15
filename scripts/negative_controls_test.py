#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""negative_controls_test.py — 证明每个校验项是"真校验"：故意造错的坏例必须被抓出 fail。

对应题面"先做真校验，再做美化"与"六类异常逐个人造触发"。每类异常各给一个
故意破坏的 mechanism，跑 build→render→validate，断言对应检查 FAIL；另附一个
正确样例断言全 pass。若某坏例没有 fail，说明该检查是"文件存在即 pass"的假检查。

用法：python negative_controls_test.py --out negative_controls_report.json
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any, Dict

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import write_json, utc_now  # noqa: E402
import build_diagram  # noqa: E402
import render_svg  # noqa: E402
import validate_diagram  # noqa: E402


def _base() -> Dict[str, Any]:
    return {
        "schema_version": "science-diagram/mechanism-1.0",
        "case_id": "neg-ctl", "title": "反例验证",
        "source": "synthetic negative-control fixture", "source_sha256": "",
        "entities": [
            {"id": "A", "label": "EGFR", "kind": "protein", "species": "hsa",
             "compartment": "膜", "source_ref": "S: EGFR 受体位于膜"},
            {"id": "B", "label": "RAS", "kind": "protein", "species": "hsa",
             "compartment": "胞质", "source_ref": "S: RAS 位于胞质"},
            {"id": "C", "label": "ERK", "kind": "protein", "species": "hsa",
             "compartment": "核", "source_ref": "S: ERK 入核"},
        ],
        "relations": [
            {"id": "e1", "source": "A", "target": "B", "relation": "activation",
             "marker": "arrow", "line_style": "solid", "color_key": "activation",
             "direction": "forward", "confidence": "medium",
             "source_ref": "S: EGFR 激活 RAS"},
            {"id": "e2", "source": "B", "target": "C", "relation": "phosphorylation",
             "marker": "arrow", "line_style": "solid", "color_key": "modification",
             "direction": "forward", "confidence": "medium",
             "source_ref": "S: RAS 磷酸化 ERK"},
        ],
        "uncertainties": [],
    }


def _validate(mech: Dict[str, Any]) -> Dict[str, Any]:
    spec = build_diagram.build(mech)
    svg = render_svg.render(spec)
    return validate_diagram.validate(spec, svg, {}, allow_missing_export=True)


def _check_status(v: Dict[str, Any], cid: str) -> str:
    for c in v.get("checks", []):
        if c.get("check") == cid:
            return c.get("status", "missing")
    return "missing"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="校验项反例验证（坏例必须 fail）")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    base = _base()
    pos = _validate(base)
    checks = [("正例 全 pass", pos["overall"] == "pass", pos["summary"])]

    # 1) 缺来源 → C5_nomenclature fail（实体无 source_ref）
    m = copy.deepcopy(base)
    m["entities"][0].pop("source_ref", None)
    m["entities"][0]["label"] = "EGFR"
    checks.append(("缺来源→C5 fail", _check_status(_validate(m), "C5_nomenclature") == "fail", ""))

    # 2) 端点语义错（activation 画成 tbar）→ C3_edge_semantics fail
    m = copy.deepcopy(base)
    m["relations"][0]["marker"] = "tbar"
    checks.append(("端点语义错→C3 fail", _check_status(_validate(m), "C3_edge_semantics") == "fail", ""))

    # 3) 跨膜实体画进胞质 → C6_compartment fail
    m = copy.deepcopy(base)
    m["entities"][0]["kind"] = "receptor"
    m["entities"][0]["transmembrane"] = True
    m["entities"][0]["compartment"] = "胞质"
    checks.append(("跨膜区室错位→C6 fail", _check_status(_validate(m), "C6_compartment") == "fail", ""))

    # 4) 同名基因/蛋白歧义 → C11 fail
    m = copy.deepcopy(base)
    m["entities"].append({"id": "D", "label": "EGFR", "kind": "gene", "species": "hsa",
                          "compartment": "核", "source_ref": "S: EGFR 基因"})
    m["entities"][0]["kind"] = "protein"
    checks.append(("同名基因/蛋白→C11 fail", _check_status(_validate(m), "C11_name_ambiguity") == "fail", ""))

    # 5) 数值与来源矛盾（data 值与 source 原句数字不一致）→ C12 fail
    m = copy.deepcopy(base)
    m["entities"][0]["data"] = {"expression": 99.0}
    m["entities"][0]["data_source"] = {"expression": "S: EGFR 表达量为 2.0 倍"}
    m["entities"][0]["source_ref"] = "S: EGFR 表达量为 2.0 倍"
    checks.append(("数值与来源矛盾→C12 fail", _check_status(_validate(m), "C12_data_consistency") == "fail", ""))

    # 6) 元素过多/重叠 → C13_readability fail
    m = copy.deepcopy(base)
    for i in range(30):
        m["entities"].append({"id": "N%d" % i, "label": "节点%d" % i, "kind": "protein",
                              "compartment": "胞质", "source_ref": "S: 节点%d" % i})
    checks.append(("元素过多→C13 fail", _check_status(_validate(m), "C13_readability") == "fail", ""))

    # 7) 关系端点指向不存在实体（悬空边）→ C18 fail
    m = copy.deepcopy(base)
    m["relations"].append({"id": "e9", "source": "A", "target": "NOT_EXIST", "relation": "activation",
                           "marker": "arrow", "line_style": "solid", "color_key": "activation",
                           "direction": "forward", "source_ref": "S: 悬空边"})
    checks.append(("悬空边→C18 fail", _check_status(_validate(m), "C18_graph_integrity") == "fail", ""))

    # 8) 规则抽取候选正确性（v3.4.0）：六类易错句式必须抽对，证明抽取层也是"真校验"
    import extract_mechanism as ex
    m = ex.extract("PTEN 通过去磷酸化 PIP3 抑制 AKT 的活化。")
    rels = m.get("relations", [])
    checks.append(("手段状语取主干 PTEN→AKT", any(
        r.get("source") == "PTEN" and r.get("target") == "AKT" and r.get("relation") == "inhibition"
        for r in rels), ""))
    m = ex.extract("SOS 促进 RAS 由 GDP 结合状态转换为 GTP 结合状态。")
    rels = m.get("relations", [])
    checks.append(("GDP→GTP 状态转换判 activation 非 binding", any(
        r.get("source") == "SOS" and r.get("target") == "RAS" and r.get("relation") == "activation"
        for r in rels), ""))
    m = ex.extract("MEK 抑制剂可阻断 MEK 对 ERK 的磷酸化。")
    rels = m.get("relations", [])
    checks.append(("药物干预判 药物→MEK 非 MEK→ERK", any(
        "抑制剂" in str(r.get("source", "")) and r.get("target") == "MEK"
        and r.get("relation") == "inhibition" for r in rels), ""))
    m = ex.extract("EGF 结合跨膜受体 EGFR。ELK1 促进 FOS 基因的表达。")
    emap = {e["label"]: e.get("kind") for e in m.get("entities", [])}
    checks.append(("机制语境 EGFR 判 protein", emap.get("EGFR") == "protein", ""))
    checks.append(("基因语境 FOS 判 gene", emap.get("FOS") == "gene", ""))
    m = ex.extract("GTP-RAS 激活 RAF。PTEN 抑制 AKT。")
    labels = {e["label"] for e in m.get("entities", [])}
    checks.append(("GTP-RAS 剥离为 RAS 非假实体",
                   "RAS" in labels and not any("GTP-RAS" in l for l in labels), ""))
    checks.append(("PTEN 不被状态前缀误拆", "PTEN" in labels, ""))
    m = ex.extract("PTEN 不激活 AKT。")
    rels = m.get("relations", [])
    checks.append(("否定句不判 activation", not any(
        r.get("source") == "PTEN" and r.get("target") == "AKT" and r.get("relation") == "activation"
        for r in rels), ""))
    m = ex.extract("RAS 并不抑制 RAF。")
    rels = m.get("relations", [])
    checks.append(("双重否定不判 inhibition", not any(
        r.get("source") == "RAS" and r.get("target") == "RAF" and r.get("relation") == "inhibition"
        for r in rels), ""))
    m = ex.extract("ERK 被 MEK 磷酸化。")
    rels = m.get("relations", [])
    checks.append(("被字句方向 MEK→ERK", any(
        r.get("source") == "MEK" and r.get("target") == "ERK" and r.get("relation") == "phosphorylation"
        for r in rels), ""))
    m = ex.extract("ERK is phosphorylated by MEK.")
    rels = m.get("relations", [])
    checks.append(("英文被动方向 MEK→ERK", any(
        r.get("source") == "MEK" and r.get("target") == "ERK" and r.get("relation") == "phosphorylation"
        for r in rels), ""))
    m = ex.extract("EGFR 诱导 ERK 的磷酸化。")
    rels = m.get("relations", [])
    checks.append(("名词化 诱导...磷酸化→phosphorylation", any(
        r.get("source") == "EGFR" and r.get("target") == "ERK" and r.get("relation") == "phosphorylation"
        for r in rels), ""))
    m = ex.extract("ELK1 促进 FOS 基因的表达。")
    rels = m.get("relations", [])
    checks.append(("名词化 促进...表达→expression", any(
        r.get("source") == "ELK1" and r.get("target") == "FOS" and r.get("relation") == "expression"
        for r in rels), ""))

    # 9) 英文机制抽取（v3.6.0）：描述词不入图、词边界不误配、by/via 主干、药物识别
    m = ex.extract("EGF ligand binds to the transmembrane receptor EGFR.")
    rels = m.get("relations", [])
    checks.append(("英文 EGF→EGFR binding 且描述词不入图", any(
        r.get("source") == "EGF" and r.get("target") == "EGFR" and r.get("relation") == "binding"
        for r in rels), ""))
    m = ex.extract("PTEN inhibits AKT by dephosphorylating PIP3.")
    rels = m.get("relations", [])
    checks.append(("英文 by 状语取主干 PTEN→AKT", any(
        r.get("source") == "PTEN" and r.get("target") == "AKT" and r.get("relation") == "inhibition"
        for r in rels), ""))
    m = ex.extract("The MEK inhibitor blocks MEK phosphorylation of ERK.")
    rels = m.get("relations", [])
    checks.append(("英文药物干预判 药物→MEK 非 MEK→ERK", any(
        "inhibitor" in str(r.get("source", "")).lower() and r.get("target") == "MEK"
        and r.get("relation") == "inhibition" for r in rels), ""))
    m = ex.extract("EGF binds EGFR and EGFR recruits SOS.")
    labels = {e["label"] for e in m.get("entities", [])}
    checks.append(("英文词边界：EGF 与 EGFR 并存不互吞",
                   "EGF" in labels and "EGFR" in labels, ""))

    # 10) 逐字原文锚定（C20）：quote 逐字命中原文则 pass；写成原文没有的句子（捏造）则 fail
    src_text = "EGFR 受体位于膜。RAS 位于胞质。ERK 入核。EGFR 激活 RAS。RAS 磷酸化 ERK。"
    m = copy.deepcopy(base)
    for e, q in zip(m["entities"], ("EGFR 受体位于膜", "RAS 位于胞质", "ERK 入核")):
        e["quote"] = q
    for r, q in zip(m["relations"], ("EGFR 激活 RAS", "RAS 磷酸化 ERK")):
        r["quote"] = q
    spec = build_diagram.build(m)
    svg = render_svg.render(spec)
    v_ok = validate_diagram.validate(spec, svg, {}, allow_missing_export=True, source_text=src_text)
    checks.append(("C20 逐字命中原文→pass",
                   _check_status(v_ok, "C20_source_verbatim") == "pass", ""))
    m2 = copy.deepcopy(m)
    m2["relations"][1]["quote"] = "RAS 磷酸化 JNK"  # 原文没有 JNK，属捏造
    spec2 = build_diagram.build(m2)
    svg2 = render_svg.render(spec2)
    v_bad = validate_diagram.validate(spec2, svg2, {}, allow_missing_export=True, source_text=src_text)
    checks.append(("C20 捏造引用→fail",
                   _check_status(v_bad, "C20_source_verbatim") == "fail", ""))

    # 11) 复核协议 quote 同步：改 relation 未同步 quote → 应 flag 锚点失配
    import review_curate as rc
    mech_r = {"entities": [{"id": "A", "label": "EGFR", "kind": "protein", "species": "hsa",
                            "compartment": "membrane", "source_ref": "S01: EGFR 位于膜",
                            "quote": "EGFR 位于膜"}],
              "relations": [{"id": "e1", "source": "A", "target": "B", "relation": "binding",
                             "marker": "none", "line_style": "solid", "color_key": "binding",
                             "direction": "forward", "confidence": "medium", "phrase": "结合",
                             "feedback": False, "source_ref": "S01", "evidence": "EGF 结合 EGFR",
                             "quote": "EGF 结合 EGFR"}],
              "uncertainties": []}
    sheet_r = rc.make_sheet(mech_r)
    sheet_r["relations"][0]["decision"] = "correct"
    sheet_r["relations"][0]["overrides"] = {"relation": "activation"}
    sheet_r["relations"][0]["reason"] = "应为激活"
    res_r = rc.apply_sheet(mech_r, sheet_r)
    checks.append(("复核改relation未同步quote→flag失配", any(
        "未同步 quote" in u for u in res_r["mechanism"]["uncertainties"]), ""))

    all_pass = all(c[1] for c in checks)
    report = {
        "schema_version": "science-diagram/negative-controls-1.0",
        "generated_at": utc_now(),
        "checks": [{"check": c[0], "status": "pass" if c[1] else "fail", "detail": str(c[2])} for c in checks],
        "all_pass": all_pass,
        "note": "每个校验项都有一个人造反例：坏例必须让对应检查 fail，正例必须 overall=pass。若坏例没被抓出，说明该检查是假检查。",
    }
    write_json(args.out, report)
    print("[negative_controls] %s -> %s" % ("all pass" if all_pass else "FAIL", args.out))
    for c in checks:
        print("  %-6s %s %s" % ("PASS" if c[1] else "FAIL", c[0], c[2]))
    return 0 if all_pass else 2


if __name__ == "__main__":
    raise SystemExit(main())
