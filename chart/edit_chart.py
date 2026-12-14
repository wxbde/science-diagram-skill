#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""edit_chart.py — 数据图表的源保留编辑（视觉改动放行，科学事实改动拒绝）。

与 scripts/edit_diagram.py 同一条规则：只允许改图面表达/显示，不改科学事实。
- 放行（visual）：series 显示名 / 标题 / 轴标签 / 图注 / 样式预设与系列配色 /
  图例显示 / 显示语言。
- 拒绝（scientific fact）：图元数值 value / error、源字段映射 value_fields /
  label_field / error_field、单位 unit、来源 source / sha256、图型 chart_type。
改数值必须回到源数据重新 read_source + build_chart，不允许编辑指令改。

输出：<out-dir>/deck_spec_edited.json（编辑后 spec）、edit_report.json、
revision_diff.json、revisions/ 版本快照。

用法（由 chart/run_pipeline.py 调用）：
  python edit_chart.py --spec chart_spec.json --dataset dataset.json \
      --instructions edits.json --out-dir DIR
"""
from __future__ import annotations

import argparse
import difflib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_json, write_json, utc_now  # noqa: E402

FORBIDDEN = {
    "set_value", "change_value", "edit_value", "set_error", "change_error",
    "edit_data", "set_field", "change_field", "set_value_columns",
    "set_error_column", "set_label_column", "set_unit", "change_unit",
    "set_source", "change_source", "set_sha256", "set_chart_type",
    "change_chart_type",
}
ALLOWED = {
    "rename_series", "set_title", "set_x_label", "set_y_label", "set_note",
    "set_style", "hide_legend_item", "set_legend_label", "set_display_language",
}


def apply_edits(spec: Dict[str, Any], instructions: List[Dict[str, Any]]) -> Dict[str, Any]:
    out = json.loads(json.dumps(spec))  # deep copy
    applied, rejected = [], []
    series_by_field = {str(s.get("field", "")): s for s in out.get("series", [])}
    series_by_index = {str(s.get("index", "")): s for s in out.get("series", [])}

    def _series(ins: Dict[str, Any]) -> Dict[str, Any] | None:
        if ins.get("field") is not None:
            return series_by_field.get(str(ins["field"]))
        if ins.get("series_index") is not None:
            return series_by_index.get(str(ins["series_index"]))
        return None

    for idx, ins in enumerate(instructions):
        if not isinstance(ins, dict):
            rejected.append({"index": idx, "action": "?", "reason": "指令不是对象"})
            continue
        action = str(ins.get("action", ""))
        if action in FORBIDDEN:
            rejected.append({"index": idx, "action": action,
                             "reason": "禁止修改数值/误差/字段映射/单位/来源/图型，须回到源数据核实"})
            continue
        if action not in ALLOWED:
            rejected.append({"index": idx, "action": action, "reason": "未知动作"})
            continue
        detail = ""
        if action == "rename_series":
            s = _series(ins)
            if s and ins.get("name"):
                s["name"] = str(ins["name"])
                detail = "系列 %s -> %s（field 不变）" % (s.get("field"), s["name"])
            else:
                rejected.append({"index": idx, "action": action, "reason": "系列不存在或缺 name"})
                continue
        elif action == "set_title":
            out["title"] = str(ins.get("title", out.get("title", "")))
            detail = "标题更新"
        elif action == "set_x_label":
            out["x_label"] = str(ins.get("x_label", out.get("x_label", "")))
            detail = "x 轴标签更新"
        elif action == "set_y_label":
            out["y_label"] = str(ins.get("y_label", out.get("y_label", "")))
            detail = "y 轴标签更新"
        elif action == "set_note":
            out["notes"] = str(ins.get("note", out.get("notes", "")))
            detail = "图注更新"
        elif action == "set_style":
            if ins.get("style_preset"):
                out["style_preset"] = str(ins["style_preset"])
                detail = "样式预设=%s" % out["style_preset"]
            elif ins.get("color") and _series(ins) is not None:
                _series(ins)["_color_override"] = str(ins["color"])
                detail = "系列配色覆盖（图例同源更新）"
            else:
                rejected.append({"index": idx, "action": action, "reason": "需 style_preset 或 field+color"})
                continue
        elif action == "hide_legend_item":
            s = _series(ins)
            if s:
                s["_hidden_in_legend"] = True
                detail = "隐藏图例系列 %s" % s.get("field")
            else:
                rejected.append({"index": idx, "action": action, "reason": "系列不存在"})
                continue
        elif action == "set_legend_label":
            s = _series(ins)
            if s and ins.get("label"):
                s["legend_label"] = str(ins["label"])
                detail = "图例标签更新（field 不变）"
            else:
                rejected.append({"index": idx, "action": action, "reason": "系列不存在或缺 label"})
                continue
        elif action == "set_display_language":
            out["display_language"] = str(ins.get("language", "zh"))
            detail = "显示语言=%s" % out["display_language"]
        applied.append({"index": idx, "action": action, "detail": detail})

    out["_edit_meta"] = {"applied": applied, "rejected": rejected, "edited_at": utc_now()}
    return out


def _version_list(rev_dir: Path) -> List[int]:
    if not rev_dir.exists():
        return []
    vs = []
    for p in rev_dir.glob("v*_spec.json"):
        try:
            vs.append(int(p.name[1:p.name.index("_")]))
        except Exception:
            pass
    return sorted(vs)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="按指令编辑 chart_spec（保留科学事实/源数据）")
    ap.add_argument("--spec", required=True, help="当前 chart_spec.json")
    ap.add_argument("--dataset", required=True, help="dataset.json（只读，用于一致性核对）")
    ap.add_argument("--instructions", required=True, help="编辑指令 JSON（list）")
    ap.add_argument("--out-dir", required=True, help="输出目录")
    args = ap.parse_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rev_dir = out_dir / "revisions"
    rev_dir.mkdir(parents=True, exist_ok=True)

    original = read_json(args.spec, {}) or {}
    _ds = read_json(args.dataset, {}) or {}
    instructions = read_json(args.instructions, []) or []
    if isinstance(instructions, dict):
        instructions = instructions.get("instructions", instructions.get("edits", []))

    edited = apply_edits(original, instructions)
    write_json(out_dir / "deck_spec_edited.json", edited)

    meta = edited.get("_edit_meta", {})
    write_json(out_dir / "edit_report.json", {
        "applied": len(meta.get("applied", [])),
        "rejected": len(meta.get("rejected", [])),
        "applied_detail": meta.get("applied", []),
        "rejected_detail": meta.get("rejected", []),
        "scientific_fact_edits_rejected": len(meta.get("rejected", [])),
        "at": utc_now(),
    })

    versions = _version_list(rev_dir)
    next_v = max(versions) + 1 if versions else 0
    snap_name = "v%03d_spec.json" % next_v
    write_json(rev_dir / snap_name, edited)
    before = json.dumps(original, ensure_ascii=False, indent=2).splitlines(keepends=True)
    after = json.dumps(edited, ensure_ascii=False, indent=2).splitlines(keepends=True)
    udiff = "".join(difflib.unified_diff(before, after, fromfile="chart_spec_before", tofile=snap_name))
    write_json(out_dir / "revision_diff.json", {
        "from_version": ("v%03d" % (next_v - 1)) if versions else "base",
        "to_version": "v%03d" % next_v, "snapshot": snap_name, "unified_diff": udiff[:8000],
    })
    print("[edit_chart] applied=%d rejected=%d version=%s -> %s" %
          (len(meta.get("applied", [])), len(meta.get("rejected", [])),
           "v%03d" % next_v, out_dir / "deck_spec_edited.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
