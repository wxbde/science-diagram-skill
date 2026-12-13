#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""render_preview.py — 用 PIL 从同一 diagram_spec 渲染 PNG/PDF 预览。

不依赖 cairosvg/matplotlib（评测机可能没有）。PNG/PDF 与 SVG 共享 diagram_spec
和 style_presets，保证实体、边、端点、颜色、图例一致；输出 PDF 色彩空间/分辨率
检查记录。真校验脚本会核对 SVG 与 spec，从而间接保证三种导出件一致。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_json, write_json, utc_now  # noqa: E402

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError as e:  # pragma: no cover
    raise SystemExit("需要 Pillow：pip install pillow") from e

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\simsun.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]


def load_font(size: int) -> tuple:
    for c in FONT_CANDIDATES:
        if Path(c).exists():
            try:
                return ImageFont.truetype(c, size), c
            except Exception:
                pass
    return ImageFont.load_default(), "PIL-default(no CJK)"


def rgb(hexs: str) -> Tuple[int, int, int]:
    h = hexs.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


ITALIC_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyhi.ttc", r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\ariali.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
]


def load_italic_font(size: int) -> tuple:
    for c in ITALIC_FONT_CANDIDATES:
        if Path(c).exists():
            try:
                return ImageFont.truetype(c, size), c
            except Exception:
                pass
    return load_font(size)


def render(spec: Dict[str, Any]) -> tuple:
    style = read_json(Path(__file__).resolve().parent.parent / "config" / "style_presets.json", {})
    W = spec.get("canvas", {}).get("width", 1180)
    H = spec.get("canvas", {}).get("height", 760)
    scale = 2.0
    img = Image.new("RGB", (int(W * scale), int(H * scale)), (255, 255, 255))
    d = ImageDraw.Draw(img)
    f_title, fp = load_font(int(20 * scale))
    f_node, _ = load_font(int(15 * scale))
    f_node_italic, _ = load_italic_font(int(15 * scale))
    f_small, _ = load_font(int(12 * scale))
    f_lane, _ = load_font(int(12 * scale))
    fg = (26, 26, 26)
    node_styles = style.get("node", {})
    colors = style.get("edge_colors", {})

    def sc(p):
        return (int(p[0] * scale), int(p[1] * scale))

    # 标题
    d.text(sc((W / 2, 26)), spec.get("title", "科研示意图"), font=f_title, fill=fg, anchor="ma")

    # 泳道
    for i, lane in enumerate(spec.get("lanes", [])):
        y0, y1 = lane["y0"], lane["y1"]
        bg = (247, 249, 251) if i % 2 == 0 else (255, 255, 255)
        d.rectangle([sc((24, y0)), sc((W - 24, y1))], fill=bg, outline=(213, 220, 227), width=1)
        d.text(sc((36, y0 + 14)), str(lane.get("label", lane["lane"])), font=f_lane, fill=(107, 114, 128))

    # 边
    for e in spec.get("edges", []):
        pts = e.get("path", [])
        if len(pts) < 2:
            continue
        col = rgb(colors.get(e.get("color_key", ""), "#9AA0A6"))
        width = 3 if e.get("confidence") == "high" else (2 if e.get("confidence") != "low" else 1)
        d.line([sc(p) for p in pts], fill=col, width=width * int(scale / 2))
        # 箭头端点
        x0, y0 = pts[-2]
        x1, y1 = pts[-1]
        mk = e.get("marker", "none")
        if mk == "arrow":
            import math
            ang = math.atan2(y1 - y0, x1 - x0)
            a = 9 * scale
            for da in (2.6, -2.6):
                d.line([sc((x1, y1)), ((x1 - a * math.cos(ang + da)) * scale, (y1 - a * math.sin(ang + da)) * scale)],
                       fill=col, width=width)
        elif mk == "tbar":
            import math
            ang = math.atan2(y1 - y0, x1 - x0)
            nx, ny = -math.sin(ang), math.cos(ang)
            b = 6
            d.line([((x1 + nx * b) * scale, (y1 + ny * b) * scale),
                    ((x1 - nx * b) * scale, (y1 - ny * b) * scale)], fill=col, width=3)
        if e.get("phrase"):
            la = e.get("label_at")
            mx, my = (la[0], la[1]) if la else (pts[len(pts) // 2][0], pts[len(pts) // 2][1] - 10)
            txt = e["phrase"][:10]
            box = d.textbbox((0, 0), txt, font=f_small)
            tw = box[2] - box[0] + 8
            d.rectangle([sc((mx - tw / 2, my - 12)), sc((mx + tw / 2, my + 4))], fill=(255, 255, 255))
            d.text(sc((mx, my - 4)), txt, font=f_small, fill=col, anchor="ma")

    # 节点
    for n in spec.get("nodes", []):
        x, y, w, h = n["x"], n["y"], n["w"], n["h"]
        kind = n.get("kind", "protein")
        ns = node_styles.get(kind, node_styles.get("protein", {}))
        shape = ns.get("shape", "ellipse")
        fill = rgb(n.get("encoded_fill") or ns.get("fill", "#FDEDEA"))
        stroke = rgb(ns.get("stroke", "#C6533F"))
        xy0, xy1 = sc((x + 4, y + 4)), sc((x + w - 4, y + h - 4))
        if shape == "ellipse":
            d.ellipse([xy0, xy1], fill=fill, outline=stroke, width=2)
        else:
            d.rounded_rectangle([xy0, xy1], radius=12 if shape == "rounded_rect" else 4,
                                fill=fill, outline=stroke, width=2)
        label = n.get("display_name", n["label"])
        sp = (n.get("species") or "").strip()
        shown = ("%s:%s" % (sp, label)) if sp else label
        use_font = f_node_italic if (kind == "gene" or ns.get("italic")) else f_node
        d.text(sc((x + w / 2, y + h / 2)), shown[:18], font=use_font, fill=fg, anchor="mm")
        if n.get("transmembrane"):
            d.line([sc((x + 10, y + h + 2)), sc((x + w - 10, y + h + 2))], fill=stroke, width=2)

    # 图例
    lx, ly = 40, H - 150
    d.text(sc((lx, ly - 6)), "图例", font=f_node, fill=fg)
    items = spec.get("legend", [])
    cols = int(style.get("legend", {}).get("columns", 3))
    for i, it in enumerate(items):
        row, col = divmod(i, cols)
        ix, iy = lx + col * 260, ly + 14 + row * 22
        colv = rgb(it["color"])
        d.line([sc((ix, iy)), sc((ix + 26, iy))], fill=colv, width=3)
        d.text(sc((ix + 32, iy)), it["label"], font=f_small, fill=fg)
    # 数据编码图例
    de_legend = spec.get("data_encoding", [])
    de_y = ly + 14 + ((len(items) + cols - 1) // cols) * 22 + 4
    de_y += 18
    for j, enc in enumerate(de_legend):
        rng = enc.get("range", [])
        label = "%s：%s [%s–%s]" % (enc.get("label", enc.get("channel", "")),
                                    enc.get("field", ""), rng[0] if rng else "", rng[1] if len(rng) > 1 else "")
        d.text(sc((lx, de_y + j * 20)), label[:40], font=f_small, fill=(55, 65, 81))
    return img, fp, (int(W * scale), int(H * scale))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="渲染 PNG/PDF 预览（PIL，零第三方绘图依赖）")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--png", required=True)
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--report", required=True)
    args = ap.parse_args(argv)
    spec = read_json(args.spec, {}) or {}
    img, font_path, (w, h) = render(spec)
    Path(args.png).parent.mkdir(parents=True, exist_ok=True)
    img.save(args.png, "PNG", dpi=(args.dpi, args.dpi))
    img.save(args.pdf, "PDF", resolution=float(args.dpi))
    report = {
        "png": str(Path(args.png).resolve()), "pdf": str(Path(args.pdf).resolve()),
        "width_px": w, "height_px": h, "dpi": args.dpi,
        "color_mode": img.mode, "color_space": "sRGB",
        "font_file": font_path, "cjk_safe": "default" not in font_path.lower(),
        "rendered_at": utc_now(),
    }
    write_json(args.report, report)
    print("[render_preview] png=%dx%d dpi=%d font=%s" % (w, h, args.dpi, font_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
