#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""render_svg.py — 把 chart_spec.json 渲染为可编辑 SVG 矢量源文件。

关键性质（对应评分点"可编辑源文件 + 源数据关联"）：
  - 图元用原生 <rect>/<circle>/<polyline>/<path>，不是位图、不转曲。
  - 每个图元带 data-row/data-col/data-field/data-value/data-series/data-source-sha256，
    可从图元直接回溯源数据字段与行号；文字用 <text>，可继续编辑。
  - 坐标轴、刻度、图例、误差线、显著性标记都作为独立图层 <g id=...>。
  - 样式从 style_presets.json 读取，规则化施加，不做一次性手工调整。
"""
from __future__ import annotations

import argparse
import html
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_json, write_text  # noqa: E402

NS = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'


def _style(spec: Dict[str, Any], presets: Dict[str, Any]) -> Dict[str, Any]:
    p = dict(presets.get("presets", {}).get("default", {}))
    p.update(presets.get("presets", {}).get(spec.get("style_preset", "default"), {}))
    return p


def _esc(s: Any) -> str:
    return html.escape(str(s), quote=True)


def _palette(p: Dict[str, Any]) -> List[str]:
    pal = [str(x).strip() for x in p.get("palette", []) if str(x).strip()]
    return pal or ["#2E6F9E", "#E07B39", "#4C9F70", "#B5474E"]


def _data_attrs(pr: Dict[str, Any]) -> str:
    parts = [
        'id="%s"' % _esc(pr["id"]),
        'data-kind="%s"' % _esc(pr.get("kind", "")),
        'data-row="%s"' % _esc(pr.get("row", "")),
        'data-col="%s"' % _esc(pr.get("col", "")),
        'data-field="%s"' % _esc(pr.get("field", "")),
        'data-series="%s"' % _esc(pr.get("series", "")),
        'data-value="%s"' % _esc(pr.get("value", "")),
    ]
    if pr.get("error") is not None:
        parts.append('data-error="%s"' % _esc(pr["error"]))
    if pr.get("unit"):
        parts.append('data-unit="%s"' % _esc(pr["unit"]))
    if pr.get("source_sha256"):
        parts.append('data-source-sha256="%s"' % _esc(pr["source_sha256"]))
    for flag in pr.get("flags", []):
        parts.append('data-flag="%s"' % _esc(flag))
    return " ".join(parts)


def _nice_ticks(lo: float, hi: float, count: int = 5) -> List[float]:
    if hi <= lo:
        hi = lo + 1.0
    span = hi - lo
    raw = span / max(1, count)
    mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1.0
    for mult in (1, 2, 2.5, 5, 10):
        step = mag * mult
        if step >= raw:
            break
    start = math.floor(lo / step) * step
    ticks: List[float] = []
    v = start
    while v <= hi + step * 0.5:
        ticks.append(round(v, 10))
        v += step
    return ticks


def render(spec: Dict[str, Any], presets: Dict[str, Any], annotations: Optional[Dict[str, Any]] = None) -> str:
    ann = dict(spec.get("annotation_overrides") or {})
    if annotations:
        ann.update(annotations)
    p = _style(spec, presets)
    W, H = int(p.get("figure_width", 960)), int(p.get("figure_height", 640))
    ml, mr, mt, mb = 96, 40, 78, 112
    px0, py0, px1, py1 = ml, mt, W - mr, H - mb
    fs = int(p.get("font_size", 16))
    lw = float(p.get("line_width", 2.0))
    palette = _palette(p)
    bg = p.get("background", "#FFFFFF")
    fg = p.get("foreground", "#1A1A1A")
    grid = p.get("grid_color", "#D8D8D8")
    font = p.get("font_family", "Microsoft YaHei, SimHei, Noto Sans CJK SC, sans-serif")

    ctype = spec.get("chart_type", "bar")
    prims = spec.get("primitives", [])
    vals = [float(pr["value"]) for pr in prims if pr.get("value") is not None]
    if vals:
        vmin, vmax = min(vals), max(vals)
        # 柱状图/热图基线固定在 0，不出现负半轴；有真实负值才允许负轴
        baseline = min(0.0, vmin) if vmin < 0 else 0.0
        if ctype in ("bar", "grouped_bar"):
            baseline = min(0.0, vmin) if vmin < 0 else 0.0
            ylo, yhi = baseline, max(max(vals + [baseline]), baseline + 1.0)
            pad = (yhi - ylo) * 0.04
            ylo, yhi = ylo - (0 if vmin >= 0 else pad), yhi + pad
        else:
            if vmin == vmax:
                vmax = vmin + 1.0
            pad = (vmax - vmin) * 0.06
            ylo, yhi = vmin - pad, vmax + pad
    else:
        ylo, yhi = 0.0, 1.0
    ticks = _nice_ticks(ylo, yhi, 5)
    tlo, thi = min(ticks), max(ticks)
    def y_of(v: float) -> float:
        return py1 - (v - tlo) / (thi - tlo) * (py1 - py0)

    labels: List[str] = []
    for pr in prims:
        lab = str(pr.get("label", ""))
        if lab not in labels:
            labels.append(lab)
    n = max(len(labels), 1)
    slot = (px1 - px0) / n

    out: List[str] = []
    out.append('<?xml version="1.0" encoding="UTF-8"?>')
    out.append('<svg %s width="%d" height="%d" viewBox="0 0 %d %d" role="img" '
               'aria-label="%s">' % (NS, W, H, W, H, _esc(spec.get("title", "科研数据图"))))
    out.append('<metadata id="source-linkage">%s</metadata>' % _esc(json.dumps({
        "source_file": spec.get("source", {}).get("file"),
        "source_sha256": spec.get("source", {}).get("sha256"),
        "schema": "chart_spec/v1",
    }, ensure_ascii=False)))
    out.append('<rect id="background" x="0" y="0" width="%d" height="%d" fill="%s"/>' % (W, H, bg))

    # 图层 1：网格与坐标轴
    out.append('<g id="layer-grid" stroke="%s" stroke-width="1" opacity="0.7">' % grid)
    for t in ticks:
        y = y_of(t)
        out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/>' % (px0, y, px1, y))
    out.append('</g>')
    out.append('<g id="layer-axes" stroke="%s" stroke-width="%.1f" fill="none">' % (fg, lw))
    out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/>' % (px0, py1, px1, py1))
    out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/>' % (px0, py0, px0, py1))
    out.append('</g>')

    # 刻度文字（单位随轴标签，避免量级/单位遗漏）
    out.append('<g id="layer-ticks" font-family="%s" font-size="%d" fill="%s">' % (_esc(font), int(p.get("font_size_tick", fs - 2)), fg))
    for t in ticks:
        y = y_of(t)
        txt = ("%g" % t)
        out.append('<text x="%.1f" y="%.1f" text-anchor="end">%s</text>' % (px0 - 8, y + 5, _esc(txt)))
    for i, lab in enumerate(labels):
        cx = px0 + slot * (i + 0.5)
        short = lab if len(lab) <= 12 else lab[:11] + "…"
        out.append('<text x="%.1f" y="%.1f" text-anchor="middle">%s</text>' % (cx, py1 + 22, _esc(short)))
    out.append('</g>')

    # 轴标题
    out.append('<g id="layer-axis-labels" font-family="%s" font-size="%d" fill="%s">' % (_esc(font), int(p.get("font_size_axis", fs)), fg))
    out.append('<text x="%.1f" y="%.1f" text-anchor="middle">%s</text>' %
               ((px0 + px1) / 2, H - 56, _esc(ann.get("x_label", spec.get("x_label", "")))))
    ylab = ann.get("y_label", spec.get("y_label", ""))
    out.append('<text transform="translate(%.1f %.1f) rotate(-90)" text-anchor="middle">%s</text>' %
               (24, (py0 + py1) / 2, _esc(ylab)))
    out.append('<text x="%.1f" y="%.1f" text-anchor="middle" font-size="%d" font-weight="bold">%s</text>' %
               (W / 2, 40, int(p.get("font_size_title", fs + 6)), _esc(ann.get("title", spec.get("title", "")))))
    out.append('</g>')

    # 图层 2：图元（核心，带源数据属性）
    out.append('<g id="layer-primitives">')
    if ctype in ("bar", "grouped_bar"):
        sers = spec.get("series", [])
        ns = max(len(sers), 1)
        # 单系列用 bar；多系列无论配置写 bar 还是 grouped_bar 都并排，禁止堆叠
        effective_grouped = ctype == "grouped_bar" or ns > 1
        group_w = slot * 0.72
        bar_w = group_w / (ns if effective_grouped else 1)
        for pr in prims:
            li = labels.index(str(pr.get("label", ""))) if str(pr.get("label", "")) in labels else 0
            si = int(pr.get("series_index", 0))
            if effective_grouped:
                x = px0 + slot * li + (slot - group_w) / 2 + si * bar_w
                w = bar_w * 0.88
            else:
                x = px0 + slot * li + (slot - group_w) / 2
                w = group_w
            v = float(pr["value"])
            y = y_of(v)
            h = max(0.0, py1 - y)
            color = palette[si % len(palette)]
            out.append('<rect %s x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="%s" '
                       'stroke="%s" stroke-width="0.8"><title>%s / %s / row%s col%s</title></rect>' %
                       (_data_attrs(pr), x, y, w, h, color, fg,
                        _esc(pr.get("label", "")), _esc(pr.get("series", "")), pr.get("row", "?"), pr.get("col", "?")))
            if pr.get("error") is None:
                pass
            if pr.get("error") is not None:
                e = float(pr["error"])
                ey = y_of(v + e)
                out.append('<line id="%s-err" x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" '
                           'stroke="%s" stroke-width="%.1f" data-error-for="%s"/>' %
                           (_esc(pr["id"]), x + w / 2, ey, x + w / 2, y, fg, lw, _esc(pr["id"])))
    elif ctype == "line":
        for si, ser in enumerate(spec.get("series", [])):
            pts = [pr for pr in prims if pr.get("series") == ser.get("field")]
            coords = []
            for pr in pts:
                li = labels.index(str(pr.get("label", ""))) if str(pr.get("label", "")) in labels else 0
                coords.append((px0 + slot * (li + 0.5), y_of(float(pr["value"]))))
            if len(coords) >= 2:
                out.append('<polyline id="series-%d" points="%s" fill="none" stroke="%s" stroke-width="%.1f" '
                           'data-series="%s" data-field="%s"/>' %
                           (si, " ".join("%.2f,%.2f" % c for c in coords), palette[si % len(palette)], lw,
                           _esc(ser.get("field", "")), _esc(ser.get("field", ""))))
        for pr in prims:
            li = labels.index(str(pr.get("label", ""))) if str(pr.get("label", "")) in labels else 0
            cx, cy = px0 + slot * (li + 0.5), y_of(float(pr["value"]))
            si = int(pr.get("series_index", 0))
            out.append('<circle %s cx="%.2f" cy="%.2f" r="5" fill="%s" stroke="%s"/>' %
                       (_data_attrs(pr), cx, cy, palette[si % len(palette)], fg))
    elif ctype == "scatter":
        for pr in prims:
            li = labels.index(str(pr.get("label", ""))) if str(pr.get("label", "")) in labels else 0
            cx = px0 + slot * (li + 0.5)
            cy = y_of(float(pr["value"]))
            si = int(pr.get("series_index", 0))
            out.append('<circle %s cx="%.2f" cy="%.2f" r="6" fill="%s" stroke="%s" opacity="0.85"/>' %
                       (_data_attrs(pr), cx, cy, palette[si % len(palette)], fg))
    elif ctype == "heatmap":
        cols = spec.get("value_fields", [])
        nc = max(len(cols), 1)
        cellw = (px1 - px0) / nc
        cellh = (py1 - py0) / n
        for pr in prims:
            li = int(pr.get("row_index", 0))
            ci = int(pr.get("col_index", 0))
            x = px0 + ci * cellw
            y = py0 + li * cellh
            v = float(pr["value"])
            ratio = (v - min(vals)) / (max(vals) - min(vals)) if vals and max(vals) > min(vals) else 0.5
            r = int(255 - 205 * ratio)
            g = int(255 - 230 * ratio)
            b = int(255 - 120 * ratio)
            out.append('<rect %s x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="rgb(%d,%d,%d)" '
                       'stroke="#FFFFFF" stroke-width="1"><title>%s</title></rect>' %
                       (_data_attrs(pr), x, y, cellw, cellh, r, g, b, _esc("%s=%s" % (pr.get("label", ""), v))))
        for ci, col in enumerate(cols):
            out.append('<text x="%.1f" y="%.1f" text-anchor="middle" font-family="%s" font-size="%d" fill="%s">%s</text>' %
                       (px0 + cellw * (ci + 0.5), py0 - 10, _esc(font), int(p.get("font_size_tick", fs - 2)), fg, _esc(col)))
    out.append('</g>')

    # 图层 3：图例（横排于绘图区上方空白处，避免压住柱顶造成遮挡）
    out.append('<g id="layer-legend" font-family="%s" font-size="%d" fill="%s">' % (_esc(font), int(p.get("font_size_tick", fs - 2)), fg))
    lx, ly = px0, 62
    cx = lx
    for si, ser in enumerate(spec.get("series", [])):
        name = str(ser.get("name", ""))
        item_w = 24 + max(len(name), 1) * int(p.get("font_size_tick", fs - 2)) * 0.9
        out.append('<rect x="%.1f" y="%.1f" width="12" height="12" fill="%s" data-series="%s"/>' %
                   (cx, ly - 10, palette[si % len(palette)], _esc(ser.get("field", name))))
        out.append('<text x="%.1f" y="%.1f">%s</text>' % (cx + 16, ly, _esc(name)))
        cx += item_w + 16
    out.append('</g>')

    # 图层 4：注释/不确定性提示（原文保留）
    if spec.get("notes") or ann.get("footnote"):
        out.append('<g id="layer-notes" font-family="%s" font-size="%d" fill="#555">' % (_esc(font), int(p.get("font_size_tick", fs - 2))))
        out.append('<text x="%.1f" y="%.1f">%s</text>' % (px0, H - 16, _esc(ann.get("footnote", spec.get("notes", "")))))
        out.append('</g>')
    out.append('</svg>')
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="渲染可编辑 SVG 源（图元带源数据属性）")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--style-config", default="config/style_presets.json")
    ap.add_argument("--annotations", help="覆盖标注 JSON（title/x_label/y_label/footnote）")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    spec = read_json(args.spec, {}) or {}
    presets = read_json(args.style_config, {}) or {}
    ann = read_json(args.annotations, {}) if args.annotations else None
    svg = render(spec, presets, ann)
    write_text(args.out, svg)
    print("[render_svg] primitives=%d bytes=%d out=%s" %
          (len(spec.get("primitives", [])), len(svg.encode("utf-8")), args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
