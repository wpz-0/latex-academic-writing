#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""latex_inventory.py — 盘点案例输入目录 (/input), 为写作与编译提供事实清单和环境信息。

输出 (JSON + 摘要):
  files        所有文件 (路径, 大小, 类型)
  case         case.json 的关键字段 (case_id, 任务, 体裁/受众/格式约束, output_contract)
  texts        从 PDF/md/txt 提取的文本 (写入 --work-dir/text/, 供写作时引用页码/段落)
  templates    检测到的文档类/模板文件 (.cls/.sty) 及其路径
  tex          现有 .tex 工程的结构 (documentclass, 宏包, 引擎提示, 参考文献后端)
  fonts        源码中 fontspec/xeCJK 指定的字体及系统是否可用 (fc-match)
  packages     源码使用的宏包是否已安装 (kpsewhich)

用法:
  python3 latex_inventory.py /input --work-dir /app/work [--json inventory.json] [--quiet]
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from latex_build import read, run, tool_available  # noqa: E402

DOCCLASS_RE = re.compile(r"\\documentclass(?:\[([^\]]*)\])?\{([^}]+)\}")
USEPACKAGE_RE = re.compile(r"\\usepackage(?:\[([^\]]*)\])?\{([^}]+)\}")
FONT_RE = re.compile(r"\\set(?:CJK)?(?:main|sans|mono|CJKmain|CJKsans|CJKmono)font(?:\[[^\]]*\])?\{([^}]+)\}")
NEWFONT_RE = re.compile(r"\\newfontfamily\\?\w+(?:\[[^\]]*\])?\{([^}]+)\}")
CJK_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]")
CONTRACT_KEYS = ("output_contract", "outputContract", "output_schema", "outputSchema", "required_outputs", "requiredOutputs",
                 "deliverables", "result_fields", "resultFields", "outputs", "contract", "expected_outputs", "expectedOutputs")
TEXT_EXT = (".md", ".txt", ".tex", ".bib", ".json", ".csv", ".yaml", ".yml", ".bbl")


def classify(path):
    ext = os.path.splitext(path)[1].lower()
    return {".tex": "tex", ".bib": "bib", ".cls": "template", ".sty": "template", ".bst": "template", ".cfg": "template",
            ".pdf": "pdf", ".png": "image", ".jpg": "image", ".jpeg": "image", ".eps": "image", ".svg": "image",
            ".md": "text", ".txt": "text", ".json": "json", ".csv": "data", ".xlsx": "data", ".zip": "archive"}.get(ext, "other")


def extract_contract(case):
    """从 case.json 中找出 output_contract 字段列表 (兼容多种命名/形状)."""
    if not isinstance(case, dict):
        return None, None
    for k in CONTRACT_KEYS:
        if k in case and case[k]:
            v = case[k]
            fields = []
            if isinstance(v, list):
                for item in v:
                    if isinstance(item, str):
                        fields.append({"name": item})
                    elif isinstance(item, dict):
                        name = item.get("name") or item.get("field") or item.get("key") or item.get("id")
                        if name:
                            fields.append({"name": name, "description": item.get("description") or item.get("requirement") or item.get("desc"),
                                           "required": item.get("required", True), "type": item.get("type")})
            elif isinstance(v, dict):
                if "fields" in v and isinstance(v["fields"], list):
                    return extract_contract({"output_contract": v["fields"]})[1], k
                for name, desc in v.items():
                    fields.append({"name": name, "description": desc if isinstance(desc, str) else json.dumps(desc, ensure_ascii=False)})
            return fields, k
    return None, None


def pdf_to_text(pdf, out_txt):
    if not tool_available("pdftotext"):
        return "pdftotext not available"
    r = run(["pdftotext", "-layout", "-enc", "UTF-8", pdf, out_txt], cwd=".", timeout=120)
    return "ok" if r["exit_code"] == 0 else r["output"][:200]


def pdf_pages(pdf):
    if not tool_available("pdfinfo"):
        return None
    r = run(["pdfinfo", pdf], cwd=".", timeout=30)
    m = re.search(r"Pages:\s+(\d+)", r["output"])
    return int(m.group(1)) if m else None


def font_available(name):
    if not tool_available("fc-match"):
        return "unknown"
    r = run(["fc-match", "-f", "%{family}\n", name], cwd=".", timeout=20)
    fam = (r["output"].splitlines() or [""])[0]
    return "ok" if fam and name.split(",")[0].strip().lower() in fam.lower() else "fallback→%s" % fam


def main(argv=None):
    ap = argparse.ArgumentParser(description="Inventory of a LaTeX writing case input directory.")
    ap.add_argument("input", nargs="?", default="/input")
    ap.add_argument("--work-dir", default="/app/work")
    ap.add_argument("--json", default=None)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    inp = os.path.abspath(a.input)
    rep = {"input": inp, "files": [], "case": None, "contract": None, "contract_key": None, "templates": [], "tex": None,
           "texts": {}, "fonts": {}, "packages": {}, "notes": []}
    if not os.path.isdir(inp):
        rep["notes"].append("input dir not found: %s" % inp)
        inp = None
    if inp:
        for root, dirs, files in os.walk(inp):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            for f in sorted(files):
                p = os.path.join(root, f)
                rep["files"].append({"path": os.path.relpath(p, inp), "bytes": os.path.getsize(p), "type": classify(p)})
        text_dir = os.path.join(a.work_dir, "text")
        os.makedirs(text_dir, exist_ok=True)
        all_tex = ""
        for item in rep["files"]:
            p = os.path.join(inp, item["path"])
            if item["type"] == "template":
                rep["templates"].append(item["path"])
            elif item["type"] == "json" and os.path.basename(item["path"]).lower() in ("case.json", "task.json", "input.json"):
                try:
                    rep["case"] = json.load(open(p, encoding="utf-8"))
                except ValueError as e:
                    rep["notes"].append("cannot parse %s: %s" % (item["path"], e))
            elif item["type"] == "pdf":
                out = os.path.join(text_dir, os.path.splitext(os.path.basename(p))[0] + ".txt")
                st = pdf_to_text(p, out)
                rep["texts"][item["path"]] = {"text_file": out if st == "ok" else None, "pages": pdf_pages(p), "status": st,
                                              "chars": os.path.getsize(out) if st == "ok" and os.path.isfile(out) else 0}
            elif item["type"] == "text":
                out = os.path.join(text_dir, os.path.basename(p) + ".txt")
                try:
                    shutil.copyfile(p, out)
                    rep["texts"][item["path"]] = {"text_file": out, "chars": os.path.getsize(p)}
                except OSError:
                    pass
            elif item["type"] == "tex":
                all_tex += read(p) + "\n"
        if rep["case"] is not None:
            rep["contract"], rep["contract_key"] = extract_contract(rep["case"])
            rep["case_id"] = rep["case"].get("case_id") or rep["case"].get("id") or rep["case"].get("caseId")
        if all_tex:
            code = "\n".join(re.sub(r"(?<!\\)%.*$", "", ln) for ln in all_tex.splitlines())
            dc = DOCCLASS_RE.search(code)
            pkgs = []
            for m in USEPACKAGE_RE.finditer(code):
                for q in m.group(2).split(","):
                    q = q.strip()
                    if q and q not in pkgs:
                        pkgs.append(q)
            rep["tex"] = {"documentclass": dc.group(2) if dc else None, "options": (dc.group(1) if dc else None),
                          "packages": pkgs, "has_cjk": bool(CJK_RE.search(code)),
                          "uses_fontspec": bool(re.search(r"fontspec|xeCJK|\\setmainfont|\\setCJKmainfont", code)),
                          "bib": ("biblatex" if "biblatex" in pkgs else ("bibtex" if "\\bibliography{" in code else None)),
                          "line_count": all_tex.count("\n")}
            for m in list(FONT_RE.finditer(code)) + list(NEWFONT_RE.finditer(code)):
                rep["fonts"][m.group(1).strip()] = font_available(m.group(1).strip())
            if tool_available("kpsewhich"):
                for q in pkgs:
                    r = run(["kpsewhich", q + ".sty"], cwd=".", timeout=15)
                    rep["packages"][q] = "ok" if r["exit_code"] == 0 and r["output"].strip() else "MISSING"
            else:
                rep["notes"].append("kpsewhich not available; package availability unknown")
        rep["tools"] = {t: tool_available(t) for t in ("pdflatex", "xelatex", "lualatex", "bibtex", "biber", "kpsewhich", "pdftotext", "pdfinfo", "fc-match")}
    out = a.json or os.path.join(a.work_dir, "inventory.json")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
    if not a.quiet:
        print("[inventory] 输入目录: %s  文件 %d 个 → %s" % (inp, len(rep["files"]), out))
        for it in rep["files"]:
            print("  - %-40s %8d B  %s" % (it["path"], it["bytes"], it["type"]))
        if rep.get("case_id") is not None:
            print("[inventory] case_id = %s" % rep["case_id"])
        if rep["contract"] is not None:
            print("[inventory] output_contract (%s): %s" % (rep["contract_key"], ", ".join(f["name"] for f in rep["contract"])))
        else:
            print("[inventory] 未在 case.json 中识别 output_contract → 请手动阅读 case.json 并在 result.json 中覆盖其全部字段")
        if rep["tex"]:
            t = rep["tex"]
            print("[inventory] tex 工程: documentclass=%s 宏包=%d CJK=%s fontspec=%s bib=%s" % (t["documentclass"], len(t["packages"]), t["has_cjk"], t["uses_fontspec"], t["bib"]))
            miss = [k for k, v in rep["packages"].items() if v == "MISSING"]
            if miss:
                print("[inventory] 缺失宏包: %s" % ", ".join(miss))
        for f, st in rep["fonts"].items():
            if st != "ok":
                print("[inventory] 字体 %s: %s" % (f, st))
        for p, t in rep["texts"].items():
            print("[inventory] 文本 %s → %s (%s 页, %s 字符)" % (p, t.get("text_file"), t.get("pages", "-"), t.get("chars", 0)))
        for n in rep["notes"]:
            print("[inventory] 注意: %s" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
