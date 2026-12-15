#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run_pipeline.py — 科研示意图 Skill 主编排。

流水线：
  mechanism.json（Agent 复核后的结构化机制）或 --material 原始材料
    -> build_diagram (布局+端点语义+图例)
    -> render_svg (可编辑矢量源，带 data-* 溯源)
    -> render_preview (PNG/PDF 导出件 + 检查)
    -> validate_diagram (真校验)
    -> edit_diagram (可选，按指令编辑 + 版本快照)
    -> evidence_map / version_log / verification

支持两种输入：
  1) --mechanism PATH：直接用审核后的 mechanism.json（推荐；平台案例标准路径）；
  2) --material PATH 或 --text：先跑 extract_mechanism 规则抽取（候选，需复核）。

用法示例见 examples/minimal_example/README.md。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    read_json, write_json, ensure_dir, sha256_file, RunLogger, utc_now,
)

SCRIPTS = Path(__file__).resolve().parent
PIPELINE_VERSION = "3.7.0"


def _py(script: str, args: List[str]) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(SCRIPTS / script)] + args
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def _check(proc: subprocess.CompletedProcess, name: str, log: RunLogger) -> None:
    if proc.returncode not in (0, 2):  # validate 脚本 2 表示校验未过，由后续读取结果处理
        log.error("%s failed: rc=%s stderr=%s" % (name, proc.returncode, (proc.stderr or "")[-600:]))
        raise RuntimeError("%s 执行失败：%s" % (name, (proc.stderr or "")[-400:]))
    log.info("%s ok: %s" % (name, (proc.stdout or "").strip()[-160:]))


def build_evidence(spec: Dict[str, Any], mech: Dict[str, Any], out_dir: Path) -> Dict[str, Any]:
    """逐元素证据映射：图元 -> 实体/关系 -> 材料原文 -> 来源哈希。"""
    sha = spec.get("source_sha256", "") or mech.get("source_sha256", "")
    entity_map = []
    for n in spec.get("nodes", []):
        entity_map.append({
            "entity_id": n["id"], "label": n["label"],
            "kind": n.get("kind"), "species": n.get("species"),
            "compartment": n.get("compartment"), "transmembrane": n.get("transmembrane"),
            "source_ref": n.get("source_ref", ""), "source_sha256": sha,
            # 数值数据编码溯源：每个被编码的数值对应材料原句
            "data": n.get("data", {}),
            "data_source": n.get("data_source", {}),
            "encoded_fields": n.get("encoded_fields", []),
        })
    edge_map = []
    for e in spec.get("edges", []):
        edge_map.append({
            "edge_id": e["id"], "source": e["source"], "target": e["target"],
            "relation": e.get("relation"), "marker": e.get("marker"),
            "direction": e.get("direction"), "confidence": e.get("confidence"),
            "phrase": e.get("phrase", ""), "evidence": e.get("evidence", "")[:200],
            "source_ref": e.get("source_ref", ""), "source_sha256": sha,
        })
    return {
        "schema_version": "science-diagram/evidence-1.0",
        "generated_at": utc_now(),
        "source": mech.get("source", ""),
        "source_sha256": sha,
        "entities": entity_map,
        "relations": edge_map,
        "uncertainties": spec.get("uncertainties", []),
        "note": "每条证据可回溯到材料句子；无证据处已列入 uncertainties，不以图示代替证据。",
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="科研示意图流水线")
    ap.add_argument("--mechanism", help="审核后的 mechanism.json")
    ap.add_argument("--material", help="机制材料文件（触发规则抽取）")
    ap.add_argument("--text", help="机制材料文本")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--case-id", default="")
    ap.add_argument("--title", help="覆盖图标题")
    ap.add_argument("--instructions", help="编辑指令 JSON（list）")
    ap.add_argument("--review-sheet", help="已填写 decision 的复核工作表；应用 LLM/Agent 科学判断定稿 mechanism")
    ap.add_argument("--skip-export", action="store_true")
    ap.add_argument("--skip-edit", action="store_true")
    ap.add_argument("--skip-compare", action="store_true", help="跳过使用增益客观对照（默认运行）")
    args = ap.parse_args(argv)

    out = ensure_dir(args.out_dir)
    log = RunLogger(out / "run.log")
    log.info("pipeline_version=%s" % PIPELINE_VERSION)
    t0 = time.time()

    mech_path = out / "mechanism.json"
    if args.mechanism:
        mech = read_json(args.mechanism, {}) or {}
        write_json(mech_path, mech)
        log.stage("load_mechanism")
    else:
        if not (args.material or args.text):
            ap.error("需要 --mechanism 或 --material/--text 之一")
            return 2
        ex_args = ["--out", str(mech_path)]
        if args.material:
            ex_args += ["--material", args.material]
        else:
            ex_args += ["--text", args.text]
        proc = _py("extract_mechanism.py", ex_args)
        _check(proc, "extract_mechanism", log)
        mech = read_json(mech_path, {}) or {}
        log.stage("extract_mechanism")

    # 复核定稿：把 LLM/Agent 的科学判断写回 mechanism（候选 -> 复核 -> 定稿通道）
    if args.review_sheet:
        cur = _py("review_curate.py", ["apply", "--mechanism", str(mech_path),
                                       "--sheet", args.review_sheet,
                                       "--out", str(mech_path),
                                       "--log", str(out / "curation_log.json")])
        _check(cur, "review_curate.apply", log)
        mech = read_json(mech_path, {}) or {}
        log.stage("review_curate_apply")

    if args.case_id:
        mech["case_id"] = args.case_id
    if args.title:
        mech["title"] = args.title
    write_json(mech_path, mech)

    # 布局
    spec_path = out / "diagram_spec.json"
    proc = _py("build_diagram.py", ["--mechanism", str(mech_path), "--out", str(spec_path)])
    _check(proc, "build_diagram", log)
    spec = read_json(spec_path, {}) or {}
    log.stage("build_diagram")

    # 可选编辑
    if args.instructions and not args.skip_edit:
        edit_spec = out / "diagram_spec_edited.json"
        rev_dir = out / "revisions"
        proc = _py("edit_diagram.py", [
            "--spec", str(spec_path), "--instructions", args.instructions,
            "--out", str(edit_spec), "--revisions", str(rev_dir),
            "--report", str(out / "edit_report.json"), "--diff", str(out / "revision_diff.json"),
        ])
        _check(proc, "edit_diagram", log)
        spec = read_json(edit_spec, {}) or {}
        write_json(spec_path, spec)  # 以编辑后为最终 spec
        log.stage("edit_diagram")

    # SVG
    svg_path = out / "figure.svg"
    proc = _py("render_svg.py", ["--spec", str(spec_path), "--out", str(svg_path)])
    _check(proc, "render_svg", log)
    log.stage("render_svg")

    # PNG/PDF
    exp_report = out / "export_report.json"
    if not args.skip_export:
        proc = _py("render_preview.py", [
            "--spec", str(spec_path),
            "--png", str(out / "render" / "figure.png"),
            "--pdf", str(out / "figure.pdf"),
            "--dpi", "300", "--report", str(exp_report),
        ])
        _check(proc, "render_preview", log)
        log.stage("render_preview")

    # C20 逐字原文锚定的源材料全文：优先 --material/--text，否则回退 mech.source 指向的文件
    source_text_arg = None
    if args.material:
        source_text_arg = args.material
    elif args.text:
        source_text_arg = args.text
    elif mech.get("source") and Path(str(mech["source"])).exists():
        source_text_arg = str(mech["source"])

    # 校验
    val_cmd = ["--spec", str(spec_path), "--svg", str(svg_path),
               "--out", str(out / "validation.json"), "--verification", str(out / "verification.json")]
    if exp_report.exists():
        val_cmd += ["--export-report", str(exp_report)]
    if source_text_arg:
        val_cmd += ["--source-text", str(source_text_arg)]
    proc = _py("validate_diagram.py", val_cmd)
    verification = read_json(out / "verification.json", {"overall": "unknown"})
    log.info("validation overall=%s" % verification.get("overall"))
    log.stage("validate_diagram")

    # 证据映射
    write_json(out / "evidence_map.json", build_evidence(spec, mech, out))
    log.stage("evidence_map")

    # 使用增益客观对照：naive 基线 vs Skill 产物（同一 mechanism）。
    # 失败不阻断主交付（增益证据为加分项，不可反向导致 partial）。
    if not args.skip_compare:
        cmp = _py("baseline_compare.py", ["--mechanism", str(mech_path),
                                          "--skill-out", str(out),
                                          "--out", str(out / "compare_report.json")])
        if cmp.returncode != 0:
            log.warn("baseline_compare 返回非零：%s" % (cmp.stderr or "")[-200:])
        log.stage("baseline_compare")

    # 版本记录
    log.finish()
    version_log = {
        "pipeline_version": PIPELINE_VERSION,
        "case_id": mech.get("case_id", ""),
        "source": mech.get("source", ""),
        "source_sha256": mech.get("source_sha256", ""),
        "spec_sha256": sha256_file(spec_path),
        "svg_sha256": sha256_file(svg_path),
        "script_sha256": {p.name: sha256_file(p) for p in SCRIPTS.glob("*.py")},
        "config_sha256": {p.name: sha256_file(p) for p in (SCRIPTS.parent / "config").glob("*.json")},
        "steps": ["extract/load", "build_diagram", "edit(optional)", "render_svg",
                  "render_preview", "validate", "evidence_map", "baseline_compare(optional)"],
        "elapsed_s": round(time.time() - t0, 2),
        "finished_at": utc_now(),
    }
    write_json(out / "version_log.json", version_log)

    overall = verification.get("overall")
    print("[run_pipeline] status=%s case=%s out=%s elapsed=%.1fs" %
          ("completed" if overall == "pass" else "partial", mech.get("case_id", ""), out, time.time() - t0))
    return 0 if overall == "pass" else 3


if __name__ == "__main__":
    raise SystemExit(main())
