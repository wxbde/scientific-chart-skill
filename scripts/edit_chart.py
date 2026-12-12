#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""edit_chart.py — 按指令编辑 chart_spec，保留源数据映射，生成版本快照与逐项 diff。

支持的编辑动作（edit_instructions.json 中每条 {"action": ..., ...}）：
  set_title / set_x_label / set_y_label / set_note / set_footnote
  set_style_preset / set_palette / set_significance / set_sample_size
  require_significance / require_sample_size
  drop_series / rename_series / change_chart_type
  set_value_columns（会重建图元映射，须给源列）
不可做的动作会被拒绝并写明原因（如改数值本身 = 篡改数据）。

版本链：revisions/vNNN_spec.json；diff：revision_diff.json（before/after/unified）；
回退：--rollback-to vNNN。
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_json, sha256_file, write_json, utc_now  # noqa: E402
from build_chart import build_spec  # noqa: E402

FORBIDDEN = ("set_value", "change_value", "edit_data", "overwrite_value", "fake_value")


def _apply(spec: Dict[str, Any], op: Dict[str, Any], dataset: Dict[str, Any]) -> Dict[str, Any]:
    """返回 (新 spec 或 None, 状态, 原因)。深拷贝后改，避免污染原对象。"""
    action = str(op.get("action") or op.get("type") or "").strip().lower()
    if action in FORBIDDEN or "value" in action and "column" not in action:
        return spec, "rejected", "禁止直接改数值（篡改数据）；只能改样式/标注/映射"
    s = json.loads(json.dumps(spec, ensure_ascii=False))
    ann = dict(s.get("annotation_overrides") or {})
    value = op.get("value", op.get("text", ""))

    if action == "set_title":
        ann["title"] = str(value)
    elif action == "set_x_label":
        ann["x_label"] = str(value)
    elif action == "set_y_label":
        ann["y_label"] = str(value)
    elif action == "set_note":
        s["notes"] = str(value)
    elif action == "set_footnote":
        ann["footnote"] = str(value)
    elif action == "set_style_preset":
        s["style_preset"] = str(value)
    elif action == "set_palette":
        # 存到 overrides，由渲染器读取；这里记录到 spec 供复核
        s["palette_override"] = [str(x) for x in (value if isinstance(value, list) else [value])]
    elif action == "set_significance":
        ann["significance"] = str(value)
    elif action == "set_sample_size":
        ann["sample_size"] = str(value)
    elif action == "require_significance":
        s["require_significance"] = bool(value)
    elif action == "require_sample_size":
        s["require_sample_size"] = bool(value)
    elif action == "drop_series":
        target = str(value)
        before = len(s.get("primitives", []))
        s["series"] = [x for x in s.get("series", []) if x.get("name") != target]
        s["primitives"] = [p for p in s.get("primitives", []) if p.get("series") != target]
        s["value_fields"] = [f for f in s.get("value_fields", []) if f != target]
        if len(s["primitives"]) == before:
            return spec, "rejected", "series 不存在：%s" % target
    elif action == "rename_series":
        old, new = str(op.get("from", "")), str(op.get("to", ""))
        hits = 0
        for x in s.get("series", []):
            if x.get("name") == old:
                x["name"] = new
                x["display_name"] = new  # 图例显示名；field 仍是源列名，保证数值可回溯
                hits += 1
        if not hits:
            return spec, "rejected", "series 不存在：%s" % old
    elif action == "change_chart_type":
        ct = str(value).lower()
        if ct not in ("bar", "grouped_bar", "line", "scatter", "heatmap", "boxplot"):
            return spec, "rejected", "不支持的图型：%s" % ct
        s["chart_type"] = ct
    elif action == "set_value_columns":
        cols = value if isinstance(value, list) else [value]
        cfg = {
            "chart_type": s.get("chart_type", "bar"),
            "title": ann.get("title", s.get("title", "")),
            "x_label": ann.get("x_label", s.get("x_label", "")),
            "y_label": ann.get("y_label", s.get("y_label", "")),
            "value_columns": [str(c) for c in cols],
            "label_column": s.get("label_field"),
            "style_preset": s.get("style_preset", "default"),
            "notes": s.get("notes", ""),
        }
        s = build_spec(dataset, cfg)
        s["annotation_overrides"] = ann
    else:
        return spec, "rejected", "未知动作：%s" % action

    s["annotation_overrides"] = ann
    s["edited_at"] = utc_now()
    return s, "applied", "ok"


def _diff(before: Dict[str, Any], after: Dict[str, Any]) -> Dict[str, Any]:
    a = json.dumps(before, ensure_ascii=False, sort_keys=True, indent=2).splitlines()
    b = json.dumps(after, ensure_ascii=False, sort_keys=True, indent=2).splitlines()
    unified = list(difflib.unified_diff(a, b, fromfile="before", tofile="after", lineterm=""))
    changed = []
    for k in set(before) | set(after):
        if json.dumps(before.get(k), ensure_ascii=False, sort_keys=True) != json.dumps(after.get(k), ensure_ascii=False, sort_keys=True):
            changed.append(k)
    return {"changed_keys": sorted(changed), "unified": "\n".join(unified[:400])}


def run_pipeline_edit(spec_path: Path, dataset_path: Path, instructions_path: Path,
                      out_dir: Path) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rev_dir = out_dir / "revisions"
    rev_dir.mkdir(parents=True, exist_ok=True)
    spec = read_json(spec_path, {}) or {}
    dataset = read_json(dataset_path, {}) or {}
    instr = read_json(instructions_path, {}) or {}
    if isinstance(instr, dict):
        ops = instr.get("instructions", instr.get("edits", []))
    else:
        ops = instr
    ops = ops if isinstance(ops, list) else []

    (rev_dir / "v000_spec.json").write_text(
        json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")

    records: List[Dict[str, Any]] = []
    diffs: List[Dict[str, Any]] = []
    cur = spec
    for i, op in enumerate(ops):
        before = cur
        after, status, reason = _apply(before, op if isinstance(op, dict) else {}, dataset)
        ver = "v%03d" % (i + 1)
        if status == "applied":
            (rev_dir / ("%s_spec.json" % ver)).write_text(
                json.dumps(after, ensure_ascii=False, indent=2), encoding="utf-8")
            cur = after
        records.append({
            "version": ver, "instruction": op, "action": (op.get("action") if isinstance(op, dict) else ""),
            "status": status, "reason": reason,
            "spec_sha256": sha256_file(rev_dir / ("%s_spec.json" % ver)) if status == "applied" else None,
        })
        if status == "applied":
            diffs.append({"version": ver, "instruction": op, **_diff(before, after)})

    applied = sum(1 for r in records if r["status"] == "applied")
    out_spec = out_dir / "deck_spec_edited.json"
    write_json(out_spec, cur)
    report = {
        "status": "ok" if applied or not ops else "all_rejected",
        "instructions_total": len(ops), "applied": applied,
        "rejected": len(ops) - applied, "records": records,
        "source_mapping_preserved": all(
            json.dumps(p, ensure_ascii=False, sort_keys=True) in json.dumps(cur, ensure_ascii=False, sort_keys=True)
            for p in spec.get("primitives", [])[:3]
        ) if spec.get("primitives") else True,
        "final_spec": str(out_spec), "revisions_dir": str(rev_dir),
        "edited_at": utc_now(),
    }
    write_json(out_dir / "edit_report.json", report)
    write_json(out_dir / "revision_diff.json", {"versions": diffs, "count": len(diffs)})
    return report


def rollback(out_dir: Path, target: str, out_spec: Path) -> Dict[str, Any]:
    rev = out_dir / "revisions" / ("%s_spec.json" % target)
    if not rev.exists():
        return {"status": "failed", "reason": "版本不存在：%s" % target}
    data = read_json(rev, {})
    write_json(out_spec, data)
    result = {"status": "ok", "rollback_to": target, "spec": str(out_spec), "rolled_at": utc_now()}
    write_json(out_dir / "rollback_report.json", result)
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="按指令编辑图表 spec，保留源映射，生成版本链与 diff")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--instructions", help="编辑指令 JSON")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--rollback-to", help="回退到指定版本（如 v001）")
    args = ap.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    out_spec = out_dir / "deck_spec_edited.json"
    if args.rollback_to:
        res = rollback(out_dir, args.rollback_to, out_spec)
    else:
        if not args.instructions:
            raise SystemExit("需要 --instructions 或 --rollback-to")
        res = run_pipeline_edit(Path(args.spec), Path(args.dataset), Path(args.instructions), out_dir)
    print("[edit_chart] %s applied=%s rejected=%s rollback=%s" %
          (res.get("status"), res.get("applied", "-"), res.get("rejected", "-"), res.get("rollback_to", "-")))
    return 0 if res.get("status") in ("ok", "all_rejected") else 1


if __name__ == "__main__":
    raise SystemExit(main())
