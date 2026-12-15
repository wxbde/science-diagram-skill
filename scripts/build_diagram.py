#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_diagram.py — 由 mechanism.json 生成带布局的 diagram_spec.json。

布局规则（对应"通路方向与拓扑布局"评分点）：
  - 泳道自上而下：胞外 -> 膜 -> 胞内 -> 核内 -> 其他 -> 未标注，代表通路层级；
  - 跨膜受体落 membrane 泳道并标 transmembrane=true，不画进胞内；
  - 同泳道实体按拓扑顺序横向排列（由 relations 的 source->target 推导，稳定排序）；
  - feedback=true 的边走泳道间的背面弧线，避免与主路径重叠；
  - direction=unknown 的边用虚线 + 灰端点，图例标"关系待确认"，不臆造方向。

图例映射由统一色表 config/style_presets.json 的 edge_colors/legend_map 生成，
图元颜色按 relation.color_key 取用 —— 图例、图面、数据三者共用同一张表。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_json, write_json, utc_now, sha256_file  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parent.parent

NODE_W = 118
NODE_H = 58


def _style() -> Dict[str, Any]:
    return read_json(SKILL_ROOT / "config" / "style_presets.json", {})


def _compartments() -> Dict[str, Any]:
    return read_json(SKILL_ROOT / "config" / "compartments.json", {})


def _imap() -> Dict[str, Any]:
    return read_json(SKILL_ROOT / "config" / "interaction_map.json", {})


def _rel_semantics(r: Dict[str, Any]) -> Dict[str, Any]:
    """关系语义字段兜底：Agent 若只写 {id,source,target,relation}，从 interaction_map
    按 relation 类型推导 marker/line_style/color_key/default_confidence，不要求预计算。"""
    rel = r.get("relation", "unknown")
    cfg = _imap().get("relations", {}).get(rel, {})
    return {
        "marker": r.get("marker", cfg.get("marker", "none")),
        "line_style": r.get("line_style", cfg.get("line_style", "solid")),
        "color_key": r.get("color_key", cfg.get("color_key", rel)),
        "confidence": r.get("confidence", cfg.get("default_confidence", "low")),
    }


def _resolve_map(entities: List[Dict[str, Any]]) -> Dict[str, str]:
    """关系端点归一映射：source/target 可写实体 id 或 label，统一归一到 label。

    通用示意图常出现短 id（如 d1）与中文长 label（如「实际效果（40）」）不一致，
    若只按 label 匹配会把边全部丢弃。返回 {id: label, label: label}。
    """
    m: Dict[str, str] = {}
    for e in entities:
        lid = str(e.get("id", "")).strip()
        lab = str(e.get("label", "")).strip()
        if lid:
            m[lid] = lab or lid
        if lab:
            m[lab] = lab
    return m


def _main_chain(entities: List[Dict[str, Any]], relations: List[Dict[str, Any]]) -> List[str]:
    """求主通路（最长 forward 链），作为从左到右的主干列顺序。

    - 只走 direction=forward 且非 feedback 的边；
    - 从入度为 0 的节点出发，沿出边走到末端，取最长的一条；
    - 主干之外的节点（分支/旁支）按原顺序排在右侧附加列。
    这样跨区室的边自然成为斜线/竖线，方向由左->右一目了然，
    避免"每个泳道独立等分"导致的跨泳道大折线与连线错位。
    """
    labels = [e["label"] for e in entities]
    label_set = set(labels)
    id_to_label = _resolve_map(entities)
    succ: Dict[str, List[str]] = {l: [] for l in labels}
    indeg: Dict[str, int] = {l: 0 for l in labels}
    for r in relations:
        s = id_to_label.get(str(r.get("source", "")))
        t = id_to_label.get(str(r.get("target", "")))
        if (r.get("direction") == "forward" and not r.get("feedback")
                and s in label_set and t in label_set):
            succ[s].append(t)
            indeg[t] += 1
    pos = {l: i for i, l in enumerate(labels)}

    def longest_from(start: str, visited: frozenset = frozenset()) -> List[str]:
        # 记忆化 DFS，求以 start 开头的最长不重复路径（visited 防环：代际传递
        # 等机制会形成 A→B→C→A 的环，不能无限递归）
        if start in visited:
            return []
        best = [start]
        for nxt in sorted(succ.get(start, []), key=lambda l: pos[l]):
            if nxt == start or nxt in visited:
                continue
            cand = [start] + longest_from(nxt, visited | {start})
            if len(cand) > len(best):
                best = cand
        return best

    starts = [l for l in labels if indeg[l] == 0] or labels[:1]
    best: List[str] = []
    for s in starts:
        cand = longest_from(s)
        if len(cand) > len(best):
            best = cand
    # 防止环导致的重复节点：保留首次出现
    seen, chain = set(), []
    for l in best:
        if l not in seen:
            seen.add(l)
            chain.append(l)
    # 旁支：不在主干里的按原顺序附加
    for l in labels:
        if l not in seen:
            chain.append(l)
    return chain


def _hex_mix(c1: str, c2: str, t: float) -> str:
    """在两种十六进制颜色间线性插值，t∈[0,1]。"""
    def parse(c: str) -> tuple:
        h = c.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    a, b = parse(c1), parse(c2)
    t = max(0.0, min(1.0, t))
    return "#%02X%02X%02X" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _encode_data(e: Dict[str, Any], de: Dict[str, Any]) -> Dict[str, Any]:
    """把实体 data 数值解析为视觉编码（节点大小缩放 + 填充色深浅）。

    返回 {encoded_size_scale, encoded_fill, encoded_fields, encoded_values,
          clamped, missing_source}。无数据字段时给出中性值 1.0 / 空，
    让渲染器退回 kind 默认填充，避免臆造。
    """
    data = e.get("data") or {}
    src = e.get("data_source") or {}
    out = {
        "encoded_size_scale": 1.0, "encoded_fill": "",
        "encoded_fields": [], "encoded_values": {},
        "clamped": [], "missing_source": [],
    }
    size_cfg = de.get("node_size", {})
    color_cfg = de.get("node_color", {})

    # 节点大小 ← expression
    fld = size_cfg.get("field", "expression")
    if size_cfg.get("enabled") and fld in data:
        try:
            v = float(data[fld])
            lo, hi = float(size_cfg.get("min_value", 0)), float(size_cfg.get("max_value", 5))
            slo, shi = float(size_cfg.get("min_scale", 0.82)), float(size_cfg.get("max_scale", 1.30))
            t = (v - lo) / (hi - lo) if hi > lo else 0.0
            if t < 0 or t > 1:
                out["clamped"].append(fld)
            out["encoded_size_scale"] = round(slo + (shi - slo) * max(0.0, min(1.0, t)), 3)
            out["encoded_fields"].append(fld)
            out["encoded_values"][fld] = v
            if not src.get(fld):
                out["missing_source"].append(fld)
        except (TypeError, ValueError):
            out["missing_source"].append(fld)

    # 填充深浅 ← significance（p 越小越接近 to_fill）
    fldc = color_cfg.get("field", "significance")
    if color_cfg.get("enabled") and fldc in data:
        try:
            v = float(data[fldc])
            pmax, pmin = float(color_cfg.get("max_p", 0.05)), float(color_cfg.get("min_p", 0.001))
            t = (pmax - v) / (pmax - pmin) if pmax > pmin else 0.0
            if t < 0 or t > 1:
                out["clamped"].append(fldc)
            out["encoded_fill"] = _hex_mix(color_cfg.get("from_fill", "#FDEDEA"),
                                           color_cfg.get("to_fill", "#C0392B"), t)
            out["encoded_fields"].append(fldc)
            out["encoded_values"][fldc] = v
            if not src.get(fldc):
                out["missing_source"].append(fldc)
        except (TypeError, ValueError):
            out["missing_source"].append(fldc)
    return out


def build(mech: Dict[str, Any]) -> Dict[str, Any]:
    style = _style()
    de = style.get("data_encoding", {})
    comp = _compartments()
    W = int(style.get("figure_width", 1180))
    H = int(style.get("figure_height", 760))
    lane_order = comp.get("lane_order", [])
    entities = mech.get("entities", [])
    relations = mech.get("relations", [])

    # 按泳道分组，泳道内按拓扑序
    groups: Dict[str, List[Dict[str, Any]]] = {k: [] for k in lane_order}
    for e in entities:
        lane = e.get("compartment", "unknown")
        groups.setdefault(lane, []).append(e)
    used_lanes = [l for l in lane_order if groups.get(l)]
    # 通用示意图：材料自带的阶段/模块/层级泳道不在生物预设里，也要渲染
    for l in groups:
        if l not in used_lanes and groups.get(l):
            used_lanes.append(l)
    n_lanes = max(len(used_lanes), 1)
    top, bottom = 70, H - 150  # 顶部留标题，底部留图例（含关系图例+数据编码图例）
    lane_h = (bottom - top) / n_lanes

    nodes: List[Dict[str, Any]] = []
    lane_rects: List[Dict[str, Any]] = []
    chain = _main_chain(entities, relations)
    col_of = {l: i for i, l in enumerate(chain)}
    n_cols = max(len(chain), 1)
    col_gap = (W - 72) / n_cols
    node_w = min(NODE_W, col_gap - 12)

    for li, lane in enumerate(used_lanes):
        y0 = top + li * lane_h
        y1 = y0 + lane_h
        lane_rects.append({
            "id": "lane_%s" % lane, "lane": lane,
            "label": comp.get("lanes", {}).get(lane, {}).get("label_zh", lane),
            "y0": round(y0, 1), "y1": round(y1, 1),
        })
    # 全局列定位：每个节点按主链列号取 x，按其区室泳道取 y
    for e in entities:
        lane = e.get("compartment", "unknown")
        li = used_lanes.index(lane) if lane in used_lanes else len(used_lanes) - 1
        y0, y1 = top + li * lane_h, top + (li + 1) * lane_h
        col = col_of.get(e["label"], 0)
        cx = 36 + col_gap * (col + 0.5)
        cy = (y0 + y1) / 2
        enc = _encode_data(e, de)
        # 大小编码只作用于节点视觉尺寸，受列宽上限约束，避免与相邻节点重叠
        scale = enc["encoded_size_scale"]
        nw = min(node_w * scale, col_gap - 8)
        nh = NODE_H * scale
        nodes.append({
            "id": e["id"], "label": e["label"],
            "display_name": e.get("display_name", e["label"]),
            "kind": e.get("kind", "protein"),
            "species": e.get("species", ""),
            "compartment": lane,
            "transmembrane": bool(e.get("transmembrane", False)),
            "confidence": e.get("confidence", ""),
            "source_ref": e.get("source_ref", ""),
            "quote": e.get("quote", ""),
            "data": e.get("data", {}),
            "data_source": e.get("data_source", {}),
            "encoded_size_scale": enc["encoded_size_scale"],
            "encoded_fill": enc["encoded_fill"],
            "encoded_fields": enc["encoded_fields"],
            "encoded_values": enc["encoded_values"],
            "clamped": enc["clamped"],
            "missing_source": enc["missing_source"],
            "x": round(cx - nw / 2, 1), "y": round(cy - nh / 2, 1),
            "w": round(nw, 1), "h": round(nh, 1),
        })

    pos: Dict[str, Any] = {}
    for n in nodes:
        pos[n["label"]] = n
        if n.get("id"):
            pos[str(n["id"])] = n
    lane_index = {l: i for i, l in enumerate(used_lanes)}

    edges: List[Dict[str, Any]] = []
    dangling_edges: List[Dict[str, Any]] = []
    for r in relations:
        s, t = pos.get(r.get("source", "")), pos.get(r.get("target", ""))
        if not s or not t:
            # 悬空边：端点指向不存在的实体——不静默丢弃，记入 spec 供校验拦截（C18）
            dangling_edges.append({"id": r.get("id", ""), "source": r.get("source", ""),
                                   "target": r.get("target", ""), "relation": r.get("relation", "unknown")})
            continue
        scx, scy = s["x"] + s["w"] / 2, s["y"] + s["h"] / 2
        tcx, tcy = t["x"] + t["w"] / 2, t["y"] + t["h"] / 2
        same_lane = s["compartment"] == t["compartment"]
        feedback = bool(r.get("feedback"))
        label_at = None

        if feedback:
            # 反馈弧：从源底边绕外侧到目标顶边，避免压主路径；端点在边界
            sx, sy = scx, s["y"] + s["h"]
            tx, ty = tcx, t["y"]
            bow = 34.0 if scx <= tcx else -34.0
            path = [(sx, sy), (sx + bow, sy + 22), (tx + bow, ty - 22), (tx, ty)]
            label_at = (round(sx + bow, 1), round((sy + ty) / 2, 1))
        elif same_lane:
            # 同泳道：源右边界 -> 目标左边界（或反向），水平直线
            if scx <= tcx:
                sx, tx = s["x"] + s["w"], t["x"]
            else:
                sx, tx = s["x"], t["x"] + t["w"]
            sy = ty = scy
            path = [(sx, sy), (tx, ty)]
            # 标签移到节点框下方泳道空白区，避免挤在窄缝或压上方竖线
            label_at = (round((sx + tx) / 2, 1), round(sy + NODE_H / 2 + 16, 1))
        else:
            # 跨泳道：源朝目标一侧的边界中点 -> 正交折线 -> 目标边界
            # 垂直方向：目标在下方则从源底边出、目标顶边入；反之相反
            if tcy > scy:
                sy = s["y"] + s["h"]
                ty = t["y"]
            else:
                sy = s["y"]
                ty = t["y"] + t["h"]
            # 水平方向：若两列相邻较近，直接用源/目标列中心做折线；
            # 否则在中列转折，避免斜穿其他节点
            midx = round((scx + tcx) / 2, 1)
            path = [(scx, sy), (scx, (sy + ty) / 2), (midx, (sy + ty) / 2),
                    (midx, ty), (tcx, ty)]
            if abs(tcx - midx) < 4:
                path = [(scx, sy), (scx, ty), (tcx, ty)]
            label_at = (round((scx + midx) / 2, 1), round((sy + ty) / 2 - 9, 1))
        sem = _rel_semantics(r)
        edges.append({
            "id": r.get("id", "e%d" % len(edges)), "source": r.get("source", ""), "target": r.get("target", ""),
            "relation": r.get("relation", "unknown"),
            "marker": sem["marker"], "line_style": sem["line_style"], "color_key": sem["color_key"],
            "direction": r.get("direction", "unknown"),
            "confidence": sem["confidence"],
            "feedback": feedback,
            "phrase": r.get("phrase", ""),
            "evidence": r.get("evidence", ""),
            "source_ref": r.get("source_ref", ""),
            "quote": r.get("quote", ""),
            "path": [[round(x, 1), round(y, 1)] for x, y in path],
            "label_at": list(label_at),
        })

    # 图例：只为实际出现在图里的 relation 生成，颜色直接取统一色表
    used_keys: List[str] = []
    for e in edges:
        k = e["color_key"]
        if k not in used_keys:
            used_keys.append(k)
    colors = style.get("edge_colors", {})
    legend_map = style.get("legend_map", {})
    legend = [{
        "color_key": k, "label": legend_map.get(k, k),
        "color": colors.get(k, "#9AA0A6"),
        "marker": next((e["marker"] for e in edges if e["color_key"] == k), "none"),
    } for k in used_keys]
    # 端点样式图例（区分无向/抑制/激活）
    marker_map = read_json(SKILL_ROOT / "config" / "interaction_map.json", {}).get("markers", {})
    marker_legend = [{"marker": mk, "label": mv.get("label_zh", mk)}
                     for mk, mv in marker_map.items()
                     if any(e["marker"] == mk for e in edges)]

    # 数据编码图例：只列出实际有节点被编码的通道，值域来自统一配置
    de_legend: List[Dict[str, Any]] = []
    encoded_nodes = [n for n in nodes if n.get("encoded_fields")]
    if de.get("node_size", {}).get("enabled") and any(
            de["node_size"]["field"] in n.get("encoded_fields", []) for n in nodes):
        c = de["node_size"]
        de_legend.append({"channel": "node_size", "field": c["field"],
                          "unit": c.get("unit", ""),
                          "label": c.get("label_zh", "节点大小"),
                          "range": [c.get("min_value"), c.get("max_value")],
                          "scale": [c.get("min_scale"), c.get("max_scale")]})
    if de.get("node_color", {}).get("enabled") and any(
            de["node_color"]["field"] in n.get("encoded_fields", []) for n in nodes):
        c = de["node_color"]
        de_legend.append({"channel": "node_color", "field": c["field"],
                          "unit": c.get("unit", ""),
                          "label": c.get("label_zh", "填充深浅"),
                          "range": [c.get("max_p"), c.get("min_p")],
                          "colors": [c.get("from_fill"), c.get("to_fill")]})
    enc_report = {
        "encoded_node_count": len(encoded_nodes),
        "legend": de_legend,
        "clamped": [{"id": n["id"], "fields": n.get("clamped", [])}
                    for n in nodes if n.get("clamped")],
        "missing_source": [{"id": n["id"], "fields": n.get("missing_source", [])}
                           for n in nodes if n.get("missing_source")],
    }

    return {
        "schema_version": "science-diagram/diagram-1.0",
        "built_at": utc_now(),
        "case_id": mech.get("case_id", ""),
        "title": mech.get("title", "科研示意图"),
        "subfigure": mech.get("subfigure", ""),
        "note": mech.get("note", ""),
        "source": mech.get("source", ""),
        "source_sha256": mech.get("source_sha256", ""),
        "canvas": {"width": W, "height": H},
        "style_digest": "style_presets.json",
        "lanes": lane_rects,
        "nodes": nodes,
        "edges": edges,
        "dangling_edges": dangling_edges,
        "legend": legend,
        "marker_legend": marker_legend,
        "data_encoding": de_legend,
        "encoding_report": enc_report,
        "uncertainties": mech.get("uncertainties", []),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="由 mechanism.json 生成布局 spec")
    ap.add_argument("--mechanism", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    mech = read_json(args.mechanism, {}) or {}
    spec = build(mech)
    write_json(args.out, spec)
    print("[build_diagram] nodes=%d edges=%d lanes=%d -> %s" %
          (len(spec["nodes"]), len(spec["edges"]), len(spec["lanes"]), args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
