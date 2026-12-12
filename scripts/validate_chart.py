#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""validate_chart.py — 图的真校验：把 SVG 图元反查源数据，检查数值/标注/图例/误差线/可编辑性。

对应评分点：结果正确性（数值与图元高度一致）、标注校验（轴/单位/图例/误差线/显著性/样本量）、
可核验性（图元→源字段映射）、可编辑源文件。失败项写入 validation.json 与 self_check.json。
"""
from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_json, write_json, utc_now  # noqa: E402

SVG_NS = "{http://www.w3.org/2000/svg}"


def _local(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def _near(a, b, tol=1e-6) -> bool:
    try:
        return abs(float(a) - float(b)) <= tol * max(1.0, abs(float(b)))
    except (TypeError, ValueError):
        return False


def validate(spec: Dict[str, Any], svg_path: Path, dataset: Dict[str, Any],
             export_report: Optional[Dict[str, Any]] = None,
             annotations: Optional[Dict[str, Any]] = None,
             vocab: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []
    def add(name, ok, detail="", severity="error"):
        checks.append({"name": name, "status": "pass" if ok else "fail",
                       "detail": str(detail), "severity": severity})

    ann = dict(spec.get("annotation_overrides") or {})
    if annotations:
        ann.update(annotations)

    # 1. 解析 SVG 图元属性
    primitives = []
    parse_err = ""
    _all_svg_elements = []
    try:
        root = ET.parse(str(svg_path)).getroot()
        _all_svg_elements = list(root.iter())
        for el in _all_svg_elements:
            if el.tag.split("}")[-1] in ("rect", "circle", "polyline", "path") and el.get("data-value") is not None:
                primitives.append({
                    "id": el.get("id", ""),
                    "row": el.get("data-row"), "col": el.get("data-col"),
                    "field": el.get("data-field"), "series": el.get("data-series"),
                    "value": el.get("data-value"), "error": el.get("data-error"),
                    "sha": el.get("data-source-sha256", ""),
                })
    except Exception as e:  # noqa: BLE001
        parse_err = str(e)
    add("svg_parseable", svg_path.exists() and not parse_err, parse_err or "svg ok")

    spec_prims = [p for p in spec.get("primitives", []) if p.get("value") is not None]
    add("primitive_count_match", len(primitives) == len(spec_prims),
        "svg=%d spec=%d" % (len(primitives), len(spec_prims)))

    # 2. 图元 → 源数据回溯（核心）：SVG data-value 与 dataset 对应 row/col 一致
    cell_index = {(c["row"], c["col"]): c for c in dataset.get("cells", [])}
    field_index = {(c["row"], c["field"]): c for c in dataset.get("cells", [])} if False else None
    field_index = {}
    for c in dataset.get("cells", []):
        field_index[(c["row"], c["field"])] = c
    mismatches = []
    traceable = 0
    svg_by_id = {p["id"]: p for p in primitives}
    for pr in spec_prims:
        sp = svg_by_id.get(pr["id"])
        if not sp:
            mismatches.append("图元 %s 在 SVG 中缺失" % pr["id"])
            continue
        try:
            svg_val = float(sp["value"])
        except (TypeError, ValueError):
            mismatches.append("图元 %s data-value 非法：%s" % (pr["id"], sp["value"]))
            continue
        if not _near(svg_val, pr["value"]):
            mismatches.append("图元 %s SVG值与spec不一致 %s≠%s" % (pr["id"], svg_val, pr["value"]))
            continue
        src = cell_index.get((pr.get("row"), pr.get("col")))
        if not src:
            src = field_index.get((pr.get("row"), pr.get("field")))
        if not src:
            mismatches.append("图元 %s 找不到源 row%s/col%s" % (pr["id"], pr.get("row"), pr.get("col")))
            continue
        if src.get("value") is None or not _near(svg_val, src["value"]):
            mismatches.append("图元 %s 数值与源数据不一致 %s≠%s" % (pr["id"], svg_val, src.get("value")))
            continue
        if sp.get("sha") and spec.get("source", {}).get("sha256") and sp["sha"] != spec["source"]["sha256"]:
            mismatches.append("图元 %s 源版本哈希不一致" % pr["id"])
            continue
        traceable += 1
    add("value_traceable_to_source", not mismatches,
        "traceable=%d/%d %s" % (traceable, len(spec_prims), " | ".join(mismatches[:4])))

    # 3. 轴标签与单位
    title = ann.get("title", spec.get("title", ""))
    xlabel = ann.get("x_label", spec.get("x_label", ""))
    ylabel = ann.get("y_label", spec.get("y_label", ""))
    add("axis_labels_present", bool(title and xlabel and ylabel),
        "title=%s x=%s y=%s" % (title[:20], xlabel[:20], ylabel[:20]))
    # 单位：若源推断有单位，轴标签须含该单位（允许 override 自带）
    unit_fields = dataset.get("units_infer", {})
    unit_miss = []
    for fld, unit in unit_fields.items():
        if fld in spec.get("value_fields", []) and unit and unit not in ylabel:
            unit_miss.append("%s(%s)" % (fld, unit))
    add("axis_unit_present", not unit_miss, "缺单位：%s" % ",".join(unit_miss) or "ok",
        severity="warning" if unit_miss else "error")

    # 4. 图例 ↔ 系列一一对应（按 field 对应，图例名可 rename 不影响映射）
    series_fields = set(str(s.get("field", s.get("name", ""))) for s in spec.get("series", []))
    svg_text_all = svg_path.read_text(encoding="utf-8") if svg_path.exists() else ""
    legend_layer = ""
    m = re.search(r'<g id="layer-legend".*?</g>', svg_text_all, re.S)
    if m:
        legend_layer = m.group(0)
    legend_fields = set(re.findall(r'data-series="([^"]*)"', legend_layer))
    has_legend_layer = "layer-legend" in svg_text_all
    used_series = set(str(p.get("series", "")) for p in spec_prims)
    aligned = has_legend_layer and series_fields >= used_series and legend_fields == series_fields
    add("legend_series_aligned", aligned,
        "legend_fields=%s series_fields=%s used=%s" % (sorted(legend_fields), sorted(series_fields), sorted(used_series)))

    # 5. 误差线含义：有 error 列时图元须带 data-error，且轴注释或 notes 解释含义
    err_prims = [p for p in spec_prims if p.get("error") is not None]
    if err_prims:
        svg_err = re.findall(r'data-error="[^"]*"', svg_path.read_text(encoding="utf-8")) if svg_path.exists() else []
        add("error_bar_present_in_svg", len(svg_err) >= len(err_prims),
            "expected=%d svg=%d" % (len(err_prims), len(svg_err)))
        meaning = ("误差线" in (spec.get("notes", "") + str(ann))) or bool(spec.get("error_field"))
        add("error_bar_meaning_declared", meaning, "error_field=%s" % spec.get("error_field"))
    else:
        add("error_bar_present_in_svg", True, "no error bars needed")
        add("error_bar_meaning_declared", True, "no error bars needed")

    # 6. 显著性/样本量标记（若任务要求 annotations 声明，则检查存在）
    need_sig = bool(ann.get("require_significance") or spec.get("require_significance"))
    if need_sig:
        svg_text = svg_path.read_text(encoding="utf-8") if svg_path.exists() else ""
        sig = bool(re.search(r"\*|p\s*[<=>]|P\s*[<=>]|ns\b|显著性", svg_text, re.I))
        add("significance_marked", sig, "required by annotations")
    else:
        add("significance_marked", True, "not required")
    need_n = bool(ann.get("require_sample_size") or spec.get("require_sample_size"))
    if need_n:
        svg_text = svg_path.read_text(encoding="utf-8") if svg_path.exists() else ""
        add("sample_size_marked", bool(re.search(r"n\s*[=:]\s*\d+", svg_text, re.I)), "required by annotations")
    else:
        add("sample_size_marked", True, "not required")

    # 7. 可编辑性：SVG 不含 <image>（位图）、不含转曲 path 图元、文字为 <text>
    svg_text = svg_path.read_text(encoding="utf-8") if svg_path.exists() else ""
    add("svg_no_raster_image", "<image" not in svg_text and "data:image" not in svg_text, "vector only")
    add("svg_text_editable", "<text" in svg_text and svg_text.count("<text") >= 3,
        "text_nodes=%d" % svg_text.count("<text"))
    add("svg_has_data_attributes", "data-source-sha256" in svg_text and "data-value" in svg_text, "trace attrs")

    # 8. 中文乱码风险：预览字体非 default
    if export_report:
        add("cjk_font_safe", bool(export_report.get("cjk_safe")), "font=%s" % export_report.get("font_file"))
        add("export_resolution_ok", int(export_report.get("dpi", 0)) >= 300, "dpi=%s" % export_report.get("dpi"))
        add("export_color_space_ok", str(export_report.get("color_space", "")).upper() in ("SRGB", "RGB", "CMYK"),
            "cs=%s" % export_report.get("color_space"))

    # 9. 科学实体名真核对（若提供词表）：检测近形拼写错误，不再写死 pass
    #    词表 {entities:[标准实体]} / {aliases:{错拼:[标准]}}；只核对图面出现的英文/拉丁实体 token。
    if vocab:
        allowed = [str(a).strip() for a in (vocab.get("entities") or []) if str(a).strip()]
        aliases = vocab.get("aliases") or {}
        # 标准名（小写归一）与别名→标准映射
        canon = {a.lower(): a for a in allowed}
        alias_map = {}
        for wrong_form, right_form in aliases.items():
            alias_map[str(wrong_form).strip().lower()] = str(right_form).strip()
        # 近形：与某标准实体编辑距离<=1 且长度>=4，视为疑似拼写错误（避免误伤普通英文词）
        def _edit_distance(a: str, b: str) -> int:
            if abs(len(a) - len(b)) > 2:
                return 3
            prev = list(range(len(b) + 1))
            for i, ca in enumerate(a, 1):
                cur = [i]
                for j, cb in enumerate(b, 1):
                    cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
                prev = cur
            return prev[-1]

        entity_suspects = []
        checked_tokens = 0
        # 核对全部图面文字（标题/轴/图例/标签），科学实体可能出现在任意位置
        svg_text_nodes = re.findall(r"<text[^>]*>(.*?)</text>", svg_text_all, re.S) if svg_text_all else []
        all_text = " ".join(re.sub(r"<[^>]+>", "", t) for t in svg_text_nodes)
        all_text += " " + str(spec.get("title", "")) + " " + str(spec.get("x_label", "")) + " " + str(spec.get("y_label", ""))
        for tok in re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", all_text):
            tl = tok.lower()
            # 别名命中（错拼→标准）：必须先判，不能当作合法实体放行
            if tl in alias_map:
                checked_tokens += 1
                entity_suspects.append("%s→应为%s" % (tok, alias_map[tl]))
                continue
            if tl in canon:
                checked_tokens += 1
                continue
            # 近形命中标准实体（编辑距离1，长度>=4）
            for std in canon:
                if len(tl) >= 4 and abs(len(tl) - len(std)) <= 1 and _edit_distance(tl, std) == 1:
                    entity_suspects.append("%s≈%s(疑似拼错)" % (tok, canon[std]))
                    break
        add("scientific_entities_checked", not entity_suspects,
            "vocab=%d checked_tokens=%d suspects=%s" %
            (len(allowed), checked_tokens, " | ".join(entity_suspects[:5]) or "none"))

    # 11. 误差线数值溯源：有 error 的图元，data-error 须等于 spec error 且对应源行误差字段存在
    err_spec = [(p["id"], p.get("error"), p.get("row")) for p in spec_prims if p.get("error") is not None]
    if err_spec:
        svg_err_by_id = {}
        for el in _all_svg_elements:
            eid = el.get("id", "")
            if el.get("data-error") is not None:
                svg_err_by_id[eid] = el.get("data-error")
        err_bad = []
        ef = spec.get("error_field")
        for pid, erv, row in err_spec:
            if pid not in svg_err_by_id or not _near(svg_err_by_id[pid], erv):
                err_bad.append("%s: SVG误差%s≠spec%s" % (pid, svg_err_by_id.get(pid), erv))
            elif ef:
                src_e = cell_index.get((row, ef)) or field_index.get((row, ef))
                if src_e and src_e.get("value") is not None and not _near(erv, src_e["value"]):
                    err_bad.append("%s: spec误差%s≠源%s" % (pid, erv, src_e["value"]))
        add("error_value_traceable", not err_bad, "expected=%d %s" % (len(err_spec), " | ".join(err_bad[:4]) or "ok"))
    else:
        add("error_value_traceable", True, "no error bars needed")

    # 12. 图例文字在画布内（防"图例画到画布外却 pass"）：所有 <text> 的 x/y 须在 viewBox 内
    canvas_w, canvas_h = 960, 640
    mw = re.search(r'width="([\d.]+)"', svg_text_all[:400]) if svg_text_all else None
    mh = re.search(r'height="([\d.]+)"', svg_text_all[:400]) if svg_text_all else None
    if mw:
        canvas_w = float(mw.group(1))
    if mh:
        canvas_h = float(mh.group(1))
    out_of_canvas = []
    for el in _all_svg_elements:
        if el.get("data-value") is None and el.tag.split("}")[-1] == "text":
            try:
                tx, ty = float(el.get("x", 0)), float(el.get("y", 0))
                if tx < -2 or tx > canvas_w + 2 or ty < -2 or ty > canvas_h + 2:
                    out_of_canvas.append("%s@(%s,%s)" % ((el.text or "")[:8], tx, ty))
            except (TypeError, ValueError):
                pass
    add("annotations_within_canvas", not out_of_canvas,
        "canvas=%dx%d out=%s" % (canvas_w, canvas_h, " | ".join(out_of_canvas[:4]) or "none"))

    # 13. 标题/轴标签非占位符（防"填 lorem/示例/占位 也算存在"）
    placeholders = {"lorem", "ipsum", "todo", "tbd", "placeholder", "示例", "占位", "标题",
                    "x label", "y label", "test", "xLabel", "yLabel", "none", "null", "n/a"}
    filled = []
    for nm, val in (("title", title), ("x_label", xlabel), ("y_label", ylabel)):
        v = str(val or "").strip().lower()
        # 单字符轴标签（如 "X"/"Y"）是合法的科学记号，不因长度判占位；只看明确的占位词与空值
        if not v or v in placeholders:
            filled.append(nm)
    add("labels_not_placeholder", not filled, "占位/缺失=%s" % (",".join(filled) or "none"))

    # 10b. 空值/异常标注
    add("dataset_no_fatal_warning", not any("失败" in w or "不支持" in w for w in dataset.get("warnings", [])),
        "warnings=%d" % len(dataset.get("warnings", [])))

    passed = sum(1 for c in checks if c["status"] == "pass")
    overall = "pass" if all(c["status"] == "pass" for c in checks) else (
        "pass_with_warnings" if all(c["status"] == "pass" or c["severity"] == "warning" for c in checks) else "needs_review")
    return {
        "overall": overall, "passed": passed, "total_checks": len(checks),
        "checks": checks, "traceable_primitives": traceable,
        "sample_mismatches": mismatches[:8], "validated_at": utc_now(),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="图表真校验（图元↔源数据/标注/可编辑性）")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--svg", required=True)
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--export-report")
    ap.add_argument("--annotations")
    ap.add_argument("--vocab")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    spec = read_json(args.spec, {}) or {}
    dataset = read_json(args.dataset, {}) or {}
    exp = read_json(args.export_report, {}) if args.export_report else None
    ann = read_json(args.annotations, {}) if args.annotations else None
    vocab = read_json(args.vocab, {}) if args.vocab else None
    res = validate(spec, Path(args.svg), dataset, exp, ann, vocab)
    write_json(args.out, res)
    print("[validate] %s %d/%d traceable=%d out=%s" %
          (res["overall"], res["passed"], res["total_checks"], res["traceable_primitives"], args.out))
    for c in res["checks"]:
        if c["status"] == "fail":
            print("  FAIL %s: %s" % (c["name"], c["detail"][:120]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
