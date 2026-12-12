#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""harbor_run.py — Playground/Harbor 评测运行时入口（科研数据图表 Skill）。

评测约定：输入 /input/case.json + task.md；工作 /app/work；产物 /app/output/，
其中 result.json 必须含 case_id 与 output_contract 全部字段。
本脚本探测 case.json 的源数据、编辑指令、标注与 output_contract，调用
run_pipeline.py，把可编辑 SVG / PNG / PDF 与证据汇总到 out_dir。
case.json 结构无法识别时返回明确错误与已探测字段，由 Agent 按 SKILL.md 手动指定。

用法：
  python harbor_run.py --case-json /input/case.json --out-dir /app/output \
      [--source PATH] [--chart-type bar] [--case-id ID] [--skip-export]
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_json, sha256_file, utc_now, write_json  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
DATA_EXTS = {".csv", ".tsv", ".json", ".xlsx", ".xlsm", ".pdf", ".txt", ".md"}
PATH_KEYS = (
    "source", "source_file", "data", "data_file", "dataset", "dataset_path",
    "input", "input_path", "file", "material", "material_path", "table", "table_path",
)


def _walk_strings(obj: Any) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.extend(_walk_strings(v))
            if isinstance(v, str):
                out.append((str(k), v))
            elif isinstance(v, dict):
                for ik in ("path", "file", "filename", "file_path", "url"):
                    if isinstance(v.get(ik), str):
                        out.append(("%s.%s" % (k, ik), v[ik]))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.extend(_walk_strings(v))
            if isinstance(v, str):
                out.append(("[%d]" % i, v))
    elif isinstance(obj, str):
        out.append(("", obj))
    return out


def _looks_like_path(value: str) -> bool:
    v = value.strip()
    if not v:
        return False
    if v.startswith(("/", "./", "../", "C:", "D:", "file:")):
        return True
    return "/" in v or "\\" in v


def _candidate_bases(value: str, case_file: Path) -> List[Path]:
    v = value.strip()
    if v.startswith("file:"):
        v = v[5:]
    raw = Path(v).expanduser()
    bases: List[Path] = []
    if raw.is_absolute():
        bases.append(raw)
    elif _looks_like_path(v) or raw.suffix.lower() in DATA_EXTS:
        bases.extend([(case_file.parent / raw).resolve(), raw.resolve(),
                      (Path("/input") / raw).resolve(), (case_file.parent.parent / raw).resolve()])
    seen, out = set(), []
    for b in bases:
        if str(b) not in seen:
            seen.add(str(b))
            out.append(b)
    return out


def _scan_directory(root: Path, sources: List[Path]) -> None:
    if not root.is_dir():
        return
    try:
        for p in sorted(root.rglob("*")):
            if p.is_file() and p.suffix.lower() in DATA_EXTS and p.name != "case.json":
                sources.append(p)
    except Exception:  # noqa: BLE001
        pass


def probe_case(case: Dict[str, Any], case_file: Path) -> Dict[str, Any]:
    case_id = case.get("case_id") or case.get("caseId") or case.get("id")
    contract = case.get("output_contract") or case.get("outputContract") or {}
    if not isinstance(contract, dict):
        contract = {"value": contract}
    strings = _walk_strings(case)
    sources: List[Path] = []
    for key, value in strings:
        lk = key.lower()
        for p in _candidate_bases(value, case_file):
            if any(t in lk for t in PATH_KEYS) and p.suffix.lower() in DATA_EXTS and p.exists():
                sources.append(p)
    for _, value in strings:
        for p in _candidate_bases(value, case_file):
            if p.suffix.lower() in DATA_EXTS and p.exists() and p != case_file:
                sources.append(p)
    if not sources:
        for root in (case_file.parent, Path("/input"), Path("/app/work")):
            _scan_directory(root, sources)
    seen, uniq = set(), []
    for p in sources:
        if str(p) not in seen:
            seen.add(str(p))
            uniq.append(str(p))
    return {
        "case_id": str(case_id) if case_id is not None else None,
        "output_contract": contract,
        "source_candidates": uniq,
        "probed_at": utc_now(),
    }


def _extract_chart_params(case: Dict[str, Any], case_file: Path) -> Dict[str, Any]:
    """从 case.json 提取绘图参数：chart_type / title / 列 / config 路径等。

    平台案例可能在顶层或 task/input/params/request/workorder 容器里给出。
    config 若为相对路径按 case 目录解析。命令行显式参数优先于这里的值。
    """
    out: Dict[str, Any] = {}
    containers = [case]
    for k in ("task", "input", "params", "request", "workorder", "work_order"):
        if isinstance(case.get(k), dict):
            containers.append(case[k])
    for block in containers:
        if block.get("chart_type") or block.get("chartType"):
            out["chart_type"] = str(block.get("chart_type") or block.get("chartType"))
        for key in ("title", "x_label", "y_label", "xLabel", "yLabel", "label_column",
                    "error_column", "style_preset", "notes"):
            if block.get(key) is not None:
                out[key.replace("Label", "_label")] = block[key]
        for key in ("value_columns", "columns"):
            if isinstance(block.get(key), list):
                out["value_columns"] = [str(x) for x in block[key]]
        for key in ("config", "chart_config", "config_file"):
            if isinstance(block.get(key), str):
                for p in _candidate_bases(block[key], case_file):
                    if p.exists() and p.suffix.lower() == ".json":
                        out["config"] = str(p)
                        break
        for key in ("annotations", "vocab"):
            if isinstance(block.get(key), (str, dict)):
                val = block[key]
                if isinstance(val, str):
                    for p in _candidate_bases(val, case_file):
                        if p.exists():
                            out[key] = str(p)
                            break
                else:
                    out[key] = val
        # 编辑指令：字符串（文件）或内嵌 list/dict
        for key in ("instructions", "edit_instructions", "edits"):
            val = block.get(key)
            if isinstance(val, str):
                for p in _candidate_bases(val, case_file):
                    if p.exists():
                        out[key] = str(p)
                        break
            elif isinstance(val, (list, dict)):
                out[key] = val
    return out


def _copy_artifacts(run_dir: Path, out_dir: Path) -> List[str]:
    names = ("dataset.json", "chart_spec.json", "deck_spec_edited.json", "figure.svg",
             "figure.pdf", "export_report.json", "validation.json", "evidence_map.json",
             "verification.json", "version_log.json", "run.log", "edit_report.json",
             "revision_diff.json", "compare_report.json")
    copied = []
    for name in names:
        src = run_dir / name
        if src.exists():
            shutil.copy2(src, out_dir / name)
            copied.append(name)
    render = run_dir / "render"
    if render.is_dir():
        dst = out_dir / "render"
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(render, dst)
        copied.append("render/")
    rev = run_dir / "revisions"
    if rev.is_dir():
        dst = out_dir / "revisions"
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(rev, dst)
        copied.append("revisions/")
    return copied


ARTIFACT_MAP = {
    "editable_source": "figure.svg", "editable": "figure.svg", "svg": "figure.svg",
    "source": "figure.svg", "vector": "figure.svg", "editable_file": "figure.svg",
    "png": "render/figure.png", "preview": "render/figure.png", "preview_png": "render/figure.png",
    "render": "render/figure.png", "rendered_png": "render/figure.png",
    "pdf": "figure.pdf", "export_pdf": "figure.pdf", "rendered_pdf": "figure.pdf",
    "evidence": "evidence_map.json", "evidence_map": "evidence_map.json",
    "source_mapping": "evidence_map.json", "provenance": "evidence_map.json",
    "source_data_mapping": "evidence_map.json", "chart_spec": "chart_spec.json",
    "spec": "chart_spec.json", "dataset": "dataset.json", "data": "dataset.json",
    "validation": "validation.json", "check": "validation.json", "self_check": "validation.json",
    "annotation_check": "validation.json", "verification": "verification.json",
    "export_report": "export_report.json", "export_check": "export_report.json",
    "version_log": "version_log.json", "trace": "version_log.json",
    "edit_report": "edit_report.json", "revision_diff": "revision_diff.json",
    "diff": "revision_diff.json", "versions": "revisions/", "snapshots": "revisions/",
}


def _infer_target(key: str, value: Any) -> Optional[str]:
    lk = str(key).lower()
    if lk in ARTIFACT_MAP:
        return ARTIFACT_MAP[lk]
    for token, target in (
        ("svg", "figure.svg"), ("editable", "figure.svg"), ("vector", "figure.svg"),
        ("png", "render/figure.png"), ("preview", "render/figure.png"), ("render", "render/figure.png"),
        ("pdf", "figure.pdf"), ("evidence", "evidence_map.json"), ("mapping", "evidence_map.json"),
        ("provenance", "evidence_map.json"), ("source", "figure.svg"),
        ("spec", "chart_spec.json"), ("dataset", "dataset.json"), ("data", "dataset.json"),
        ("valid", "validation.json"), ("check", "validation.json"), ("annotat", "validation.json"),
        ("export", "export_report.json"), ("version", "version_log.json"), ("trace", "version_log.json"),
        ("diff", "revision_diff.json"), ("edit", "edit_report.json"), ("revis", "revisions/"),
    ):
        if token in lk:
            return target
    text = json.dumps(value, ensure_ascii=False).lower()
    for suf, target in ((".svg", "figure.svg"), (".png", "render/figure.png"),
                        (".pdf", "figure.pdf"), (".json", "evidence_map.json"), (".md", "version_log.json")):
        if suf in text:
            return target
    return None


def _fill_contract(contract: Dict[str, Any], run_dir: Path, out_dir: Path) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    def exists(t: str) -> bool:
        return (run_dir / t).exists() or (out_dir / t).exists()
    for key, value in contract.items():
        target = _infer_target(key, value)
        if isinstance(value, dict) and "path" in value:
            out = dict(value)
            if target:
                out["path"] = target
            out["status"] = "present" if target and exists(target) else "missing"
            result[key] = out
        elif isinstance(value, dict):
            out = dict(value)
            if target:
                out["path"] = target
                out["status"] = "present" if exists(target) else "missing"
            result[key] = out
        elif isinstance(value, str) and value.strip():
            result[key] = target if target else value
        else:
            result[key] = value
    for key, target in ARTIFACT_MAP.items():
        if key not in result and ((run_dir / target).exists() or (out_dir / target).exists()):
            result[key] = target
    return result


def _refresh_contract_status(result: Dict[str, Any], out_dir: Path) -> None:
    for value in result.values():
        if isinstance(value, dict) and "path" in value and "status" in value:
            value["status"] = "present" if (out_dir / str(value["path"])).exists() else "missing"


def run(args: argparse.Namespace) -> Dict[str, Any]:
    case_file = Path(args.case_json).resolve()
    out_dir = Path(args.out_dir).resolve()
    work_dir = Path(args.work_dir).resolve() if args.work_dir else out_dir / "_work"
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    case = read_json(case_file, {}) or {}
    if not isinstance(case, dict):
        raise RuntimeError("case.json 顶层不是对象")
    probe = probe_case(case, case_file)
    write_json(out_dir / "case_probe.json", probe)

    case_id = args.case_id or probe["case_id"]
    source = args.source or (probe["source_candidates"][0] if probe["source_candidates"] else None)
    result: Dict[str, Any] = {
        "case_id": case_id, "status": "running",
        "output_contract": probe["output_contract"],
        "sources": [], "uncertainty": [], "change_records": [],
        "case_probe": str(out_dir / "case_probe.json"),
        "created_at": utc_now(),
    }
    if not source or not Path(source).exists():
        result["status"] = "failed"
        result["uncertainty"].append("未能识别源数据路径；请用 --source 指定实际文件")
        result["probed"] = probe
        write_json(out_dir / "result.json", result)
        raise FileNotFoundError("源数据未识别：%s" % probe["source_candidates"])

    result["input"] = {"source": str(Path(source).resolve()), "source_sha256": sha256_file(source),
                       "chart_type": args.chart_type, "style_preset": args.style_preset}
    result["sources"] = [
        {"kind": "source_data", "path": str(Path(source).resolve()), "sha256": sha256_file(source)},
        {"kind": "case", "path": str(case_file), "sha256": sha256_file(case_file)},
    ]

    params = _extract_chart_params(case, case_file)
    # 命令行显式值优先；否则用 case.json 提取值
    chart_type = args.chart_type if args.chart_type != "bar" else params.get("chart_type", "bar")
    cmd = [sys.executable, str(SCRIPTS / "run_pipeline.py"),
           "--source", str(Path(source).resolve()), "--out-dir", str(work_dir),
           "--chart-type", str(chart_type), "--case-id", str(case_id) if case_id else ""]
    if params.get("config"):
        cmd += ["--config", params["config"]]
    style = args.style_preset if args.style_preset != "default" else params.get("style_preset")
    if style and style != "default":
        cmd += ["--style-preset", str(style)]
    title = args.title or params.get("title")
    if title:
        cmd += ["--title", str(title)]
    for key, flag in (("x_label", "--x-label"), ("y_label", "--y-label"),
                      ("label_column", "--label-column"), ("error_column", "--error-column")):
        val = params.get(key)
        if val:
            cmd += [flag, str(val)]
    if params.get("value_columns"):
        cmd += ["--value-columns"] + [str(x) for x in params["value_columns"]]
    annotations = args.annotations or params.get("annotations")
    if annotations:
        p = Path(annotations)
        cmd += ["--annotations", str(p.resolve() if p.exists() else p)]
    vocab = args.vocab or params.get("vocab")
    if vocab:
        p = Path(vocab)
        cmd += ["--vocab", str(p.resolve() if p.exists() else p)]

    # 编辑指令：命令行 > case.json 内嵌 dict/list > case.json 路径
    instr = args.instructions
    if not instr:
        for k in ("instructions", "edit_instructions", "edits"):
            if params.get(k):
                instr = params[k]
                break
    if isinstance(instr, (dict, list)):
        # 内嵌编辑指令写成 JSON 文件供流水线读取
        f = work_dir / "_case_instructions.json"
        write_json(f, instr)
        instr = str(f)
    if instr:
        cmd += ["--instructions", str(Path(instr).resolve())]
    elif args.skip_edit:
        cmd += ["--skip-edit"]
    if args.skip_export:
        cmd += ["--skip-export"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=880, check=False)
        result["pipeline_returncode"] = proc.returncode
        result["pipeline_stdout_tail"] = (proc.stdout or "")[-1200:]
        result["pipeline_stderr_tail"] = (proc.stderr or "")[-1200:]
    except Exception as e:  # noqa: BLE001
        result["status"] = "failed"
        result["uncertainty"].append("流水线执行异常：%s" % e)
        write_json(out_dir / "result.json", result)
        raise

    copied = _copy_artifacts(work_dir, out_dir)
    result["artifacts_copied"] = copied
    result.update(_fill_contract(probe["output_contract"], work_dir, out_dir))
    result["spec_path"] = "chart_spec.json"
    result["result_json_status_from_pipeline"] = read_json(work_dir / "verification.json", {}).get("overall", "unknown")

    for name, desc in (
        ("evidence_map.json", "图元→源字段/行号证据映射"),
        ("validation.json", "标注/数值/可编辑性真校验"),
        ("version_log.json", "脚本/配置哈希与步骤耗时"),
        ("figure.svg", "可编辑矢量源（图元带源数据属性）"),
        ("compare_report.json", "使用增益客观对照（naive 基线 vs Skill 产物）"),
    ):
        if (out_dir / name).exists():
            result["change_records"].append(desc)
    if (out_dir / "edit_report.json").exists():
        ed = read_json(out_dir / "edit_report.json", {}) or {}
        result["edit_applied"] = ed.get("applied", 0)
        result["edit_rejected"] = ed.get("rejected", 0)
        result["change_records"].append("edit_report.json（按指令编辑记录）")
        result["change_records"].append("revision_diff.json / revisions/（逐版本 diff 与快照）")

    _refresh_contract_status(result, out_dir)
    result["status"] = "completed" if (out_dir / "figure.svg").exists() else "partial"
    if result["status"] != "completed":
        result["uncertainty"].append("可编辑 SVG 未生成，交付不完整")
    write_json(out_dir / "result.json", result)
    print("[harbor_run] status=%s case_id=%s out=%s" % (result["status"], case_id, out_dir))
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Harbor 运行时入口（科研数据图表）")
    ap.add_argument("--case-json", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--work-dir")
    ap.add_argument("--source", help="手动指定源数据")
    ap.add_argument("--case-id")
    ap.add_argument("--chart-type", default="bar")
    ap.add_argument("--style-preset", default="default")
    ap.add_argument("--title")
    ap.add_argument("--instructions", help="手动指定编辑指令 JSON")
    ap.add_argument("--annotations")
    ap.add_argument("--vocab")
    ap.add_argument("--skip-edit", action="store_true")
    ap.add_argument("--skip-export", action="store_true")
    args = ap.parse_args(argv)
    res = run(args)
    return 0 if res["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
