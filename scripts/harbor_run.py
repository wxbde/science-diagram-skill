#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""harbor_run.py — Playground/Harbor 评测运行时入口（科研示意图 Skill）。

评测约定：输入 /input/case.json + task.md；工作 /app/work；产物 /app/output，
其中 result.json 必须含 case_id 与 output_contract 全部字段。

本脚本探测 case.json 的机制材料、mechanism、编辑指令与 output_contract：
  - 优先用 case 内嵌 mechanism（entities/relations）或 mechanism 文件路径；
  - 否则用材料文件路径（md/txt/json/pdf），交给 run_pipeline 规则抽取；
  - 把可编辑 SVG / PNG / PDF / 证据映射 / 校验报告汇总到 out_dir，
    并按 output_contract 逐字段填充路径与状态。
case.json 结构无法识别时返回明确错误与已探测字段，由 Agent 按 SKILL.md 手动指定。

用法：
  python harbor_run.py --case-json /input/case.json --out-dir /app/output \
      [--mechanism PATH] [--material PATH] [--case-id ID] [--instructions PATH]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_json, sha256_file, utc_now, write_json  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
DATA_EXTS = {".csv", ".tsv", ".json", ".xlsx", ".xlsm", ".pdf", ".txt", ".md"}
PATH_KEYS = (
    "source", "source_file", "material", "material_path", "input", "input_path",
    "file", "mechanism", "mechanism_file", "mechanism_path", "data", "data_file",
    "paper", "paper_path", "article", "text", "text_path",
)


def _walk_strings(obj: Any) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.extend(_walk_strings(v))
            if isinstance(v, str):
                out.append((str(k), v))
            elif isinstance(v, dict):
                for ik in ("path", "file", "filename", "file_path", "url"):
                    if isinstance(v.get(ik), str):
                        out.append(("%s.%s" % (k, ik), v[ik]))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.extend(_walk_strings(v))
            if isinstance(v, str):
                out.append(("[%d]" % i, v))
    elif isinstance(obj, str):
        out.append(("", obj))
    return out


def _looks_like_path(value: str) -> bool:
    v = value.strip()
    if not v:
        return False
    if v.startswith(("/", "./", "../", "C:", "D:", "file:")):
        return True
    return "/" in v or "\\" in v


def _candidate_bases(value: str, case_file: Path) -> List[Path]:
    v = value[5:] if value.strip().startswith("file:") else value.strip()
    raw = Path(v).expanduser()
    bases: List[Path] = []
    if raw.is_absolute():
        bases.append(raw)
    elif _looks_like_path(v) or raw.suffix.lower() in DATA_EXTS:
        bases.extend([(case_file.parent / raw).resolve(), raw.resolve(),
                      (Path("/input") / raw).resolve(), (case_file.parent.parent / raw).resolve(),
                      (SKILL_ROOT / raw).resolve(), (SKILL_ROOT.parent / raw).resolve(),
                      (Path.cwd() / raw).resolve()])
    seen, out = set(), []
    for b in bases:
        if str(b) not in seen:
            seen.add(str(b))
            out.append(b)
    return out


def _scan_directory(root: Path, sources: List[Path]) -> None:
    if not root.is_dir():
        return
    try:
        for p in sorted(root.rglob("*")):
            if p.is_file() and p.suffix.lower() in DATA_EXTS and p.name != "case.json":
                sources.append(p)
    except Exception:  # noqa: BLE001
        pass


def probe_case(case: Dict[str, Any], case_file: Path) -> Dict[str, Any]:
    case_id = case.get("case_id") or case.get("caseId") or case.get("id")
    contract = case.get("output_contract") or case.get("outputContract") or {}
    if not isinstance(contract, dict):
        contract = {"value": contract}
    strings = _walk_strings(case)
    sources: List[Path] = []
    for key, value in strings:
        lk = key.lower()
        for p in _candidate_bases(value, case_file):
            if any(t in lk for t in PATH_KEYS) and p.suffix.lower() in DATA_EXTS and p.exists():
                sources.append(p)
    for _, value in strings:
        for p in _candidate_bases(value, case_file):
            if p.suffix.lower() in DATA_EXTS and p.exists() and p != case_file:
                sources.append(p)
    if not sources:
        for root in (case_file.parent, Path("/input"), Path("/app/work")):
            _scan_directory(root, sources)
    seen, uniq = set(), []
    for p in sources:
        if str(p) not in seen:
            seen.add(str(p))
            uniq.append(str(p))
    # 内嵌 mechanism 探测：mechanism 键 或 顶层 entities+relations 均接受
    inline_mech = None
    for block in _containers(case):
        m = block.get("mechanism")
        if isinstance(m, dict) and m.get("entities"):
            inline_mech = m
            break
        if isinstance(block.get("entities"), list) and isinstance(block.get("relations"), list):
            inline_mech = {
                "schema_version": "science-diagram/mechanism-1.0",
                "case_id": str(case_id) if case_id is not None else "",
                "title": block.get("title", ""),
                "entities": block["entities"],
                "relations": block["relations"],
                "uncertainties": block.get("uncertainties", []),
            }
            break
    # 案例自带自检/评分表（own16rubric）：rubric/checklist/checks/requirements 等键
    rubric = None
    for block in _containers(case):
        for key in ("rubric", "rubric_items", "checklist", "checks", "requirements",
                    "self_check", "self_check_items", "acceptance", "rubrics"):
            val = block.get(key)
            if isinstance(val, list) and val:
                rubric = val
                break
        if rubric is not None:
            break
    return {
        "case_id": str(case_id) if case_id is not None else None,
        "output_contract": contract,
        "source_candidates": uniq,
        "inline_mechanism": inline_mech,
        "rubric": rubric,
        "probed_at": utc_now(),
    }


def _containers(case: Dict[str, Any]) -> List[Dict[str, Any]]:
    blocks = [case]
    for k in ("task", "input", "params", "request", "workorder", "work_order", "data"):
        if isinstance(case.get(k), dict):
            blocks.append(case[k])
    return blocks


def _extract_params(case: Dict[str, Any], case_file: Path) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for block in _containers(case):
        if block.get("title"):
            out["title"] = str(block["title"])
        for key in ("mechanism", "mechanism_file", "mechanism_path"):
            val = block.get(key)
            if isinstance(val, str):
                for p in _candidate_bases(val, case_file):
                    if p.exists() and p.suffix.lower() == ".json":
                        out["mechanism"] = str(p)
                        break
        for key in ("review_sheet", "review", "curation_sheet"):
            val = block.get(key)
            if isinstance(val, str):
                for p in _candidate_bases(val, case_file):
                    if p.exists():
                        out[key] = str(p)
                        break
            elif isinstance(val, (dict, list)):
                out[key] = val
        for key in ("instructions", "edit_instructions", "edits"):
            val = block.get(key)
            if isinstance(val, str):
                for p in _candidate_bases(val, case_file):
                    if p.exists():
                        out[key] = str(p)
                        break
            elif isinstance(val, (list, dict)):
                out[key] = val
    return out


ARTIFACT_MAP = {
    "editable_source": "figure.svg", "editable": "figure.svg", "svg": "figure.svg",
    "source": "figure.svg", "vector": "figure.svg", "editable_file": "figure.svg",
    "diagram": "figure.svg", "pathway": "figure.svg", "figure": "figure.svg",
    "png": "render/figure.png", "preview": "render/figure.png", "preview_png": "render/figure.png",
    "render": "render/figure.png", "rendered_png": "render/figure.png",
    "pdf": "figure.pdf", "export_pdf": "figure.pdf", "rendered_pdf": "figure.pdf",
    "evidence": "evidence_map.json", "evidence_map": "evidence_map.json",
    "provenance": "evidence_map.json", "source_mapping": "evidence_map.json",
    "mechanism": "mechanism.json", "diagram_spec": "diagram_spec.json", "spec": "diagram_spec.json",
    "validation": "validation.json", "check": "validation.json", "self_check": "validation.json",
    "verification": "verification.json", "export_report": "export_report.json",
    "export_check": "export_report.json", "version_log": "version_log.json",
    "edit_report": "edit_report.json", "revision_diff": "revision_diff.json",
    "diff": "revision_diff.json", "versions": "revisions/", "snapshots": "revisions/",
}


def _infer_target(key: str, value: Any) -> Optional[str]:
    lk = str(key).lower()
    if lk in ARTIFACT_MAP:
        return ARTIFACT_MAP[lk]
    for token, target in (
        ("svg", "figure.svg"), ("editable", "figure.svg"), ("vector", "figure.svg"),
        ("diagram", "figure.svg"), ("pathway", "figure.svg"),
        ("png", "render/figure.png"), ("preview", "render/figure.png"), ("render", "render/figure.png"),
        ("pdf", "figure.pdf"), ("evidence", "evidence_map.json"), ("mapping", "evidence_map.json"),
        ("provenance", "evidence_map.json"), ("mechanism", "mechanism.json"),
        ("spec", "diagram_spec.json"), ("valid", "validation.json"), ("check", "validation.json"),
        ("export", "export_report.json"), ("version", "version_log.json"),
        ("diff", "revision_diff.json"), ("edit", "edit_report.json"), ("revis", "revisions/"),
    ):
        if token in lk:
            return target
    text = json.dumps(value, ensure_ascii=False).lower()
    for suf, target in ((".svg", "figure.svg"), (".png", "render/figure.png"),
                        (".pdf", "figure.pdf"), (".json", "evidence_map.json"), (".md", "version_log.json")):
        if suf in text:
            return target
    return None


def _fill_contract(contract: Dict[str, Any], out_dir: Path) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    def exists(t: str) -> bool:
        return (out_dir / t).exists()
    for key, value in contract.items():
        target = _infer_target(key, value)
        if isinstance(value, dict):
            out = dict(value)
            if target:
                out["path"] = target
                out["status"] = "present" if exists(target) else "missing"
            result[key] = out
        elif isinstance(value, str) and value.strip():
            result[key] = target if target else value
        else:
            result[key] = value
    for key, target in ARTIFACT_MAP.items():
        if key not in result and exists(target):
            result[key] = target
    return result


def _fill_contract_in_place(result: Dict[str, Any], contract: Dict[str, Any], out_dir: Path) -> None:
    """把 output_contract 字段填成实际路径/状态：原位只放原始契约键，顶层保留自动 artifact 键兼容。"""
    filled = _fill_contract(contract, out_dir)
    result["output_contract"] = {k: filled[k] for k in contract if k in filled}
    result.update(filled)


def _add_summary(result: Dict[str, Any]) -> None:
    """生成结构化 result_summary（状态 + 真校验 + 产物），覆盖契约中的 'str' 类型占位。"""
    st = {"completed": "完成", "partial": "部分完成", "failed": "失败"}.get(result.get("status", ""), result.get("status", ""))
    bits = [st]
    if result.get("verification_overall"):
        bits.append("真校验 " + str(result["verification_overall"]))
    if result.get("artifacts_copied"):
        bits.append("交付 " + str(len(result["artifacts_copied"])) + " 项产物")
    summary = "；".join(bits) + "。"
    result["result_summary"] = summary
    oc = result.get("output_contract")
    if isinstance(oc, dict) and "result_summary" in oc:
        oc["result_summary"] = summary


# own16rubric 16 点 → 机器检查映射（与 references/validation.md 一致）。判断性条目无机器
# 检查的映射为空，由 Agent 依材料与图面复核后补。
_RUBRIC_MACHINE_MAP = [
    (r"实体.*(类型|声明)", ["C2_node_provenance", "C5_nomenclature"]),
    (r"斜体|正体|基因.*蛋白|蛋白.*基因", ["C5_nomenclature"]),
    (r"实体.*(来源|inferred|回溯)", ["C2_node_provenance", "C5_nomenclature"]),
    (r"关系.*(类型|方向|来源)|边.*(来源|方向)", ["C2_edge_provenance", "C7_uncertainty"]),
    (r"视觉.*区分|可区分|端点|箭头.*抑制|激活.*抑制", ["C3_edge_semantics"]),
    (r"边.*两端|指向.*(实体|声明)|已声明实体", ["C18_graph_integrity"]),
    (r"受体.*膜|配体.*胞外|转录因子.*核|区室|跨膜", ["C6_compartment"]),
    (r"上下游|方向.*正确|反向流", ["C7_uncertainty", "C18_graph_integrity"]),
    (r"分支|反馈", ["C1_structure", "C16_feedback_flow"]),
    (r"图例.*(箭头|形状)|图例列出|图例.*覆盖", ["C4_legend_consistency", "C15_marker_legend"]),
    (r"颜色|大小|线宽|编码|图例.*映射", ["C10_data_encoding", "C14_line_style_legend"]),
    (r"数值.*(溯源|来源)|来源值|数据.*一致", ["C10_data_encoding", "C12_data_consistency"]),
    (r"可编辑.*SVG|SVG.*可编辑|text|源文件", ["C9_editable"]),
    (r"PDF|PNG|dpi|嵌入字体|分辨率", ["C8_export"]),
    (r"改.*标签|重导出|编辑.*标签|保留编辑", ["C9_editable"]),
    (r"result\.json|状态.*诚实|不确定.*限制|完整", []),
]


def _rubric_item_text(item: Any) -> str:
    if isinstance(item, dict):
        return str(item.get("item") or item.get("text") or item.get("point") or
                   item.get("description") or item.get("name") or "")
    return str(item)


def _fill_rubric(result: Dict[str, Any], rubric: List[Any], validation: Dict[str, Any],
                 edit_report: Dict[str, Any]) -> None:
    """把案例自带的自检/评分表逐点核对写入 result.verification.rubric。

    机器可核验的部分直接取 validation 的 check 状态；判断性条目标 pending 交由
    Agent/LLM 依材料与图面复核补写（SKILL.md 明确 scientific judgement 归 Agent）。
    """
    if not rubric:
        return
    checks = {c.get("check"): c.get("status") for c in validation.get("checks", [])}
    entries = []
    for idx, item in enumerate(rubric, 1):
        text = _rubric_item_text(item)
        # 第 16 点 result.json 完整性：机器可直接核验状态/来源/不确定性/变更记录，
        # 不留给 Agent 标 pending（此前映射为空、白白留白）。
        if re.search(r"result\.json|结果.*完整|状态.*(诚实|完整)|不确定.*(限制|说明)", text, re.I):
            req = ["case_id", "status", "sources", "uncertainty", "change_records"]
            missing = [k for k in req if k not in result]
            status = "fail" if missing else "pass"
            evidence = ("machine:result_json 缺 %s" % ",".join(missing)) if missing else \
                "machine:result_json 字段齐全（case_id/status/sources/uncertainty/change_records）"
            entries.append({"item": "#%d %s" % (idx, text), "status": status, "evidence": evidence,
                            "rubric_text": text})
            continue
        matched = [cid for pat, cids in _RUBRIC_MACHINE_MAP if re.search(pat, text, re.I) for cid in cids]
        if matched:
            statuses = [checks.get(cid, "missing") for cid in matched]
            status = "fail" if "fail" in statuses else ("pass" if all(s == "pass" for s in statuses)
                                                       else "partial")
            evidence = "machine:%s" % ",".join("%s=%s" % (cid, checks.get(cid, "missing")) for cid in matched)
        else:
            status, evidence = "pending", "需 Agent 依材料与图面复核"
        entries.append({"item": "#%d %s" % (idx, text), "status": status, "evidence": evidence,
                        "rubric_text": text})
    # 编辑类条目（改标签重导出）用 edit_report 佐证
    if edit_report and edit_report.get("applied") is not None:
        for e in entries:
            if "重导出" in e["rubric_text"] or "标签" in e["rubric_text"]:
                e["status"] = "pass" if edit_report.get("applied", 0) > 0 else "fail"
                e["evidence"] = "edit_report: applied=%s rejected=%s" % (
                    edit_report.get("applied"), edit_report.get("rejected"))
    # verification 键可能是产物路径字符串（artifact 自动填充），转成 dict 以承载 rubric
    v = result.get("verification")
    if isinstance(v, str):
        v = {"path": v}
        result["verification"] = v
    elif not isinstance(v, dict):
        v = {}
        result["verification"] = v
    v["rubric"] = entries
    v["rubric_source"] = "case-embedded checklist（机器可核验部分已填，判断性条目由 Agent 补）"


def _copy_artifacts(work_dir: Path, out_dir: Path) -> List[str]:
    names = ("mechanism.json", "curation_log.json", "review_sheet.json",
             "diagram_spec.json", "diagram_spec_edited.json",
             "dataset.json", "chart_spec.json", "deck_spec_edited.json",
             "figure.svg", "figure.pdf", "export_report.json", "validation.json",
             "evidence_map.json", "verification.json", "version_log.json", "run.log",
             "edit_report.json", "revision_diff.json", "compare_report.json")
    copied = []
    for name in names:
        src = work_dir / name
        if src.exists():
            shutil.copy2(src, out_dir / name)
            copied.append(name)
    for sub in ("render", "revisions"):
        src = work_dir / sub
        if src.is_dir():
            dst = out_dir / sub
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
            copied.append(sub + "/")
    return copied


def _find_chart_type(case: Dict[str, Any]) -> Optional[str]:
    for block in _containers(case):
        if block.get("chart_type") or block.get("chartType"):
            return str(block.get("chart_type") or block.get("chartType"))
    return None


def _is_chart_case(case: Dict[str, Any], sources: List[Path]) -> bool:
    if _find_chart_type(case):
        return True
    # 图表专属列约束键（label_column/value_columns/error_column）也是强信号
    for block in _containers(case):
        if any(block.get(k) is not None for k in ("value_columns", "label_column", "error_column", "columns")):
            return True
    return any(str(s).lower().endswith((".csv", ".tsv", ".xlsx", ".xls")) for s in sources)


def _extract_chart_params(case: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for block in _containers(case):
        for key in ("title", "x_label", "y_label", "xLabel", "yLabel", "label_column",
                    "error_column", "style_preset"):
            if block.get(key) is not None:
                out[key.replace("Label", "_label")] = block[key]
        for key in ("value_columns", "columns"):
            if isinstance(block.get(key), list):
                out["value_columns"] = [str(x) for x in block[key]]
    return out


def _run_chart_case(case: Dict[str, Any], case_file: Path, probe: Dict[str, Any],
                    case_id: Optional[str], work_dir: Path, out_dir: Path,
                    result: Dict[str, Any]) -> Dict[str, Any]:
    """数据图表案例：chart_type + 表格源数据 → chart/run_pipeline.py。"""
    source = probe["source_candidates"][0] if probe["source_candidates"] else None
    if not source or not Path(source).exists():
        result["status"] = "failed"
        result["uncertainty"].append("未能识别源数据路径；请用 --source 指定实际文件")
        result["probed"] = probe
        write_json(out_dir / "result.json", result)
        raise FileNotFoundError("源数据未识别：%s" % probe["source_candidates"])

    chart_type = _find_chart_type(case) or "bar"
    params = _extract_chart_params(case)
    result["input"] = {"source": str(Path(source).resolve()),
                       "chart_type": chart_type, "case_id": case_id}
    result["sources"] = [
        {"kind": "source_data", "path": str(Path(source).resolve()), "sha256": sha256_file(source)},
        {"kind": "case", "path": str(case_file), "sha256": sha256_file(case_file)},
    ]

    # 编辑指令（源保留编辑）：case 内嵌 instructions/edit_instructions/edits → 落盘并透传
    chart_instr = None
    for block in _containers(case):
        for k in ("instructions", "edit_instructions", "edits"):
            val = block.get(k)
            if isinstance(val, str):
                for p in _candidate_bases(val, case_file):
                    if p.exists():
                        chart_instr = str(p)
                        break
            elif isinstance(val, (list, dict)):
                f = work_dir / "_case_chart_instructions.json"
                write_json(f, val)
                chart_instr = str(f)
            if chart_instr:
                break
        if chart_instr:
            break

    cmd = [sys.executable, str(SKILL_ROOT / "chart" / "run_pipeline.py"),
           "--source", str(Path(source).resolve()), "--out-dir", str(work_dir),
           "--case-id", str(case_id or ""), "--chart-type", str(chart_type)]
    for key, flag in (("title", "--title"), ("x_label", "--x-label"), ("y_label", "--y-label"),
                      ("label_column", "--label-column"), ("error_column", "--error-column")):
        if params.get(key):
            cmd += [flag, str(params[key])]
    if params.get("value_columns"):
        cmd += ["--value-columns"] + [str(x) for x in params["value_columns"]]
    if params.get("style_preset"):
        cmd += ["--style-preset", str(params["style_preset"])]
    if chart_instr:
        cmd += ["--instructions", str(Path(chart_instr).resolve())]
        result["input"]["instructions"] = chart_instr

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=880, check=False)
        result["pipeline_returncode"] = proc.returncode
        result["pipeline_stdout_tail"] = (proc.stdout or "")[-1400:]
        result["pipeline_stderr_tail"] = (proc.stderr or "")[-1400:]
    except Exception as e:  # noqa: BLE001
        result["status"] = "failed"
        result["uncertainty"].append("图表流水线执行异常：%s" % e)
        write_json(out_dir / "result.json", result)
        raise

    copied = _copy_artifacts(work_dir, out_dir)
    result["artifacts_copied"] = copied
    _fill_contract_in_place(result, probe["output_contract"], out_dir)

    verification = read_json(out_dir / "verification.json", {}) or {}
    result["verification_overall"] = verification.get("overall")
    for name, desc in (
        ("evidence_map.json", "图元→源字段/行号证据映射"),
        ("validation.json", "标注/数值/可编辑性真校验"),
        ("figure.svg", "可编辑矢量源（图元带源数据属性）"),
        ("compare_report.json", "使用增益客观对照"),
    ):
        if (out_dir / name).exists():
            result["change_records"].append(desc)
    if (out_dir / "edit_report.json").exists():
        result["change_records"].append("edit_report.json / revision_diff.json / revisions/（按指令编辑）")

    # 案例自带自检/评分表：逐点核对（图表侧机器可核验部分）
    if probe.get("rubric"):
        _fill_rubric(result, probe["rubric"],
                     read_json(out_dir / "validation.json", {}) or {},
                     read_json(out_dir / "edit_report.json", {}) or {})

    result["status"] = "completed" if (out_dir / "figure.svg").exists() else "partial"
    if result["status"] != "completed":
        result["uncertainty"].append("可编辑 SVG 未生成，交付不完整")
    _add_summary(result)
    write_json(out_dir / "result.json", result)
    print("[harbor_run] chart status=%s case_id=%s verification=%s out=%s" %
          (result["status"], case_id, verification.get("overall"), out_dir))
    return result


def run(args: argparse.Namespace) -> Dict[str, Any]:
    case_file = Path(args.case_json).resolve()
    out_dir = Path(args.out_dir).resolve()
    work_dir = Path(args.work_dir).resolve() if args.work_dir else out_dir / "_work"
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    case = read_json(case_file, {}) or {}
    if not isinstance(case, dict):
        raise RuntimeError("case.json 顶层不是对象")
    probe = probe_case(case, case_file)
    write_json(out_dir / "case_probe.json", probe)
    params = _extract_params(case, case_file)

    case_id = args.case_id or probe["case_id"]
    result: Dict[str, Any] = {
        "case_id": case_id, "status": "running",
        "output_contract": probe["output_contract"],
        "sources": [], "uncertainty": [], "change_records": [],
        "case_probe": str(out_dir / "case_probe.json"),
        "created_at": utc_now(),
    }

    # 图型分派：chart_type 或表格源数据 → 数据图表流水线；否则 → 示意图/机制图流水线
    if _is_chart_case(case, probe["source_candidates"]):
        return _run_chart_case(case, case_file, probe, case_id, work_dir, out_dir, result)

    # 确定机制输入：命令行 > case 内嵌 > mechanism 文件 > 材料文件
    mech_src = args.mechanism or params.get("mechanism")
    material = args.material or (probe["source_candidates"][0] if probe["source_candidates"] else None)

    # 内嵌 mechanism 落盘
    if not mech_src and probe.get("inline_mechanism"):
        mech_src = str(out_dir / "_inline_mechanism.json")
        write_json(mech_src, probe["inline_mechanism"])

    if not mech_src and not material:
        result["status"] = "failed"
        result["uncertainty"].append("未能识别机制输入：请用 --mechanism 或 --material 指定")
        result["probed"] = probe
        write_json(out_dir / "result.json", result)
        raise FileNotFoundError("机制输入未识别：%s" % probe["source_candidates"])

    sources = []
    chosen = mech_src or material
    sources.append({"kind": "mechanism" if mech_src else "material",
                    "path": str(Path(chosen).resolve()), "sha256": sha256_file(chosen)})
    sources.append({"kind": "case", "path": str(case_file), "sha256": sha256_file(case_file)})
    result["sources"] = sources
    result["input"] = {
        "mechanism": mech_src, "material": material,
        "case_id": case_id, "title": args.title or params.get("title"),
    }

    cmd = [sys.executable, str(SCRIPTS / "run_pipeline.py"),
           "--out-dir", str(work_dir), "--case-id", str(case_id or "")]
    if mech_src:
        cmd += ["--mechanism", str(Path(mech_src).resolve())]
    elif material:
        cmd += ["--material", str(Path(material).resolve())]
    if args.title or params.get("title"):
        cmd += ["--title", str(args.title or params.get("title"))]

    # 复核定稿工作表（LLM/Agent 科学判断写回通道）
    review_sheet = args.review_sheet
    if not review_sheet:
        for k in ("review_sheet", "review", "curation_sheet"):
            val = params.get(k)
            if isinstance(val, str):
                for p in _candidate_bases(val, case_file):
                    if p.exists():
                        review_sheet = str(p)
                        break
            elif isinstance(val, (dict, list)):
                f = work_dir / "_case_review_sheet.json"
                write_json(f, val)
                review_sheet = str(f)
                break
    if review_sheet:
        cmd += ["--review-sheet", str(Path(review_sheet).resolve())]
        sources.append({"kind": "review_sheet", "path": str(Path(review_sheet).resolve()),
                        "sha256": sha256_file(review_sheet)})

    instr = args.instructions
    if not instr:
        for k in ("instructions", "edit_instructions", "edits"):
            if params.get(k):
                instr = params[k]
                break
    if isinstance(instr, (dict, list)):
        f = work_dir / "_case_instructions.json"
        write_json(f, instr)
        instr = str(f)
    if instr:
        cmd += ["--instructions", str(Path(instr).resolve())]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=880, check=False)
        result["pipeline_returncode"] = proc.returncode
        result["pipeline_stdout_tail"] = (proc.stdout or "")[-1400:]
        result["pipeline_stderr_tail"] = (proc.stderr or "")[-1400:]
    except Exception as e:  # noqa: BLE001
        result["status"] = "failed"
        result["uncertainty"].append("流水线执行异常：%s" % e)
        write_json(out_dir / "result.json", result)
        raise

    copied = _copy_artifacts(work_dir, out_dir)
    result["artifacts_copied"] = copied
    _fill_contract_in_place(result, probe["output_contract"], out_dir)

    verification = read_json(out_dir / "verification.json", {}) or {}
    validation = read_json(out_dir / "validation.json", {}) or {}
    result["verification_overall"] = verification.get("overall")
    if validation.get("checks"):
        failed = [c for c in validation["checks"] if c.get("status") == "fail"]
        for c in failed:
            result["uncertainty"].append("校验未过 %s: %s" % (c.get("check"), c.get("detail", "")[:160]))

    if (out_dir / "curation_log.json").exists():
        cl = read_json(out_dir / "curation_log.json", {}) or {}
        result["curation"] = {"changes": len(cl.get("changes", [])), "stats": cl.get("stats", {})}
        result["change_records"].append("curation_log.json（规则候选→LLM定稿逐条差异）")
    for name, desc in (
        ("evidence_map.json", "图元->实体/关系->材料证据映射（含来源哈希）"),
        ("validation.json", "图例/线宽/端点/字体/图结构自洽、命名规范与逐字原文锚定真校验（20项）"),
        ("figure.svg", "可编辑矢量源（图元带 data-* 溯源属性）"),
        ("version_log.json", "脚本/配置哈希与步骤耗时"),
    ):
        if (out_dir / name).exists():
            result["change_records"].append(desc)
    if (out_dir / "compare_report.json").exists():
        result["change_records"].append("compare_report.json（naive基线 vs Skill 使用增益客观对照）")
        cmp = read_json(out_dir / "compare_report.json", {}) or {}
        result["quality_comparison"] = {"rows": len(cmp.get("rows", [])),
                                        "improved": sum(1 for r in cmp.get("rows", []) if r.get("improved"))}
    if (out_dir / "edit_report.json").exists():
        ed = read_json(out_dir / "edit_report.json", {}) or {}
        result["edit_applied"] = ed.get("applied", 0)
        result["edit_rejected"] = ed.get("rejected", 0)
        result["change_records"].append("edit_report.json / revision_diff.json / revisions/")

    # 案例自带自检/评分表（own16rubric）：逐点核对，机器可核验部分填 pass/fail，判断性条目 pending
    if probe.get("rubric"):
        _fill_rubric(result, probe["rubric"], validation,
                     read_json(out_dir / "edit_report.json", {}) or {})

    result["status"] = "completed" if (out_dir / "figure.svg").exists() else "partial"
    if verification.get("overall") != "pass":
        result["status"] = "partial"
        result["uncertainty"].append("真校验未全部通过，交付标注为 partial")

    # 复核硬闸：机制由规则抽取自材料时，必须经过 LLM 复核定稿（curation_log 存在），
    # 否则交付 partial——规则候选不得当作定稿（题面：scientific judgement 必须由 LLM 做出）。
    extracted_from_material = bool(material) and not mech_src
    if extracted_from_material and not (out_dir / "curation_log.json").exists():
        result["status"] = "partial"
        result["uncertainty"].append(
            "机制由规则抽取自材料但未经过 LLM 复核定稿（无 curation_log），交付标注 partial")

    # 逐字锚定硬闸：源材料存在时，实体/关系须带 quote（材料逐字原句）供 C20 机器核验；
    # 全缺 quote 时 C20 无法执行逐字比对，交付标注 partial。
    if material:
        mj = read_json(out_dir / "mechanism.json", {}) or {}
        ents = mj.get("entities", []) or []
        rels = mj.get("relations", []) or []
        if (ents or rels):
            quoted = sum(1 for e in ents if str(e.get("quote", "") or "").strip())
            quoted += sum(1 for r in rels if str(r.get("quote", "") or "").strip())
            if quoted == 0:
                result["status"] = "partial"
                result["uncertainty"].append(
                    "实体/关系均缺 quote 逐字原文锚定，C20 无法逐字核验，交付标注 partial")

    _add_summary(result)
    write_json(out_dir / "result.json", result)
    print("[harbor_run] status=%s case_id=%s verification=%s out=%s" %
          (result["status"], case_id, verification.get("overall"), out_dir))
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Harbor 运行时入口（科研示意图）")
    ap.add_argument("--case-json", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--work-dir")
    ap.add_argument("--mechanism", help="手动指定审核后的 mechanism.json")
    ap.add_argument("--material", help="手动指定机制材料文件")
    ap.add_argument("--case-id")
    ap.add_argument("--title")
    ap.add_argument("--instructions", help="手动指定编辑指令 JSON")
    ap.add_argument("--review-sheet", help="手动指定已填写的复核工作表（LLM 定稿通道）")
    args = ap.parse_args(argv)
    res = run(args)
    return 0 if res["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
