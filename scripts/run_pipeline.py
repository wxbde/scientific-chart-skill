#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run_pipeline.py — 科研数据图表生成与编辑流水线总入口。

流程：读源数据(dataset) → 构建图元映射(spec) → 可选按指令编辑(版本链/diff)
    → 渲染可编辑 SVG → 渲染 PNG/PDF 预览 → 真校验(图元↔源数据/标注/可编辑性)
    → 汇总 evidence_map / verification / version_log。

用法：
  python run_pipeline.py --source DATA.csv --out-dir DIR --chart-type bar
      [--title T --x-label X --y-label Y --value-columns A B --label-column G
       --error-column E --style-preset nature --config chart.json
       --instructions edits.json --annotations ann.json --vocab vocab.json
       --dpi 300 --skip-edit]
产物均为运行时二进制(SVG 为可编辑文本源)，提交包只含脚本/配置/文档。
"""
from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RunLogger, read_json, sha256_file, utc_now, write_json  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
PIPELINE_VERSION = "1.1.0"


def _step(logger: RunLogger, name: str, script: str, extra: List[str], vl: Dict[str, Any]) -> int:
    logger.stage(name)
    t0 = time.time()
    cmd = [sys.executable, str(SCRIPTS / script)] + extra
    logger.info("cmd: %s" % " ".join(cmd))
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600, check=False)
    for ln in (proc.stdout or "").splitlines():
        logger.info("%s | %s" % (name, ln))
    for ln in (proc.stderr or "").splitlines():
        logger.warn("%s | %s" % (name, ln))
    sec = round(time.time() - t0, 2)
    vl["steps"].append({"name": name, "script": script, "returncode": proc.returncode,
                        "status": "ok" if proc.returncode == 0 else "error",
                        "seconds": sec, "command": cmd})
    if proc.returncode != 0:
        logger.error("%s failed rc=%d" % (name, proc.returncode))
    return proc.returncode


def run(args: argparse.Namespace) -> Dict[str, Any]:
    out = Path(args.out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    logger = RunLogger(out / "run.log")
    logger.info("pipeline=%s python=%s platform=%s" % (PIPELINE_VERSION, sys.version.split()[0], platform.platform()))

    style_cfg = str((SKILL_ROOT / args.style_config).resolve()) if not Path(args.style_config).is_absolute() else args.style_config
    vl: Dict[str, Any] = {
        "pipeline_version": PIPELINE_VERSION, "started_at": utc_now(),
        "environment": {"python": sys.version.split()[0], "platform": platform.platform()},
        "inputs": {
            "source": str(Path(args.source).resolve()),
            "source_sha256": sha256_file(args.source),
            "chart_type": args.chart_type, "title": args.title,
            "value_columns": args.value_columns, "label_column": args.label_column,
            "error_column": args.error_column, "style_preset": args.style_preset,
            "config": str(Path(args.config).resolve()) if args.config else None,
            "instructions": str(Path(args.instructions).resolve()) if args.instructions else None,
            "annotations": str(Path(args.annotations).resolve()) if args.annotations else None,
            "dpi": args.dpi,
        },
        "configs": {"style_presets": style_cfg, "style_presets_sha256": sha256_file(style_cfg)},
        "script_hashes": {p.name: sha256_file(p) for p in sorted(SCRIPTS.glob("*.py"))},
        "steps": [], "status": "running",
    }
    write_json(out / "version_log.json", vl)

    dataset = str(out / "dataset.json")
    spec = str(out / "chart_spec.json")
    spec_final = str(out / "chart_spec.json")
    svg = str(out / "figure.svg")
    png = str(out / "render" / "figure.png")
    pdf = str(out / "figure.pdf")
    export_rep = str(out / "export_report.json")
    validation = str(out / "validation.json")

    if _step(logger, "read_source", "read_source.py",
             ["--source", args.source] + (["--sheet", args.sheet] if args.sheet else []) + ["--out", dataset], vl):
        raise RuntimeError("读源数据失败")
    extra = ["--dataset", dataset, "--out", spec]
    # 命令行显式给的图型优先；否则让 --config 决定（避免默认 bar 覆盖配置里的 grouped_bar）
    if args.chart_type != "bar" or not args.config:
        extra += ["--chart-type", args.chart_type]
    if args.config:
        extra += ["--config", args.config]
    if args.title:
        extra += ["--title", args.title]
    if args.x_label:
        extra += ["--x-label", args.x_label]
    if args.y_label:
        extra += ["--y-label", args.y_label]
    if args.value_columns:
        extra += ["--value-columns"] + args.value_columns
    if args.label_column:
        extra += ["--label-column", args.label_column]
    if args.error_column:
        extra += ["--error-column", args.error_column]
    if args.style_preset != "default":
        extra += ["--style-preset", args.style_preset]
    if _step(logger, "build_chart", "build_chart.py", extra, vl):
        raise RuntimeError("构建图表规格失败")

    # 可选编辑（生成版本链与 diff）
    if args.instructions and not args.skip_edit:
        rc = _step(logger, "edit_chart", "edit_chart.py",
                   ["--spec", spec, "--dataset", dataset, "--instructions", args.instructions,
                    "--out-dir", str(out)], vl)
        if rc == 0:
            spec_final = str(out / "deck_spec_edited.json")

    svg_extra = ["--spec", spec_final, "--style-config", style_cfg, "--out", svg]
    if args.annotations:
        svg_extra += ["--annotations", args.annotations]
    if _step(logger, "render_svg", "render_svg.py", svg_extra, vl):
        raise RuntimeError("渲染 SVG 失败")
    if not args.skip_export:
        prev_extra = ["--spec", spec_final, "--style-config", style_cfg,
                      "--png", png, "--pdf", pdf, "--dpi", str(args.dpi), "--report", export_rep]
        if args.annotations:
            prev_extra += ["--annotations", args.annotations]
        if _step(logger, "render_preview", "render_preview.py", prev_extra, vl):
            logger.warn("预览渲染失败，继续校验 SVG")
    val_extra = ["--spec", spec_final, "--svg", svg, "--dataset", dataset, "--out", validation]
    if Path(export_rep).exists():
        val_extra += ["--export-report", export_rep]
    if args.annotations:
        val_extra += ["--annotations", args.annotations]
    if args.vocab:
        val_extra += ["--vocab", args.vocab]
    _step(logger, "validate", "validate_chart.py", val_extra, vl)

    v = read_json(validation, {}) or {}
    # 证据映射：图元 → 源字段/行号（可直接复核）
    spec_obj = read_json(spec_final, {}) or {}
    evidence = {
        "case_id": args.case_id,
        "source": spec_obj.get("source", {}),
        "chart_type": spec_obj.get("chart_type"),
        "value_fields": spec_obj.get("value_fields", []),
        "error_field": spec_obj.get("error_field"),
        "primitives": [
            {"id": p.get("id"), "row": p.get("row"), "col": p.get("col"),
             "field": p.get("field"), "series": p.get("series"),
             "value": p.get("value"), "error": p.get("error"),
             "raw": p.get("raw"), "unit": p.get("unit"), "flags": p.get("flags", [])}
            for p in spec_obj.get("primitives", [])
        ],
        "warnings": spec_obj.get("warnings", []),
        "generated_at": utc_now(),
    }
    write_json(out / "evidence_map.json", evidence)
    verification = {
        "overall": v.get("overall", "unknown"),
        "passed": v.get("passed", 0), "total": v.get("total_checks", 0),
        "traceable_primitives": v.get("traceable_primitives", 0),
        "failures": [c for c in v.get("checks", []) if c["status"] == "fail"],
        "sample_mismatches": v.get("sample_mismatches", []),
        "verified_at": utc_now(),
    }
    write_json(out / "verification.json", verification)

    # 使用增益客观对照：同一源数据上 naive 基线 vs Skill 产物（可核验证据，非平台分数）
    if not args.skip_compare:
        cmp_extra = ["--spec", spec_final, "--svg", svg, "--validation", validation,
                     "--export-report", export_rep if Path(export_rep).exists() else "",
                     "--dataset", dataset, "--source", args.source,
                     "--out", str(out / "compare_report.json")]
        # export_report 缺失时跳过该参数传入（脚本内已容错）
        cmp_extra = [x for i, x in enumerate(cmp_extra) if not (x == "--export-report" and (i + 1 >= len(cmp_extra) or not cmp_extra[i + 1]))]
        rc = _step(logger, "baseline_compare", "baseline_compare.py", cmp_extra, vl)
        if rc != 0:
            logger.warn("baseline_compare 失败，不影响主产物")

    vl["status"] = "completed" if verification["overall"] in ("pass", "pass_with_warnings") else "needs_review"
    vl["finished_at"] = utc_now()
    write_json(out / "version_log.json", vl)
    logger.info("DONE status=%s %d/%d" % (vl["status"], verification["passed"], verification["total"]))
    return verification


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="科研数据图表生成与编辑流水线")
    ap.add_argument("--source", required=True, help="源数据 csv/tsv/json/xlsx/pdf")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--sheet")
    ap.add_argument("--chart-type", default="bar")
    ap.add_argument("--title")
    ap.add_argument("--x-label")
    ap.add_argument("--y-label")
    ap.add_argument("--value-columns", nargs="*")
    ap.add_argument("--label-column")
    ap.add_argument("--error-column")
    ap.add_argument("--style-preset", default="default")
    ap.add_argument("--style-config", default="config/style_presets.json")
    ap.add_argument("--config", help="图型配置 JSON（chart_type/title/...）")
    ap.add_argument("--instructions", help="编辑指令 JSON")
    ap.add_argument("--annotations", help="标注覆盖 JSON")
    ap.add_argument("--vocab", help="科学实体词表 JSON")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--skip-edit", action="store_true")
    ap.add_argument("--skip-export", action="store_true")
    ap.add_argument("--skip-compare", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--case-id", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    v = run(args)
    print("[pipeline] status=%s %d/%d" % (v["overall"], v["passed"], v["total"]))
    return 0 if v["overall"] in ("pass", "pass_with_warnings") else 2


if __name__ == "__main__":
    raise SystemExit(main())
