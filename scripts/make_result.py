#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_result.py — 按 case.json 的 output_contract 组装并校验 /app/output/result.json。

result.json 结构:
  case_id, status (complete|partial|failed), generated_at, task(摘要),
  <output_contract 的每个字段>  ← 值来自 --fields fields.json (优先) 或按字段名自动填充
  artifacts        输出目录中的产物清单 (路径, 类型, 字节)
  sources          事实-来源映射 (--facts facts.json 的摘要)
  changes          修改记录 (--changes changes.md/json)
  uncertainties    不确定项 / 材料缺口 / 需人工确认 (--uncertainties 或自动收集)
  build            编译报告摘要 (--build build_report.json)
  checks           静态检查摘要 (--check check_report.json)
  environment      引擎/宏包/字体版本 (来自 build 报告)

fields.json 示例 (字段名与 output_contract 一致; 值可为字符串或文件路径, 路径存在时会读取文本):
  {"draft_tex": "/app/output/main.tex", "fact_sources": "/app/output/facts.json", "changes": "/app/output/CHANGES.md"}

用法:
  python3 make_result.py --case /input/case.json --output-dir /app/output [--fields fields.json]
      [--facts facts.json] [--changes CHANGES.md] [--uncertainties UNCERTAINTIES.md]
      [--build build_report.json] [--check check_report.json] [--status auto|complete|partial|failed]
      [--result /app/output/result.json]
退出码: 0 全部契约字段非空; 1 有契约字段缺失 (仍会写出 result.json, 标记 _missing_fields)
"""
import argparse
import glob
import json
import os
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from latex_inventory import extract_contract  # noqa: E402

FIELD_DEFAULTS = [
    (r"fact|evidence|provenance|source_map|sourc(es|ing)$", "facts"),
    (r"tex$|source_code|sourcecode|draft|manuscript|article|document|artifact|deliverable", "tex_files"),
    (r"change|diff|revision|history|record|log", "changes"),
    (r"uncertain|gap|limit|manual|confirm|todo|open", "uncertainties"),
    (r"build|compile|compilation|run|command|reproduc", "build"),
    (r"pdf$|preview|render", "pdf"),
    (r"status|state", "status"),
    (r"note|summary|report|description|method", "notes"),
]
UNC_RE = re.compile(r"TODO|TBD|待确认|待补|需人工|人工确认|未确认|无法判断|材料不足|不确定|\[?\?\]?", re.I)


def read_text(p):
    if not p:
        return None
    try:
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def load_json(p):
    if not p:
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def resolve(v):
    if isinstance(v, str) and os.path.isfile(v):
        t = read_text(v)
        return {"file": v, "content": t if len(t) < 20000 else t[:20000] + "...[truncated]"}
    return v


def collect_uncertainties(paths, tex_files):
    out = []
    for p in paths:
        t = read_text(p) if p and os.path.isfile(p) else None
        if t:
            for ln in t.splitlines():
                if ln.strip():
                    out.append(ln.strip()[:300])
    for tf in tex_files:
        t = read_text(tf) or ""
        for i, ln in enumerate(t.splitlines(), 1):
            if "%" in ln and UNC_RE.search(ln.split("%", 1)[1]):
                out.append("%s:%d: %s" % (os.path.basename(tf), i, ln.split("%", 1)[1].strip()[:200]))
    # 去重保序
    seen, res = set(), []
    for x in out:
        if x not in seen:
            seen.add(x)
            res.append(x)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description="Assemble and validate result.json against output_contract.")
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--output-dir", default="/app/output")
    ap.add_argument("--fields")
    ap.add_argument("--facts")
    ap.add_argument("--changes")
    ap.add_argument("--uncertainties")
    ap.add_argument("--build")
    ap.add_argument("--check")
    ap.add_argument("--status", default="auto", choices=["auto", "complete", "partial", "failed"])
    ap.add_argument("--task-md", default=None, help="任务说明 task.md (用于摘要)")
    ap.add_argument("--result", default=None)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)

    case = load_json(a.case) or {}
    contract, ckey = extract_contract(case)
    if contract is None:
        # 常见兜底: 任意顶层列表/字典中含 "name" 的项
        for k, v in case.items():
            if isinstance(v, (list, dict)) and k not in ("materials", "files", "inputs"):
                contract, ckey = extract_contract({k: v}) if k not in CONTRACT_KEYS_SKIP else (None, None)
                if contract:
                    break
    case_id = case.get("case_id") or case.get("id") or case.get("caseId") or os.path.basename(os.path.dirname(os.path.abspath(a.case)))
    out_dir = os.path.abspath(a.output_dir)
    os.makedirs(out_dir, exist_ok=True)
    fields = load_json(a.fields) or {}

    tex_files = sorted(glob.glob(os.path.join(out_dir, "**", "*.tex"), recursive=True))
    pdf_files = sorted(glob.glob(os.path.join(out_dir, "**", "*.pdf"), recursive=True))
    facts = load_json(a.facts) if a.facts else None
    if facts is None:
        for cand in ("facts.json", "fact_sources.json", "sources.json"):
            p = os.path.join(out_dir, cand)
            if os.path.isfile(p):
                facts = load_json(p)
                if facts is not None:
                    break
    build = load_json(a.build) if a.build and os.path.isfile(a.build) else None
    check = load_json(a.check) if a.check and os.path.isfile(a.check) else None
    changes_text = read_text(a.changes) if a.changes else None
    if changes_text is None:
        changes_text = read_text(os.path.join(out_dir, "CHANGES.md"))

    # 状态推断
    status = a.status
    if status == "auto":
        if build is None and not tex_files:
            status = "failed"
        elif build and build.get("ok") and (check is None or check.get("ok", True)):
            status = "complete"
        elif tex_files:
            status = "partial"
        else:
            status = "failed"

    auto_values = {
        "tex_files": [{"file": os.path.relpath(t, out_dir), "lines": (read_text(t) or "").count("\n")} for t in tex_files],
        "facts": facts if facts is not None else {"note": "facts.json not provided", "file": None},
        "changes": changes_text if changes_text is not None else {"note": "CHANGES.md not provided"},
        "uncertainties": collect_uncertainties([a.uncertainties, os.path.join(out_dir, "UNCERTAINTIES.md")], tex_files),
        "build": ({"ok": build.get("ok"), "status": build.get("status"), "engine": build.get("engine"), "pages": build.get("pages"),
                   "engine_passes": build.get("engine_passes"), "bib_passes": build.get("bib_passes"), "final_errors": build.get("final_errors"),
                   "final_warnings": build.get("final_warnings"), "undefined_refs": build.get("undefined_refs"), "undefined_citations": build.get("undefined_citations"),
                   "rerun_needed": build.get("rerun_needed"), "pdf": build.get("pdf"), "fix_suggestions": build.get("fix_suggestions", []),
                   "report_file": a.build if a.build and os.path.isfile(a.build) else None} if build else {"note": "build report not provided"}),
        "pdf": [{"file": os.path.relpath(p, out_dir), "bytes": os.path.getsize(p)} for p in pdf_files],
        "status": status,
        "notes": "",
    }
    if a.task_md and os.path.isfile(a.task_md):
        auto_values["notes"] = (read_text(a.task_md) or "")[:1500]

    result = {"case_id": case_id, "status": status, "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if contract:
        result["_contract_key"] = ckey
        for f in contract:
            name = f["name"]
            if name in fields:
                val = resolve(fields[name])
            else:
                val = None
                for pat, key in FIELD_DEFAULTS:
                    if re.search(pat, name, re.I):
                        val = auto_values.get(key)
                        break
            result[name] = val
    else:
        result["_note"] = "output_contract not found in case.json; common fields filled from output dir"
        for k in ("tex_files", "facts", "changes", "uncertainties", "build", "pdf", "notes"):
            result[k] = auto_values[k]
    result["artifacts"] = [{"file": os.path.relpath(p, out_dir), "bytes": os.path.getsize(p)} for p in sorted(glob.glob(os.path.join(out_dir, "**", "*"), recursive=True)) if os.path.isfile(p)]
    result["sources"] = (facts if isinstance(facts, list) else auto_values["facts"])
    result["changes"] = auto_values["changes"]
    result["uncertainties"] = auto_values["uncertainties"]
    result["build"] = auto_values["build"]
    if check:
        result["checks"] = {"ok": check.get("ok"), "hard_errors": check.get("hard_errors", [])[:20], "soft_warnings": check.get("soft_warnings", [])[:20]}
    if build and build.get("environment"):
        result["environment"] = build["environment"]

    missing = []
    if contract:
        for f in contract:
            v = result.get(f["name"])
            if v is None or v == "" or v == [] or v == {} or (isinstance(v, dict) and v.get("note", "").startswith(("facts", "build", "CHANGES"))):
                missing.append(f["name"])
    result["_missing_fields"] = missing
    result_path = a.result or os.path.join(out_dir, "result.json")
    with open(result_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    if not a.quiet:
        print("[make_result] case_id=%s status=%s 契约字段=%d 缺失=%d → %s" % (case_id, status, len(contract or []), len(missing), result_path))
        for f in contract or []:
            v = result.get(f["name"])
            shown = json.dumps(v, ensure_ascii=False)[:80] if not isinstance(v, str) else v[:80]
            print("  %-28s %s %s" % (f["name"], "✗" if f["name"] in missing else "✓", shown))
        if missing:
            print("  缺失字段: %s  → 请补齐后重新运行 (可通过 --fields fields.json 提供值)" % ", ".join(missing))
    return 1 if missing else 0


CONTRACT_KEYS_SKIP = {"materials", "files", "inputs", "resources", "task", "instruction", "description"}

if __name__ == "__main__":
    sys.exit(main())
