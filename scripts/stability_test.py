#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stability_test.py — 运行稳定性自测（对应"可靠体验/运行稳定性"得分点）。

覆盖四类通路拓扑 + 重复运行确定性：
  - linear    线性通路
  - branch    并行分支
  - feedback  反馈环
  - multi     多区室（胞外/膜/胞质/核）
每类用最小 mechanism 跑 build+render+validate（不依赖导出，纯结构），
检查：validation overall=pass、节点/边数守恒、图例与图面一致、SVG 可编辑。
重复运行 2 次比较 diagram_spec 的结构指纹（节点/边/泳道规范化哈希），验证确定性。

用法：
  python stability_test.py --out stability_report.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_json, write_json, utc_now  # noqa: E402
import build_diagram  # noqa: E402
import render_svg  # noqa: E402
import validate_diagram  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parent.parent


def E(id_: str, comp: str, kind: str = "protein", tm: bool = False) -> Dict[str, Any]:
    return {"id": id_, "label": id_, "kind": kind, "species": "hsa",
            "compartment": comp, "transmembrane": tm,
            "source_ref": "S: %s 见于材料" % id_}


def R(id_: str, s: str, t: str, rel: str, mk: str, ck: str,
      fwd: bool = True, fb: bool = False) -> Dict[str, Any]:
    return {"id": id_, "source": s, "target": t, "relation": rel, "marker": mk,
            "line_style": "solid", "color_key": ck,
            "direction": "forward" if fwd else "unknown",
            "confidence": "medium", "phrase": rel, "feedback": fb,
            "source_ref": "S: %s->%s" % (s, t), "evidence": "%s %s %s" % (s, rel, t)}


def cases() -> List[Dict[str, Any]]:
    linear = {
        "case_id": "stab-linear", "title": "线性通路",
        "entities": [E("A", "extracellular"), E("B", "membrane", tm=True),
                     E("C", "cytoplasm"), E("D", "nucleus", kind="gene")],
        "relations": [R("e1", "A", "B", "binding", "none", "binding"),
                      R("e2", "B", "C", "activation", "arrow", "activation"),
                      R("e3", "C", "D", "expression", "arrow", "expression")],
        "uncertainties": [],
    }
    branch = {
        "case_id": "stab-branch", "title": "并行分支",
        "entities": [E("R", "membrane", tm=True), E("X", "cytoplasm"),
                     E("Y", "cytoplasm"), E("Z", "nucleus", kind="gene")],
        "relations": [R("e1", "R", "X", "activation", "arrow", "activation"),
                      R("e2", "R", "Y", "activation", "arrow", "activation"),
                      R("e3", "X", "Z", "expression", "arrow", "expression"),
                      R("e4", "Y", "Z", "expression", "arrow", "expression")],
        "uncertainties": [],
    }
    feedback = {
        "case_id": "stab-feedback", "title": "反馈环",
        "entities": [E("A", "cytoplasm"), E("B", "cytoplasm"), E("C", "cytoplasm")],
        "relations": [R("e1", "A", "B", "activation", "arrow", "activation"),
                      R("e2", "B", "C", "activation", "arrow", "activation"),
                      R("e3", "C", "A", "inhibition", "tbar", "inhibition", fb=True)],
        "uncertainties": ["反馈环方向依据材料负反馈描述"],
    }
    multi = {
        "case_id": "stab-multi", "title": "多区室+未知方向",
        "entities": [E("L", "extracellular"), E("R", "membrane", tm=True),
                     E("M", "cytoplasm"), E("N", "nucleus", kind="gene")],
        "relations": [R("e1", "L", "R", "binding", "none", "binding"),
                      R("e2", "R", "M", "phosphorylation", "arrow", "modification"),
                      R("e3", "M", "N", "translocation", "arrow", "translocation"),
                      R("e4", "M", "N", "unknown", "none", "unknown", fwd=False)],
        "uncertainties": ["e4 关系方向材料未明确，标注待确认"],
    }
    # 通用示意图拓扑：材料自带泳道（上游/中游/下游）+ 5 类通用关系 + 菱形包含端点
    def GE(id_: str, label: str, kind: str, comp: str) -> Dict[str, Any]:
        return {"id": id_, "label": label, "kind": kind, "species": "",
                "compartment": comp, "transmembrane": False,
                "source_ref": "S: %s 见于材料" % label}
    general = {
        "case_id": "stab-general", "title": "通用流程+材料泳道",
        "entities": [
            GE("S", "样本制备", "material", "上游"),
            GE("C", "数据采集", "process", "上游"),
            GE("W", "数据清洗", "step", "中游"),
            GE("T", "模型训练", "task", "中游"),
            GE("V", "结果评估", "process", "下游"),
            GE("O", "结论生成", "output", "下游"),
            GE("Tr", "训练集", "material", "中游"),
        ],
        "relations": [
            R("g1", "样本制备", "数据采集", "temporal", "arrow", "temporal"),
            R("g2", "数据采集", "数据清洗", "upstream_downstream", "arrow", "upstream_downstream"),
            R("g3", "数据清洗", "模型训练", "causal", "arrow", "causal"),
            R("g4", "模型训练", "结果评估", "temporal", "arrow", "temporal"),
            R("g5", "结果评估", "结论生成", "causal", "arrow", "causal"),
            R("g6", "数据采集", "训练集", "containment", "diamond", "containment"),
        ],
        "uncertainties": [],
    }
    # 前向环拓扑：代际传递 A→B→C→A（无 feedback 标记），验证 build_diagram 防环不递归溢出
    cyclic = {
        "case_id": "stab-cyclic", "title": "前向环（循环传递）",
        "entities": [E("A", "cytoplasm"), E("B", "cytoplasm"), E("C", "cytoplasm")],
        "relations": [R("c1", "A", "B", "causal", "arrow", "causal"),
                      R("c2", "B", "C", "causal", "arrow", "causal"),
                      R("c3", "C", "A", "causal", "arrow", "causal")],
        "uncertainties": ["A→B→C→A 为前向循环，主链取最长无重复路径"],
    }
    # 层级/评分表拓扑：关系端点写短 id、实体用长中文 label（id≠label），
    # 验证 build_diagram/validate 按 id 或 label 都能解析（此前只按 label 会把边全丢）。
    hierarchy = {
        "case_id": "stab-hierarchy", "title": "层级结构（id≠label 端点解析）",
        "entities": [
            {"id": "root", "label": "总览", "kind": "component", "species": "", "compartment": "维度", "transmembrane": False, "source_ref": "S: 总览"},
            {"id": "d1", "label": "维度一", "kind": "component", "species": "", "compartment": "维度", "transmembrane": False, "source_ref": "S: 维度一"},
            {"id": "d2", "label": "维度二", "kind": "component", "species": "", "compartment": "维度", "transmembrane": False, "source_ref": "S: 维度二"},
            {"id": "i1", "label": "子项1", "kind": "step", "species": "", "compartment": "维度一", "transmembrane": False, "source_ref": "S: 子项1"},
            {"id": "i2", "label": "子项2", "kind": "step", "species": "", "compartment": "维度一", "transmembrane": False, "source_ref": "S: 子项2"},
            {"id": "i3", "label": "子项3", "kind": "step", "species": "", "compartment": "维度二", "transmembrane": False, "source_ref": "S: 子项3"},
        ],
        "relations": [
            R("h1", "root", "d1", "containment", "diamond", "containment"),
            R("h2", "root", "d2", "containment", "diamond", "containment"),
            R("h3", "d1", "i1", "containment", "diamond", "containment"),
            R("h4", "d1", "i2", "containment", "diamond", "containment"),
            R("h5", "d2", "i3", "containment", "diamond", "containment"),
            R("h6", "d1", "d2", "parallel", "none", "parallel"),
        ],
        "uncertainties": ["端点用 id 引用，label 用于显示"],
    }
    return [linear, branch, feedback, multi, general, cyclic, hierarchy]


def spec_fingerprint(spec: Dict[str, Any]) -> str:
    core = {
        "nodes": [[n["id"], n["label"], n["kind"], n["compartment"],
                   n["x"], n["y"], n["w"], n["h"]] for n in spec.get("nodes", [])],
        "edges": [[e["id"], e["source"], e["target"], e["relation"],
                   e["marker"], e["color_key"], e["direction"], e["feedback"],
                   e["path"], e.get("label_at")] for e in spec.get("edges", [])],
        "lanes": [[l["lane"], l["y0"], l["y1"]] for l in spec.get("lanes", [])],
        "legend": [[i["color_key"], i["color"]] for i in spec.get("legend", [])],
    }
    raw = json.dumps(core, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def run_case(mech: Dict[str, Any]) -> Dict[str, Any]:
    spec = build_diagram.build(mech)
    svg = render_svg.render(spec)
    val = validate_diagram.validate(spec, svg, {}, allow_missing_export=True)
    return {
        "case_id": mech["case_id"],
        "nodes": len(spec.get("nodes", [])),
        "edges": len(spec.get("edges", [])),
        "validation_overall": val["overall"],
        "failed_checks": [c["check"] for c in val["checks"] if c["status"] == "fail"],
        "fingerprint": spec_fingerprint(spec),
        "editable": "<text" in svg and "data-entity-id=" in svg and "<image" not in svg,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="运行稳定性自测（4 拓扑 + 重复确定性）")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    all_cases = cases()
    results = []
    for mech in all_cases:
        r1 = run_case(mech)
        r2 = run_case(mech)
        deterministic = r1["fingerprint"] == r2["fingerprint"]
        results.append({
            "case_id": mech["case_id"], "title": mech["title"],
            "first": r1, "second": r2,
            "deterministic": deterministic,
            "pass": r1["validation_overall"] == "pass" and deterministic and r1["editable"],
        })
    passed = sum(1 for r in results if r["pass"])
    report = {
        "schema_version": "science-diagram/stability-1.0",
        "generated_at": utc_now(),
        "cases": results,
        "summary": "%d 类拓扑 × 2 次运行：%d/%d 通过（校验pass + 可编辑 + 重复一致）" %
                   (len(results), passed, len(results)),
        "all_pass": passed == len(results),
    }
    write_json(args.out, report)
    print("[stability] %s -> %s" % (report["summary"], args.out))
    return 0 if report["all_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
