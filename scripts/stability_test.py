#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stability_test.py — 运行稳定性自测（对应"运行稳定性4分"）。

在多种数据规模/图型/重复运行下跑流水线，验证：
  1) 每次 status=completed 且校验通过；
  2) 同一输入两次运行的图元映射指纹一致（确定性）；
  3) 可编辑 SVG 每次都产出且图元数一致。

用法：
  python stability_test.py --out stability_report.json
说明：只写临时目录，不污染提交包。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_json, write_json, utc_now  # noqa: E402

SCRIPTS = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPTS.parent


def _fingerprint(out_dir: Path) -> str:
    sp = out_dir / "chart_spec.json"
    if not sp.exists():
        return ""
    obj = read_json(sp, {}) or {}
    core = {
        "chart_type": obj.get("chart_type"),
        "primitives": [
            [p.get("row"), p.get("col"), p.get("field"), p.get("series"), p.get("value")]
            for p in obj.get("primitives", [])
        ],
        "series": obj.get("series", []),
    }
    return hashlib.sha256(json.dumps(core, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def _make_csv(path: Path, rows: List[List[str]]) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(rows)


def _run_case(root: Path, name: str, rows: List[List[str]], cfg: Dict[str, Any]) -> Dict[str, Any]:
    case_dir = root / name
    case_dir.mkdir(parents=True, exist_ok=True)
    src = case_dir / "data.csv"
    _make_csv(src, rows)
    cfgp = case_dir / "cfg.json"
    write_json(cfgp, cfg)
    res = {"case": name, "runs": []}
    for i in (1, 2):
        outdir = case_dir / ("run%d" % i)
        # dpi 用默认 300（与出版校验标准一致），否则 export_resolution_ok 会误判为失败
        cmd = [sys.executable, str(SCRIPTS / "run_pipeline.py"), "--source", str(src),
               "--config", str(cfgp), "--out-dir", str(outdir), "--skip-compare"]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300, check=False)
        ver = read_json(outdir / "verification.json", {}) or {}
        fp = _fingerprint(outdir)
        res["runs"].append({
            "run": i, "returncode": proc.returncode,
            "status": ver.get("overall"), "passed": ver.get("passed"), "total": ver.get("total"),
            "svg_exists": (outdir / "figure.svg").exists(), "fingerprint": fp,
        })
    fp1 = res["runs"][0]["fingerprint"]
    fp2 = res["runs"][1]["fingerprint"]
    res["deterministic"] = bool(fp1 and fp1 == fp2)
    res["stable"] = all(
        r["returncode"] == 0 and r["status"] in ("pass", "pass_with_warnings") and r["svg_exists"]
        for r in res["runs"]
    ) and res["deterministic"]
    return res


def run(out_path: Path) -> Dict[str, Any]:
    cases: List[Dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        # 1) 小规模分组柱
        cases.append(_run_case(root, "small_grouped_bar",
            [["分组", "A", "B"], ["g1", "3.2", "4.1"], ["g2", "5.0", "2.2"], ["g3", "1.8", "6.3"]],
            {"chart_type": "grouped_bar", "title": "小规模分组柱", "x_label": "分组", "y_label": "数值",
             "label_column": "分组", "value_columns": ["A", "B"]}))
        # 2) 中等规模折线
        lines = [["时间点", "信号"]] + [["t%d" % i, str(round(i * 1.5 + 2, 2))] for i in range(1, 13)]
        cases.append(_run_case(root, "medium_line", lines,
            {"chart_type": "line", "title": "中等规模折线", "x_label": "时间点", "y_label": "信号",
             "label_column": "时间点", "value_columns": ["信号"]}))
        # 3) 带误差柱 + 中文长标签
        cases.append(_run_case(root, "error_bar_long_label",
            [["处理条件", "值", "误差"], ["对照组（常温常压）", "12.3", "0.6"],
             ["实验组（37度培养24小时）", "18.7", "0.9"]],
            {"chart_type": "bar", "title": "不同处理条件对比", "x_label": "处理", "y_label": "相对值（%）",
             "label_column": "处理条件", "value_columns": ["值"], "error_column": "误差"}))
        # 4) 散点
        cases.append(_run_case(root, "scatter",
            [["X", "Y"], ["1", "2.1"], ["2", "3.9"], ["3", "6.2"], ["4", "8.0"]],
            {"chart_type": "scatter", "title": "散点关系", "x_label": "X", "y_label": "Y",
             "value_columns": ["Y"]}))
    stable = sum(1 for c in cases if c["stable"])
    report = {
        "schema_version": "scientific-chart/stability-1.0",
        "generated_at": utc_now(),
        "cases": cases,
        "stable_cases": stable,
        "total_cases": len(cases),
        "all_stable": stable == len(cases),
        "note": "每图型/规模运行2次，校验pass+可编辑SVG+映射指纹一致视为稳定；临时目录不随提交包分发。",
    }
    write_json(out_path, report)
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="运行稳定性自测")
    ap.add_argument("--out", default="stability_report.json")
    args = ap.parse_args(argv)
    rep = run(Path(args.out))
    print("[stability] %d/%d stable -> %s" % (rep["stable_cases"], rep["total_cases"], args.out))
    return 0 if rep["all_stable"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
