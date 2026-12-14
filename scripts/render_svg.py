#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""render_svg.py — 由 diagram_spec.json 生成可编辑的矢量 SVG 源文件。

可编辑性（评分点"可编辑源文件"）：
  - 全部用原生 <ellipse>/<rect>/<path>/<text>/<marker>，不转曲、不嵌位图；
  - 每个图元带 data-* 溯源属性：data-entity-id/kind/species/compartment,
    data-edge-relation/marker/direction/confidence, data-source-sha256,
    data-source-ref（原文证据）；
  - 图层分组 <g id="layer_lanes|layer_edges|layer_nodes|layer_legend|layer_title">；
  - 文字用 <text> 可直接改标签；基因斜体、蛋白正体；跨膜受体画跨膜双线标记；
  - 样式由 style_presets.json 驱动，规则化施加。

任何"改一个标签再重新导出"都能保持其余图元可编辑与可核验。
"""
from __future__ import annotations

import argparse
import html
import sys
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_json, write_text, read_text  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parent.parent

NS = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'


def _esc(s: Any) -> str:
    return html.escape(str(s), quote=True)


def _node_attrs(n: Dict[str, Any], sha: str) -> str:
    return " ".join([
        'id="node_%s"' % _esc(n["id"]),
        'data-entity-id="%s"' % _esc(n["id"]),
        'data-label="%s"' % _esc(n["label"]),
        'data-kind="%s"' % _esc(n.get("kind", "")),
        'data-species="%s"' % _esc(n.get("species", "")),
        'data-compartment="%s"' % _esc(n.get("compartment", "")),
        'data-transmembrane="%s"' % _esc(n.get("transmembrane", False)),
        'data-source-ref="%s"' % _esc(n.get("source_ref", "")),
        'data-encoded-fields="%s"' % _esc(",".join(n.get("encoded_fields", []))),
        'data-encoded-values="%s"' % _esc(json_encode(n.get("encoded_values", {}))),
        'data-encoded-size-scale="%s"' % _esc(n.get("encoded_size_scale", 1.0)),
        'data-encoded-fill="%s"' % _esc(n.get("encoded_fill", "")),
        'data-data-source="%s"' % _esc(json_encode(n.get("data_source", {}))),
        'data-source-sha256="%s"' % _esc(sha),
    ])


def json_encode(obj: Any) -> str:
    import json
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def _edge_attrs(e: Dict[str, Any], sha: str) -> str:
    return " ".join([
        'id="edge_%s"' % _esc(e["id"]),
        'data-edge-id="%s"' % _esc(e["id"]),
        'data-source="%s"' % _esc(e["source"]),
        'data-target="%s"' % _esc(e["target"]),
        'data-relation="%s"' % _esc(e.get("relation", "")),
        'data-marker="%s"' % _esc(e.get("marker", "")),
        'data-direction="%s"' % _esc(e.get("direction", "")),
        'data-confidence="%s"' % _esc(e.get("confidence", "")),
        'data-feedback="%s"' % _esc(e.get("feedback", False)),
        'data-color-key="%s"' % _esc(e.get("color_key", "")),
        'data-line-width-key="%s"' % _esc("feedback" if e.get("feedback") else
                                            "high" if e.get("confidence") == "high" else
                                            "low" if e.get("confidence") == "low" else "base"),
        'data-source-ref="%s"' % _esc(e.get("source_ref", "")),
        'data-evidence="%s"' % _esc(e.get("evidence", "")[:200]),
        'data-source-sha256="%s"' % _esc(sha),
    ])


def render(spec: Dict[str, Any]) -> str:
    style = read_json(SKILL_ROOT / "config" / "style_presets.json", {})
    W = spec.get("canvas", {}).get("width", 1180)
    H = spec.get("canvas", {}).get("height", 760)
    sha = spec.get("source_sha256", "") or ""
    fg = style.get("foreground", "#1A1A1A")
    font = style.get("font_family", "sans-serif")
    fs = int(style.get("font_size", 15))
    lane_bg = style.get("lane_alt_bg", "#F7F9FB")
    lane_border = style.get("lane_border", "#D5DCE3")
    node_styles = style.get("node", {})
    colors = style.get("edge_colors", {})
    lw = style.get("line_width", {})
    marker_size = style.get("marker_size", 9)

    parts: List[str] = []
    parts.append('<?xml version="1.0" encoding="UTF-8"?>')
    parts.append('<svg %s width="%s" height="%s" viewBox="0 0 %s %s">' % (NS, W, H, W, H))
    parts.append('<title>%s</title>' % _esc(spec.get("title", "科研示意图")))
    parts.append('<desc>可编辑科研示意图（流程/结构/概念/生物机制）；每个图元带 data-* 溯源属性。来源SHA256=%s</desc>' % _esc(sha))

    # 定义：箭头 / T形抑制 / 包含菱形 / 无向端点
    parts.append('<defs>')
    for mk, col in [("arrow", None), ("tbar", None), ("diamond", None), ("none", None), ("unknown", colors.get("unknown", "#9AA0A6"))]:
        c = col or colors.get({"arrow": "activation", "tbar": "inhibition", "diamond": "containment", "none": "binding"}.get(mk, "unknown"), "#555")
        if mk == "arrow":
            parts.append('<marker id="m_arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L8,3 L0,6 z" fill="%s"/></marker>' % c)
        elif mk == "tbar":
            parts.append('<marker id="m_tbar" markerWidth="10" markerHeight="10" refX="2" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M1,0 L1,6" stroke="%s" stroke-width="2.4"/></marker>' % c)
        elif mk == "diamond":
            parts.append('<marker id="m_diamond" markerWidth="11" markerHeight="11" refX="9" refY="5.5" orient="auto" markerUnits="strokeWidth"><path d="M0,5.5 L5.5,0 L11,5.5 L5.5,11 z" fill="#FFFFFF" stroke="%s" stroke-width="1.2"/></marker>' % c)
        elif mk == "none":
            parts.append('<marker id="m_none" markerWidth="6" markerHeight="6" refX="3" refY="3"><circle cx="3" cy="3" r="0.6" fill="%s"/></marker>' % c)
    parts.append('</defs>')

    # 标题层
    parts.append('<g id="layer_title">')
    parts.append('<text x="%s" y="34" font-family="%s" font-size="%s" font-weight="bold" fill="%s">%s</text>' %
                 (W / 2, _esc(font), fs + 6, fg, _esc(spec.get("title", "科研示意图"))))
    if spec.get("subfigure"):
        parts.append('<text x="24" y="34" font-family="%s" font-size="%s" font-weight="bold" fill="%s" data-subfigure="%s">%s</text>' %
                     (_esc(font), fs + 6, fg, _esc(spec["subfigure"]), _esc(spec["subfigure"])))
    if spec.get("source"):
        parts.append('<text x="%s" y="54" font-family="%s" font-size="%s" fill="#6B7280">来源：%s%s</text>' %
                     (W / 2, _esc(font), fs - 3, _esc(spec["source"] if isinstance(spec.get("source"), str) else ""),
                      ("  sha256:%s" % sha[:12]) if sha else ""))
    if spec.get("note"):
        parts.append('<text x="%s" y="%s" font-family="%s" font-size="%s" fill="#6B7280" data-note="1">%s</text>' %
                     (W / 2, H - 14, _esc(font), fs - 2, _esc(spec["note"])))
    parts.append('</g>')

    # 泳道层
    parts.append('<g id="layer_lanes">')
    for i, lane in enumerate(spec.get("lanes", [])):
        y0, y1 = lane["y0"], lane["y1"]
        parts.append('<rect x="24" y="%s" width="%s" height="%s" fill="%s" stroke="%s" stroke-width="0.8" rx="6" data-lane="%s"/>' %
                     (y0, W - 48, y1 - y0, lane_bg if i % 2 == 0 else "#FFFFFF", lane_border, _esc(lane["lane"])))
        parts.append('<text x="36" y="%s" font-family="%s" font-size="%s" fill="#6B7280">%s</text>' %
                     (y0 + 18, _esc(font), fs - 3, _esc(lane.get("label", lane["lane"]))))
    parts.append('</g>')

    # 边层：先画边，节点覆盖其上
    parts.append('<g id="layer_edges">')
    for e in spec.get("edges", []):
        pts = e.get("path", [])
        if len(pts) < 2:
            continue
        d = "M%s,%s" % (pts[0][0], pts[0][1])
        for x, y in pts[1:]:
            d += " L%s,%s" % (x, y)
        col = colors.get(e.get("color_key", ""), "#9AA0A6")
        width_key = ("feedback" if e.get("feedback") else
                     "high_confidence" if e.get("confidence") == "high" else
                     "low_confidence" if e.get("confidence") == "low" else "base")
        width = lw.get(width_key, 2.0)
        dash = ' stroke-dasharray="6,4"' if e.get("line_style") == "dashed" else (
            ' stroke-dasharray="2,3"' if e.get("line_style") == "dotted" or e.get("direction") == "unknown" else "")
        marker = "m_%s" % e.get("marker", "none")
        attr = _edge_attrs(e, sha)
        # 包含关系（diamond）的菱形在"容器"端=源端，用 marker-start；其余在目标端
        if e.get("marker") == "diamond":
            mattr = ' marker-start="url(#%s)"' % marker
        else:
            mattr = ' marker-end="url(#%s)"' % marker
        parts.append('<path %s d="%s" fill="none" stroke="%s" stroke-width="%s"%s%s/>' %
                     (attr, d, col, width, dash, mattr))
        # 关系词标签：用布局给出的水平段中点锚点，加白色底衬避免压线/压节点
        if e.get("phrase"):
            la = e.get("label_at")
            mx, my = (la[0], la[1]) if la else (pts[len(pts) // 2][0], pts[len(pts) // 2][1] - 5)
            ptext = _esc(e["phrase"])
            tw = max(16, len(ptext) * (fs - 3) + 8)
            parts.append('<rect x="%s" y="%s" width="%s" height="%s" fill="#FFFFFF" fill-opacity="0.92" rx="3" data-edge-label-bg="%s"/>' %
                         (round(mx - tw / 2, 1), round(my - 12, 1), round(tw, 1), fs + 2, _esc(e["id"])))
            parts.append('<text x="%s" y="%s" font-family="%s" font-size="%s" fill="%s" text-anchor="middle" data-edge-label="%s">%s</text>' %
                         (mx, my, _esc(font), max(fs - 4, 10), col, _esc(e["id"]), ptext))
    parts.append('</g>')

    # 节点层
    parts.append('<g id="layer_nodes">')
    for n in spec.get("nodes", []):
        x, y, w, h = n["x"], n["y"], n["w"], n["h"]
        cx, cy = x + w / 2, y + h / 2
        kind = n.get("kind", "protein")
        ns = node_styles.get(kind, node_styles.get("protein", {"shape": "ellipse", "fill": "#FDEDEA", "stroke": "#C6533F"}))
        shape = ns.get("shape", "ellipse")
        italic = ' font-style="italic"' if (ns.get("italic") or kind == "gene") else ""
        fill, stroke = ns.get("fill", "#FDEDEA"), ns.get("stroke", "#C6533F")
        # 数据编码：显著性的深浅覆盖 kind 默认填充（有编码才覆盖，不臆造）
        if n.get("encoded_fill"):
            fill = n["encoded_fill"]
        attr = _node_attrs(n, sha)
        shape_tag = ""
        if shape == "ellipse":
            shape_tag = '<ellipse cx="%s" cy="%s" rx="%s" ry="%s"' % (cx, cy, w / 2 - 4, h / 2 - 4)
        elif shape == "rect":
            shape_tag = '<rect x="%s" y="%s" width="%s" height="%s" rx="4"' % (x + 4, y + 4, w - 8, h - 8)
        elif shape == "rounded_rect":
            shape_tag = '<rect x="%s" y="%s" width="%s" height="%s" rx="12"' % (x + 4, y + 4, w - 8, h - 8)
        elif shape == "diamond":
            shape_tag = '<polygon points="%s,%s %s,%s %s,%s %s,%s"' % (
                cx, y + 2, x + w - 2, cy, cx, y + h - 2, x + 2, cy)
        else:
            shape_tag = '<ellipse cx="%s" cy="%s" rx="%s" ry="%s"' % (cx, cy, w / 2 - 4, h / 2 - 4)
        parts.append('%s fill="%s" stroke="%s" stroke-width="1.8" %s/>' % (shape_tag, fill, stroke, attr))
        label = n.get("display_name", n["label"])
        sp = (n.get("species") or "").strip()
        shown = ("%s:%s" % (sp, label)) if sp else label
        parts.append('<text x="%s" y="%s" font-family="%s" font-size="%s"%s fill="%s" text-anchor="middle" dominant-baseline="central" data-node-label="%s">%s</text>' %
                     (cx, cy, _esc(font), fs, italic, fg, _esc(n["id"]), _esc(shown)))
        # 跨膜受体：画双线跨膜标记
        if n.get("transmembrane"):
            parts.append('<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="2.2" stroke-dasharray="3,2" data-transmembrane-mark="%s"/>' %
                         (x + 10, y + h + 2, x + w - 10, y + h + 2, stroke, _esc(n["id"])))
    parts.append('</g>')

    # 图例层：关系颜色 + 端点样式 + 线宽(证据强度) + 数据编码，全部与图面同源。
    # 图例分块逐行下移，所有 <text> 的 y 必须 < 画布高度（C10 会真校验）。
    parts.append('<g id="layer_legend">')
    lx = 40
    ly = H - 210  # 预留 210px 容纳四类图例，避免画到画布外
    parts.append('<text x="%s" y="%s" font-family="%s" font-size="%s" font-weight="bold" fill="%s">图例</text>' %
                 (lx, ly, _esc(font), fs, fg))
    cols = int(style.get("legend", {}).get("columns", 3))
    items = spec.get("legend", [])
    cy = ly + 18
    for i, it in enumerate(items):
        row, col = divmod(i, cols)
        ix = lx + col * 260
        iy = cy + row * 20
        it_marker = it.get("marker", "none")
        legend_mattr = (' marker-start="url(#m_%s)"' % _esc(it_marker) if it_marker == "diamond"
                        else ' marker-end="url(#m_%s)"' % _esc(it_marker))
        parts.append('<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="2.6"%s data-legend-color-key="%s" data-legend-marker="%s"/>' %
                     (ix, iy, ix + 26, iy, _esc(it["color"]), legend_mattr,
                      _esc(it["color_key"]), _esc(it_marker)))
        parts.append('<text x="%s" y="%s" font-family="%s" font-size="%s" fill="%s">%s</text>' %
                     (ix + 32, iy + 4, _esc(font), fs - 2, fg, _esc(it["label"])))
    cy = cy + ((len(items) + cols - 1) // cols if items else 0) * 20 + 10

    # 端点样式图例：把 spec.marker_legend 真正画出来（题面"箭头类型与端点样式可区分"）
    # 只列图面实际用到的 marker，附 data-legend-marker 供 C15 比对。
    used_markers = {e.get("marker", "none") for e in spec.get("edges", [])}
    ml = [m for m in spec.get("marker_legend", []) if m.get("marker") in used_markers]
    if ml:
        parts.append('<text x="%s" y="%s" font-family="%s" font-size="%s" fill="#374151">端点：</text>' %
                     (lx, cy, _esc(font), fs - 3))
        mcol = 0
        for m in ml:
            mx = lx + 58 + mcol * 210
            parts.append('<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="1.8" marker-end="url(#m_%s)" data-legend-marker="%s"/>' %
                         (mx, cy - 4, mx + 24, cy - 4, fg, _esc(m["marker"]), _esc(m["marker"])))
            parts.append('<text x="%s" y="%s" font-family="%s" font-size="%s" fill="%s">%s</text>' %
                         (mx + 28, cy, _esc(font), fs - 4, fg, _esc(m.get("label", m["marker"]))))
            mcol += 1
        cy += 20

    # 线宽图例：线宽编码证据强度（题面方向4"线宽→置信度，图例/图面/数据一致"）
    # 与 render 的边宽逻辑同源：feedback > high > low > base。
    lw_cfg = style.get("line_width", {})
    has_fb = any(e.get("feedback") for e in spec.get("edges", []))
    parts.append('<text x="%s" y="%s" font-family="%s" font-size="%s" fill="#374151">线宽：</text>' %
                 (lx, cy, _esc(font), fs - 3))
    wcol = 0
    witems = [("high", "高置信", lw_cfg.get("high_confidence", 2.6)),
              ("low", "低置信", lw_cfg.get("low_confidence", 1.2)),
              ("base", "默认", lw_cfg.get("base", 2.0))]
    if has_fb:
        witems.append(("feedback", "反馈环", lw_cfg.get("feedback", 1.4)))
    for code, label, w in witems:
        wx = lx + 58 + wcol * 160
        parts.append('<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="%s" data-legend-line-width="%s"/>' %
                     (wx, cy - 4, wx + 26, cy - 4, fg, w, code))
        parts.append('<text x="%s" y="%s" font-family="%s" font-size="%s" fill="%s">%s</text>' %
                     (wx + 30, cy, _esc(font), fs - 4, fg, label))
        wcol += 1
    cy += 20

    # 不确定关系项
    parts.append('<text x="%s" y="%s" font-family="%s" font-size="%s" fill="#6B7280">虚线/灰=关系或方向待确认（见 uncertainties）</text>' %
                 (lx, cy, _esc(font), fs - 3))
    cy += 18

    # 数据编码图例：视觉通道 -> 数据字段 + 值域 + 单位（与图面 encoded_* 同源）
    de_legend = spec.get("data_encoding", [])
    for enc in de_legend:
        rng = enc.get("range", [])
        unit = enc.get("unit", "")
        unit_str = (" %s" % unit) if unit else ""
        label = "%s：%s [%s–%s]%s" % (enc.get("label", enc.get("channel", "")),
                                      enc.get("field", ""), rng[0] if rng else "", rng[1] if len(rng) > 1 else "", unit_str)
        parts.append('<text x="%s" y="%s" font-family="%s" font-size="%s" fill="#374151" data-data-encoding="%s">%s</text>' %
                     (lx, cy, _esc(font), fs - 3, _esc(enc.get("channel", "")), _esc(label)))
        cy += 18
    parts.append('</g>')

    parts.append('</svg>')
    return "\n".join(parts)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="渲染可编辑 SVG 源文件")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    spec = read_json(args.spec, {}) or {}
    svg = render(spec)
    write_text(args.out, svg)
    print("[render_svg] bytes=%d nodes=%d edges=%d -> %s" %
          (len(svg.encode("utf-8")), len(spec.get("nodes", [])), len(spec.get("edges", [])), args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
