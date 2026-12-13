#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""edit_diagram.py — 按编辑指令修改 diagram_spec，保留科学事实与溯源。

支持的编辑动作（只允许改图面表达/显示，不改科学事实）：
  - rename_label: 改节点 display_name（不改 id/kind/来源；基因/蛋白书写风格保留）
  - set_relation_style: 改边的 line_style/视觉强调（不改 relation 语义）
  - set_node_style: 改节点配色/大小（不改 kind/区室/来源）
  - hide_legend_item / set_legend_label: 图例显示调整（不改色映射）
  - set_title / set_note: 标题/图注
  - relayout: 重新计算泳道排布
明确禁止（拒绝并记入 rejected）：
  - set_value / change_value / edit_data: 改数据
  - set_relation / change_relation: 改边的科学语义（激活改抑制等）
  - set_kind / set_compartment / set_source: 改实体类型/区室/来源
  - set_confidence: 改证据强度（须回到材料核实，不由编辑指令断言）

每次编辑生成版本快照 revisions/vNNN_spec.json 与 unified diff，支持 --rollback-to 回退。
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

FORBIDDEN = {"set_value", "change_value", "edit_data", "set_relation", "change_relation",
             "set_kind", "set_compartment", "set_source", "set_confidence", "set_species",
             "set_source_sha256"}

ALLOWED = {"rename_label", "set_relation_style", "set_node_style", "hide_legend_item",
           "set_legend_label", "set_title", "set_note", "relayout", "set_display_language"}


def apply_edits(spec: Dict[str, Any], instructions: List[Dict[str, Any]]) -> Dict[str, Any]:
    out = json.loads(json.dumps(spec))  # deep copy
    applied, rejected = [], []
    nodes = {str(n["id"]): n for n in out.get("nodes", [])}
    edges = {str(e["id"]): e for e in out.get("edges", [])}

    for idx, ins in enumerate(instructions):
        if not isinstance(ins, dict):
            rejected.append({"index": idx, "action": "?", "reason": "指令不是对象"})
            continue
        action = str(ins.get("action", ""))
        if action in FORBIDDEN:
            rejected.append({"index": idx, "action": action,
                             "reason": "禁止修改科学事实/数据/来源，须回到材料核实"})
            continue
        if action not in ALLOWED:
            rejected.append({"index": idx, "action": action, "reason": "未知动作"})
            continue
        detail = ""
        if action == "rename_label":
            n = nodes.get(str(ins.get("id")))
            if n and ins.get("display_name"):
                n["display_name"] = str(ins["display_name"])
                detail = "节点%s -> %s" % (ins["id"], n["display_name"])
            else:
                rejected.append({"index": idx, "action": action, "reason": "节点不存在或缺 display_name"})
                continue
        elif action == "set_relation_style":
            e = edges.get(str(ins.get("id")))
            if e and ins.get("line_style") in ("solid", "dashed", "dotted"):
                e["line_style"] = ins["line_style"]
                detail = "边%s线型=%s" % (ins["id"], ins["line_style"])
            else:
                rejected.append({"index": idx, "action": action, "reason": "边不存在或非法线型"})
                continue
        elif action == "set_node_style":
            n = nodes.get(str(ins.get("id")))
            if n:
                n["_style_override"] = {k: v for k, v in ins.items()
                                        if k in ("fill", "stroke", "w", "h")}
                detail = "节点%s样式覆盖" % ins["id"]
            else:
                rejected.append({"index": idx, "action": action, "reason": "节点不存在"})
                continue
        elif action == "set_legend_label":
            for it in out.get("legend", []):
                if it.get("color_key") == ins.get("color_key"):
                    it["label"] = str(ins.get("label", it["label"]))
                    detail = "图例%s标签更新" % ins.get("color_key")
                    break
            else:
                rejected.append({"index": idx, "action": action, "reason": "图例项不存在"})
                continue
        elif action == "hide_legend_item":
            out["legend"] = [it for it in out.get("legend", [])
                             if it.get("color_key") != ins.get("color_key")]
            detail = "隐藏图例%s" % ins.get("color_key")
        elif action == "set_title":
            out["title"] = str(ins.get("title", out.get("title", "")))
            detail = "标题更新"
        elif action == "set_note":
            out["note"] = str(ins.get("note", ""))
            detail = "图注更新"
        elif action == "set_display_language":
            # 仅切换显示语言占位；实体 id/来源不变
            out["display_language"] = str(ins.get("language", "zh"))
            detail = "显示语言=%s" % out["display_language"]
        elif action == "relayout":
            detail = "布局重算标记（需由 build_diagram 重新生成坐标）"
            out["_relayout_requested"] = True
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
    ap = argparse.ArgumentParser(description="按指令编辑 diagram_spec（保留科学事实）")
    ap.add_argument("--spec", required=True, help="当前 diagram_spec.json")
    ap.add_argument("--instructions", required=True, help="编辑指令 JSON（list）")
    ap.add_argument("--out", required=True, help="编辑后 spec 输出")
    ap.add_argument("--revisions", default="revisions", help="版本快照目录")
    ap.add_argument("--rollback-to", help="回退到指定版本 vNNN")
    ap.add_argument("--report", required=True, help="edit_report.json")
    ap.add_argument("--diff", required=True, help="revision_diff.json")
    args = ap.parse_args(argv)

    rev_dir = Path(args.revisions)
    rev_dir.mkdir(parents=True, exist_ok=True)
    original = read_json(args.spec, {}) or {}

    # 回退模式：直接加载快照写出
    if args.rollback_to:
        snap = rev_dir / ("%s_spec.json" % args.rollback_to)
        if not snap.exists():
            raise SystemExit("快照不存在：%s" % snap)
        restored = read_json(snap, {})
        write_json(args.out, restored)
        write_json(args.report, {"action": "rollback", "to": args.rollback_to,
                                 "applied": 0, "rejected": 0, "at": utc_now()})
        write_json(args.diff, {"action": "rollback", "to": args.rollback_to, "unified_diff": ""})
        print("[edit_diagram] rollback to %s" % args.rollback_to)
        return 0

    instructions = read_json(args.instructions, []) or []
    if isinstance(instructions, dict):
        instructions = instructions.get("instructions", instructions.get("edits", []))
    edited = apply_edits(original, instructions)
    write_json(args.out, edited)

    meta = edited.get("_edit_meta", {})
    write_json(args.report, {
        "applied": len(meta.get("applied", [])),
        "rejected": len(meta.get("rejected", [])),
        "applied_detail": meta.get("applied", []),
        "rejected_detail": meta.get("rejected", []),
        "at": utc_now(),
    })

    # 版本快照 + unified diff
    versions = _version_list(rev_dir)
    next_v = max(versions) + 1 if versions else 0
    snap_name = "v%03d_spec.json" % next_v
    write_json(rev_dir / snap_name, edited)
    before = json.dumps(original, ensure_ascii=False, indent=2).splitlines(keepends=True)
    after = json.dumps(edited, ensure_ascii=False, indent=2).splitlines(keepends=True)
    udiff = "".join(difflib.unified_diff(before, after, fromfile="spec_before", tofile=snap_name))
    write_json(args.diff, {"from_version": ("v%03d" % (next_v - 1)) if versions else "base",
                           "to_version": "v%03d" % next_v,
                           "snapshot": snap_name,
                           "unified_diff": udiff[:8000]})
    print("[edit_diagram] applied=%d rejected=%d version=%s -> %s" %
          (len(meta.get("applied", [])), len(meta.get("rejected", [])), "v%03d" % next_v, args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
