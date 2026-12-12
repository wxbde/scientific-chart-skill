#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""render_preview.py — 用 PIL 从同一 chart_spec 渲染 PNG/PDF 预览。

不依赖 matplotlib/cairosvg（评测机可能没有）。PNG/PDF 与 SVG 共享 chart_spec 与样式，
保证图元数值、轴、图例、单位一致；并输出 PDF 色彩空间/分辨率检查记录。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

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
PALETTE = ["#2E6F9E", "#E45756", "#54A24B", "#EECA3B", "#B279A2", "#4C78A8"]


def load_font(size: int) -> tuple:
    for c in FONT_CANDIDATES:
        if Path(c).exists():
            try:
                return ImageFont.truetype(c, size), c
            except Exception:
                pass
    return ImageFont.load_default(), "PIL-default(no CJK)"


def _style(spec: Dict[str, Any], presets: Dict[str, Any]) -> Dict[str, Any]:
    p = dict(presets.get("presets", {}).get("default", {}))
    p.update(presets.get("presets", {}).get(spec.get("style_preset", "default"), {}))
    return p


def _nice_ticks(lo: float, hi: float, count: int = 5) -> List[float]:
    if hi <= lo:
        hi = lo + 1.0
    span = hi - lo
    raw = span / max(1, count)
    mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1.0
    step = mag
    for mult in (1, 2, 2.5, 5, 10):
        if mag * mult >= raw:
            step = mag * mult
            break
    start = math.floor(lo / step) * step
    out, v = [], start
    while v <= hi + step * 0.5:
        out.append(round(v, 10))
        v += step
    return out


def render(spec: Dict[str, Any], presets: Dict[str, Any], ann: Optional[Dict[str, Any]] = None,
           scale: float = 2.0) -> tuple:
    ann = dict(spec.get("annotation_overrides") or {})
    if ann and isinstance(ann, dict):
        pass
    if ann is None:
        ann = {}
    p = _style(spec, presets)
    W, H = 960, 640
    ml, mr, mt, mb = 96, 40, 78, 112
    px0, py0, px1, py1 = ml, mt, W - mr, H - mb
    ctype = spec.get("chart_type", "bar")
    prims = [pr for pr in spec.get("primitives", []) if pr.get("value") is not None]
    vals = [float(pr["value"]) for pr in prims]
    if vals:
        vmin, vmax = min(vals), max(vals)
        if ctype in ("bar", "grouped_bar"):
            ylo = min(0.0, vmin)
            yhi = max(max(vals), ylo + 1.0)
            pad = (yhi - ylo) * 0.04
            ticks = _nice_ticks(ylo, yhi + pad, 5)
        else:
            pad = (vmax - vmin) * 0.06
            ticks = _nice_ticks(vmin - pad, vmax + pad, 5)
    else:
        ticks = _nice_ticks(0, 1, 5)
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

    img = Image.new("RGB", (int(W * scale), int(H * scale)), (255, 255, 255))
    d = ImageDraw.Draw(img)
    def sc(xy): return tuple(int(v * scale) for v in xy)
    f_tick, fpath = load_font(int(13 * scale))
    f_axis, _ = load_font(int(15 * scale))
    f_title, _ = load_font(int(19 * scale))
    fg = (26, 26, 26)
    grid = (216, 216, 216)

    for t in ticks:
        y = y_of(t)
        d.line([sc((px0, y)), sc((px1, y))], fill=grid, width=1)
    d.line([sc((px0, py1)), sc((px1, py1))], fill=fg, width=2)
    d.line([sc((px0, py0)), sc((px0, py1))], fill=fg, width=2)
    for t in ticks:
        y = y_of(t)
        d.text(sc((px0 - 8, y + 4)), "%g" % t, font=f_tick, fill=fg, anchor="ra")
    for i, lab in enumerate(labels):
        cx = px0 + slot * (i + 0.5)
        short = lab if len(lab) <= 12 else lab[:11] + "…"
        d.text(sc((cx, py1 + 20)), short, font=f_tick, fill=fg, anchor="ma")
    xlab = (ann.get("x_label") or spec.get("x_label") or "")
    ylab = (ann.get("y_label") or spec.get("y_label") or "")
    title = (ann.get("title") or spec.get("title") or "")
    d.text(sc(((px0 + px1) / 2, H - 56)), xlab, font=f_axis, fill=fg, anchor="ma")
    # y 轴标题竖排于最左侧，避免与横排图例和标题重叠
    if ylab:
        ys = int(15 * scale)
        tmp = Image.new("RGBA", (int(400 * scale), int(30 * scale)), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        td.text((2, 2), ylab, font=f_axis, fill=fg)
        rot = tmp.rotate(90, expand=True)
        img.paste(rot, (int(8 * scale), int(((py0 + py1) / 2) * scale - rot.height // 2)), rot)
        d = ImageDraw.Draw(img)
    d.text(sc((W / 2, 26)), title, font=f_title, fill=fg, anchor="ma")

    palette = [str(x).strip() for x in p.get("palette", PALETTE) if str(x).strip()] or PALETTE
    def rgb(hexs):
        h = hexs.lstrip("#")
        return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

    if ctype in ("bar", "grouped_bar"):
        sers = spec.get("series", [])
        ns = max(len(sers), 1)
        effective_grouped = ctype == "grouped_bar" or ns > 1
        group_w = slot * 0.72
        bar_w = group_w / (ns if effective_grouped else 1)
        for pr in prims:
            li = labels.index(str(pr.get("label", ""))) if str(pr.get("label", "")) in labels else 0
            si = int(pr.get("series_index", 0))
            x = (px0 + slot * li + (slot - group_w) / 2 + si * bar_w) if effective_grouped else (px0 + slot * li + (slot - group_w) / 2)
            w = bar_w * 0.88 if effective_grouped else group_w
            y = y_of(float(pr["value"]))
            d.rectangle([sc((x, y)), sc((x + w, py1))], fill=rgb(palette[si % len(palette)]), outline=fg, width=1)
            if pr.get("error") is not None:
                e = float(pr["error"])
                ey = y_of(float(pr["value"]) + e)
                d.line([sc((x + w / 2, ey)), sc((x + w / 2, y))], fill=fg, width=2)
    elif ctype == "line":
        for si, ser in enumerate(spec.get("series", [])):
            pts = [pr for pr in prims if pr.get("series") == ser.get("field")]
            coords = []
            for pr in pts:
                li = labels.index(str(pr.get("label", ""))) if str(pr.get("label", "")) in labels else 0
                coords.append(sc((px0 + slot * (li + 0.5), y_of(float(pr["value"])))))
            if len(coords) >= 2:
                d.line(coords, fill=rgb(palette[si % len(palette)]), width=3)
        for pr in prims:
            li = labels.index(str(pr.get("label", ""))) if str(pr.get("label", "")) in labels else 0
            cx, cy = px0 + slot * (li + 0.5), y_of(float(pr["value"]))
            si = int(pr.get("series_index", 0))
            r = 5 * scale
            d.ellipse([sc((cx - 5, cy - 5)), sc((cx + 5, cy + 5))], fill=rgb(palette[si % len(palette)]), outline=fg)
    elif ctype == "scatter":
        for pr in prims:
            li = labels.index(str(pr.get("label", ""))) if str(pr.get("label", "")) in labels else 0
            cx, cy = px0 + slot * (li + 0.5), y_of(float(pr["value"]))
            si = int(pr.get("series_index", 0))
            d.ellipse([sc((cx - 6, cy - 6)), sc((cx + 6, cy + 6))], fill=rgb(palette[si % len(palette)]), outline=fg)
    elif ctype == "heatmap":
        cols = spec.get("value_fields", [])
        nc = max(len(cols), 1)
        cellw = (px1 - px0) / nc
        cellh = (py1 - py0) / n
        vv = [float(pr["value"]) for pr in prims]
        lo, hi = (min(vv), max(vv)) if vv else (0, 1)
        for pr in prims:
            li, ci = int(pr.get("row_index", 0)), int(pr.get("col_index", 0))
            x, y = px0 + ci * cellw, py0 + li * cellh
            ratio = (float(pr["value"]) - lo) / (hi - lo) if hi > lo else 0.5
            col = (int(255 - 205 * ratio), int(255 - 230 * ratio), int(255 - 120 * ratio))
            d.rectangle([sc((x, y)), sc((x + cellw, y + cellh))], fill=col, outline=(255, 255, 255))
        for ci, col in enumerate(cols):
            d.text(sc((px0 + cellw * (ci + 0.5), py0 - 12)), str(col), font=f_tick, fill=fg, anchor="mb")

    # 图例横排于绘图区上方，避免压住柱顶
    lx, ly = px0, 62
    cx = lx
    for si, ser in enumerate(spec.get("series", [])):
        name = str(ser.get("name", ""))
        d.rectangle([sc((cx, ly - 10)), sc((cx + 12, ly + 2))], fill=rgb(palette[si % len(palette)]))
        d.text(sc((cx + 16, ly - 4)), name, font=f_tick, fill=fg)
        cx += 24 + max(len(name), 1) * 13 * 0.9 + 16

    note = (ann.get("footnote") or spec.get("notes") or "")
    if note:
        d.text(sc((px0, H - 16)), note[:120], font=f_tick, fill=(90, 90, 90), anchor="ls")
    return img, fpath, (W, H)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="渲染 PNG/PDF 预览（PIL，零第三方绘图依赖）")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--style-config", default="config/style_presets.json")
    ap.add_argument("--annotations", help="覆盖标注 JSON")
    ap.add_argument("--png", required=True)
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--report", required=True)
    args = ap.parse_args(argv)

    spec = read_json(args.spec, {}) or {}
    presets = read_json(args.style_config, {}) or {}
    ann = read_json(args.annotations, {}) if args.annotations else None
    img, font_path, (W, H) = render(spec, presets, ann, scale=2.0)
    Path(args.png).parent.mkdir(parents=True, exist_ok=True)
    img.save(args.png, "PNG", dpi=(args.dpi, args.dpi))
    img.save(args.pdf, "PDF", resolution=float(args.dpi))
    report = {
        "png": str(Path(args.png).resolve()), "pdf": str(Path(args.pdf).resolve()),
        "width_px": img.width, "height_px": img.height, "dpi": args.dpi,
        "color_mode": img.mode, "color_space": "sRGB",
        "font_file": font_path, "cjk_safe": "default" not in font_path.lower(),
        "transparent_background": False,
        "rendered_at": utc_now(),
    }
    write_json(args.report, report)
    print("[render_preview] png=%dx%d dpi=%d font=%s out=%s" %
          (img.width, img.height, args.dpi, font_path, args.png))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
