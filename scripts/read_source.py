#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""read_source.py — 读取源数据/统计结果，归一化为带行列坐标的数据模型。

设计要点：
  1. 每个数值点都带 (row, col, sheet, field) 坐标 —— 图元可回溯到源字段/行号的基础。
  2. 支持 csv/tsv/json/xlsx(纯标准库 zip+xml)/txt/md；PDF 表格走 pypdf 抽取为文本行再解析。
  3. 保留原始单位字符串、表头、以及清洗告警（空值/量级异常/非数值），不擅自改数。
  4. 不做统计计算，只做忠实读取 + 异常标注。

输出 dataset.json:
{
  "source_file": abs path, "source_sha256": ..., "format": ..., "sheet": ...,
  "columns": ["列名", ...], "rows": [ [cell, ...], ... ],
  "cells": [ {"row":0,"col":0,"field":"列名","value":数值或null,"raw":"原始","unit":"","numeric":bool,"flags":[...]} ],
  "units_infer": {"列名": "%"|...}, "warnings": [...], "n_rows":, "n_cols":
}
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_json, sha256_file, write_json, utc_now  # noqa: E402

UNIT_RE = re.compile(r"(%\s*|％|mg|kg|g|mL|ml|L|μM|uM|nM|pg|ng|μg|ng/mL|copies|fold|mmol|mol|s\b|min\b|h\b|days?\b|岁|例|人|次|倍|℃|°C)", re.I)
NUM_RE = re.compile(r"^[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?$")


def _num(raw: str):
    r = (raw or "").strip().replace(",", "").replace("，", "")
    if NUM_RE.match(r):
        try:
            return float(r)
        except ValueError:
            return None
    # 形如 "12.3±0.5" / "12.3(0.5)" 取主值
    m = re.match(r"^([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)", r)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            return None
    return None


def _flags(raw: str, value) -> List[str]:
    f: List[str] = []
    r = (raw or "").strip()
    if r == "" or value is None:
        f.append("empty_or_non_numeric")
    if "±" in r or re.search(r"\([0-9]", r):
        f.append("has_error_bar")
    if re.search(r"[<>≥≤~]", r):
        f.append("has_inequality_or_range")
    if "-" in r and NUM_RE.match(r):
        f.append("negative_value")
    return f


def _rows_to_dataset(rows: List[List[str]], source: Path, fmt: str, sheet: Optional[str],
                     header_present: bool = True) -> Dict[str, Any]:
    rows = [[("" if c is None else str(c)) for c in r] for r in rows]
    # 丢掉全空行
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    if not rows:
        return _empty_dataset(source, fmt, sheet, ["源数据为空"])
    n_cols = max(len(r) for r in rows)
    rows = [r + [""] * (n_cols - len(r)) for r in rows]
    if header_present:
        columns = [c.strip() or ("col%d" % (i + 1)) for i, c in enumerate(rows[0])]
        body = rows[1:]
        head_row = 1
    else:
        columns = ["col%d" % (i + 1) for i in range(n_cols)]
        body = rows
        head_row = 0

    cells: List[Dict[str, Any]] = []
    warnings: List[str] = []
    units_infer: Dict[str, str] = {}
    # 先判定哪些列是"分类标签列"（数值占比低），这类列的文本不是数据异常
    label_cols = set()
    for ci, field in enumerate(columns):
        col_vals = [r[ci] for r in body]
        if col_vals and sum(1 for v in col_vals if _num(v) is not None) / len(col_vals) < 0.5:
            label_cols.add(field)
    for ri, r in enumerate(body):
        for ci, raw in enumerate(r):
            value = _num(raw)
            flags = _flags(raw, value)
            unit_m = UNIT_RE.search(raw)
            unit = unit_m.group(0).strip() if unit_m and value is not None else ""
            field = columns[ci] if ci < len(columns) else "col%d" % (ci + 1)
            if unit and field not in units_infer:
                units_infer[field] = unit
            if "empty_or_non_numeric" in flags and str(raw).strip() and field not in label_cols:
                warnings.append("row%d/%s 非数值：%s" % (ri + head_row + 1, field, str(raw)[:40]))
            cells.append({
                "row": ri + head_row + 1,  # 1-based，与电子表格行号一致
                "col": ci + 1,
                "field": field,
                "raw": str(raw),
                "value": value,
                "unit": unit,
                "numeric": value is not None,
                "flags": flags,
            })

    # 量级异常检测：同一列数值跨度 > 100 倍记告警（可能是单位混用或录入错误）
    for col in columns:
        vals = [c["value"] for c in cells if c["field"] == col and c["value"] is not None]
        if len(vals) >= 2:
            nz = [abs(v) for v in vals if v != 0]
            if not nz:
                continue
            lo, hi = min(nz), max(nz)
            if lo > 0 and hi / lo > 100:
                warnings.append("列 %s 数值量级跨度 %.0f 倍（%g~%g），疑似单位混用或录入错误" % (col, hi / lo, lo, hi))

    return {
        "source_file": str(source.resolve()),
        "source_sha256": sha256_file(source),
        "format": fmt,
        "sheet": sheet,
        "columns": columns,
        "rows": body,
        "cells": cells,
        "units_infer": units_infer,
        "warnings": warnings,
        "n_rows": len(body),
        "n_cols": n_cols,
        "header_row": head_row,
        "read_at": utc_now(),
    }


def _empty_dataset(source: Path, fmt: str, sheet: Optional[str], warnings: List[str]) -> Dict[str, Any]:
    return {
        "source_file": str(source.resolve()), "source_sha256": sha256_file(source),
        "format": fmt, "sheet": sheet, "columns": [], "rows": [], "cells": [],
        "units_infer": {}, "warnings": warnings, "n_rows": 0, "n_cols": 0,
        "header_row": 0, "read_at": utc_now(),
    }


def read_delimited(path: Path, delimiter: str) -> Dict[str, Any]:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    return _rows_to_dataset(rows, path, "csv" if delimiter == "," else "tsv", None)


def read_json_source(path: Path) -> Dict[str, Any]:
    obj = read_json(path, None)
    if obj is None:
        return _empty_dataset(path, "json", None, ["JSON 解析失败"])
    rows: List[List[str]] = []
    if isinstance(obj, dict):
        for key in ("rows", "data", "records", "values"):
            if key in obj and isinstance(obj[key], list):
                obj = obj[key]
                break
        else:
            # {col: [v1, v2, ...]} 形式
            cols = list(obj.keys())
            if cols and all(isinstance(obj[c], list) for c in cols):
                n = max(len(obj[c]) for c in cols)
                rows = [cols] + [[str(obj[c][i]) if i < len(obj[c]) else "" for c in cols] for i in range(n)]
            else:
                rows = [[str(k), str(v)] for k, v in obj.items()]
    if not rows and isinstance(obj, list):
        if obj and isinstance(obj[0], dict):
            cols = list(obj[0].keys())
            rows = [cols]
            for rec in obj:
                rows.append([str(rec.get(c, "")) for c in cols])
        else:
            rows = [[str(x)] for x in obj]
    return _rows_to_dataset(rows, path, "json", None)


def read_xlsx(path: Path, sheet_name: Optional[str] = None) -> Dict[str, Any]:
    """纯标准库读取 xlsx（zip + xml），不依赖 openpyxl。支持共享字符串。"""
    warnings: List[str] = []
    try:
        with zipfile.ZipFile(path) as z:
            shared: List[str] = []
            if "xl/sharedStrings.xml" in z.namelist():
                root = ET.fromstring(z.read("xl/sharedStrings.xml"))
                ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
                for si in root.findall(ns + "si"):
                    shared.append("".join(t.text or "" for t in si.iter(ns + "t")))
            wb = ET.fromstring(z.read("xl/workbook.xml"))
            ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
            sheets = [(s.get("name"), s.get("sheetId")) for s in wb.iter(ns + "sheet")]
            target = sheet_name or (sheets[0][0] if sheets else None)
            sheet_path = "xl/worksheets/sheet1.xml"
            # 按 workbook 顺序对应 sheetN.xml（绝大多数场景足够）
            for idx, (nm, _) in enumerate(sheets):
                if nm == target:
                    sheet_path = "xl/worksheets/sheet%d.xml" % (idx + 1)
                    break
            root = ET.fromstring(z.read(sheet_path))
            rows: List[List[str]] = []
            for row in root.iter(ns + "row"):
                cells: List[str] = []
                for c in row.findall(ns + "c"):
                    t = c.get("t")
                    v = c.find(ns + "v")
                    isel = c.find(ns + "is")
                    if t == "s" and v is not None:
                        val = shared[int(v.text)] if v.text and int(v.text) < len(shared) else ""
                    elif t == "inlineStr" and isel is not None:
                        val = "".join(x.text or "" for x in isel.iter(ns + "t"))
                    elif v is not None:
                        val = v.text or ""
                    else:
                        val = ""
                    cells.append(val)
                rows.append(cells)
            return _rows_to_dataset(rows, path, "xlsx", target)
    except Exception as e:  # noqa: BLE001
        return _empty_dataset(path, "xlsx", sheet_name, ["XLSX 读取失败：%s" % e])


def read_pdf_table(path: Path) -> Dict[str, Any]:
    """PDF 材料：抽取文本行，按空白/制表切列；不臆造数据，只忠实抽取并告警。"""
    warnings: List[str] = []
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        lines: List[List[str]] = []
        for page in reader.pages:
            text = page.extract_text() or ""
            for ln in text.splitlines():
                parts = re.split(r"\s{2,}|\t", ln.strip())
                parts = [p.strip() for p in parts if p.strip()]
                if len(parts) >= 2:
                    lines.append(parts)
        if not lines:
            return _empty_dataset(path, "pdf", None, ["PDF 未抽取到表格文本，建议提供 CSV/XLSX 源数据"])
        warnings.append("PDF 表格来自文本抽取，列切分可能不准；请以原始数值核对后再作图")
        return _rows_to_dataset(lines, path, "pdf", None)
    except Exception as e:  # noqa: BLE001
        return _empty_dataset(path, "pdf", None, ["PDF 读取失败：%s" % e])


def read_source(path: str | Path, sheet: Optional[str] = None) -> Dict[str, Any]:
    p = Path(path).resolve()
    if not p.exists():
        return _empty_dataset(p, "missing", sheet, ["源文件不存在：%s" % p])
    suf = p.suffix.lower()
    if suf in (".csv", ".txt", ".md"):
        return read_delimited(p, ",")
    if suf == ".tsv":
        return read_delimited(p, "\t")
    if suf == ".json":
        return read_json_source(p)
    if suf in (".xlsx", ".xlsm"):
        return read_xlsx(p, sheet)
    if suf == ".pdf":
        return read_pdf_table(p)
    return _empty_dataset(p, suf.lstrip(".") or "unknown", sheet, ["不支持的格式：%s" % suf])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="读取源数据为带行列坐标的 dataset.json")
    ap.add_argument("--source", required=True, help="源数据文件（csv/tsv/json/xlsx/pdf）")
    ap.add_argument("--sheet", help="xlsx 工作表名（默认第一个）")
    ap.add_argument("--out", required=True, help="输出 dataset.json")
    args = ap.parse_args(argv)
    ds = read_source(args.source, args.sheet)
    write_json(args.out, ds)
    print("[read_source] rows=%d cols=%d cells=%d warnings=%d out=%s" %
          (ds["n_rows"], ds["n_cols"], len(ds["cells"]), len(ds["warnings"]), args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
