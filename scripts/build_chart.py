#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_chart.py — 从 dataset.json + 图型配置生成 chart_spec.json（图元→源数据映射的单一事实源）。

chart_spec.json 中每个图元 (primitive) 都记录：
  kind, series, label, value, row, col, field, source_sha256 —— 可从图元回溯源字段/行号。
支持图型：bar / grouped_bar / line / scatter / heatmap / boxplot。
只建立映射与几何，不渲染；渲染由 render_svg.py / render_preview.py 消费同一 spec。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_json, sha256_file, write_json, utc_now  # noqa: E402
from read_source import UNIT_RE  # noqa: E402


def _pick_numeric_columns(ds: Dict[str, Any], explicit: Optional[List[str]]) -> List[str]:
    cols: List[str] = []
    if explicit:
        for c in explicit:
            if c in ds["columns"] or c in ds.get("units_infer", {}):
                cols.append(c)
            else:
                # 允许 1-based 列号
                try:
                    i = int(c) - 1
                    if 0 <= i < len(ds["columns"]):
                        cols.append(ds["columns"][i])
                except ValueError:
                    pass
        return cols
    # 自动：数值占比高的列
    for c in ds["columns"]:
        cells = [x for x in ds["cells"] if x["field"] == c]
        if not cells:
            continue
        ratio = sum(1 for x in cells if x["numeric"]) / len(cells)
        if ratio >= 0.6:
            cols.append(c)
    return cols


def _label_column(ds: Dict[str, Any], explicit: Optional[str], value_cols: List[str]) -> Optional[str]:
    if explicit:
        return explicit if explicit in ds["columns"] else None
    for c in ds["columns"]:
        if c in value_cols:
            continue
        cells = [x for x in ds["cells"] if x["field"] == c]
        if cells and sum(1 for x in cells if x["numeric"]) / len(cells) < 0.5:
            return c
    return None


def _cell_map(ds: Dict[str, Any]) -> Dict[Tuple[int, str], Dict[str, Any]]:
    return {(c["row"], c["field"]): c for c in ds["cells"]}


def build_spec(ds: Dict[str, Any], cfg: Dict[str, Any]) -> Dict[str, Any]:
    chart_type = str(cfg.get("chart_type") or "bar").lower()
    title = cfg.get("title") or "科研数据图"
    x_label = cfg.get("x_label") or ""
    y_label = cfg.get("y_label") or ""
    value_cols = _pick_numeric_columns(ds, cfg.get("value_columns"))
    label_col = _label_column(ds, cfg.get("label_column"), value_cols)
    err_col = cfg.get("error_column")
    cmap = _cell_map(ds)
    unit_map = ds.get("units_infer", {})
    src_sha = ds.get("source_sha256", "")

    # 数据行：以 label 列的非空格决定，否则按 value 列首列的行
    anchor_col = label_col or (value_cols[0] if value_cols else (ds["columns"][0] if ds["columns"] else None))
    rows = []
    seen = set()
    for c in ds["cells"]:
        if c["field"] == anchor_col and c["row"] not in seen:
            seen.add(c["row"])
            rows.append(c["row"])
    rows = sorted(rows)

    primitives: List[Dict[str, Any]] = []
    warnings: List[str] = list(ds.get("warnings", []))
    series: List[Dict[str, Any]] = []

    if not value_cols:
        warnings.append("未识别到数值列，图元为空；请显式指定 value_columns")
    if chart_type in ("bar", "grouped_bar", "line", "scatter", "boxplot"):
        for si, vc in enumerate(value_cols):
            series.append({
                "name": vc, "field": vc, "index": si,
                "color_index": si,
                "unit": unit_map.get(vc, ""),
                "error_field": err_col if err_col in ds["columns"] else None,
            })
            for ri, row in enumerate(rows):
                cell = cmap.get((row, vc))
                if not cell or cell["value"] is None:
                    warnings.append("图元缺失：row%d/%s 无有效数值，已跳过" % (row, vc))
                    continue
                err_cell = cmap.get((row, err_col)) if err_col else None
                label_cell = cmap.get((row, label_col)) if label_col else None
                if "negative_value" in cell["flags"]:
                    warnings.append("row%d/%s 为负值，柱状图基线需注意：%s" % (row, vc, cell["raw"]))
                primitives.append({
                    "id": "p_r%d_s%d" % (row, si),
                    "kind": chart_type,
                    "series": vc,
                    "series_index": si,
                    "label": (label_cell["raw"] if label_cell else "row%d" % row),
                    "value": cell["value"],
                    "error": (err_cell["value"] if err_cell and err_cell["value"] is not None else None),
                    "raw": cell["raw"],
                    "row": cell["row"],
                    "col": cell["col"],
                    "field": cell["field"],
                    "unit": cell["unit"] or unit_map.get(vc, ""),
                    "flags": cell["flags"],
                    "source_sha256": src_sha,
                    "row_index": ri,
                })
    elif chart_type == "heatmap":
        # 热图每列为一个"系列"（与图例/校验一致）
        for ci, vc in enumerate(value_cols):
            series.append({
                "name": vc, "field": vc, "index": ci,
                "color_index": ci, "unit": unit_map.get(vc, ""),
                "error_field": None,
            })
        for ri, row in enumerate(rows):
            for ci, vc in enumerate(value_cols):
                cell = cmap.get((row, vc))
                if not cell or cell["value"] is None:
                    continue
                label_cell = cmap.get((row, label_col)) if label_col else None
                primitives.append({
                    "id": "p_r%d_c%d" % (row, ci),
                    "kind": "heatmap",
                    "series": vc,
                    "series_index": ci,
                    "label": (label_cell["raw"] if label_cell else "row%d" % row),
                    "value": cell["value"],
                    "row": cell["row"], "col": cell["col"], "field": cell["field"],
                    "raw": cell["raw"], "unit": cell["unit"] or unit_map.get(vc, ""),
                    "flags": cell["flags"], "source_sha256": src_sha,
                    "row_index": ri, "col_index": ci,
                })
    else:
        warnings.append("未知图型：%s，回退为 bar" % chart_type)

    # 长标签统一告警一次（渲染时会截断到 12 字）
    if label_col:
        for row in rows:
            lc = cmap.get((row, label_col))
            if lc and len(str(lc["raw"])) > 12:
                warnings.append("row%d 标签过长（%d 字），图上显示时截断为 12 字+省略号" %
                                (row, len(str(lc["raw"]))))

    # 自动单位：y 轴单位取第一数值列的单位
    if not y_label:
        first_unit = unit_map.get(value_cols[0], "") if value_cols else ""
        y_label = ("数值" + ("（%s）" % first_unit if first_unit else ""))
    if not x_label and label_col:
        x_label = label_col

    return {
        "schema": "chart_spec/v1",
        "title": title,
        "chart_type": chart_type if chart_type in ("bar", "grouped_bar", "line", "scatter", "heatmap", "boxplot") else "bar",
        "x_label": x_label,
        "y_label": y_label,
        "label_field": label_col,
        "value_fields": value_cols,
        "error_field": err_col,
        "series": series,
        "primitives": primitives,
        "source": {
            "file": ds["source_file"], "sha256": src_sha, "format": ds["format"],
            "sheet": ds.get("sheet"), "n_rows": ds["n_rows"], "n_cols": ds["n_cols"],
        },
        "style_preset": cfg.get("style_preset", "default"),
        "notes": cfg.get("notes", ""),
        "annotation_overrides": cfg.get("annotation_overrides", {}),
        "warnings": warnings,
        "built_at": utc_now(),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="从 dataset 构建 chart_spec（图元↔源数据映射）")
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--config", help="图型配置 JSON；也可用命令行参数覆盖")
    ap.add_argument("--chart-type")
    ap.add_argument("--title")
    ap.add_argument("--x-label")
    ap.add_argument("--y-label")
    ap.add_argument("--value-columns", nargs="*", help="数值列名或 1-based 列号")
    ap.add_argument("--label-column")
    ap.add_argument("--error-column")
    ap.add_argument("--style-preset", default="default")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    cfg: Dict[str, Any] = {}
    if args.config:
        cfg = read_json(args.config, {}) or {}
    for key, val in (
        ("chart_type", args.chart_type), ("title", args.title),
        ("x_label", args.x_label), ("y_label", args.y_label),
        ("label_column", args.label_column), ("error_column", args.error_column),
        ("style_preset", args.style_preset if args.style_preset != "default" else None),
    ):
        if val:
            cfg[key] = val
    if args.value_columns:
        cfg["value_columns"] = args.value_columns

    ds = read_json(args.dataset, {}) or {}
    if not ds.get("columns"):
        raise SystemExit("dataset 为空或无列，无法构建图表：%s" % args.dataset)
    spec = build_spec(ds, cfg)
    write_json(args.out, spec)
    print("[build_chart] type=%s primitives=%d series=%d warnings=%d out=%s" %
          (spec["chart_type"], len(spec["primitives"]), len(spec["series"]), len(spec["warnings"]), args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
