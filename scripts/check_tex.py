#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_tex.py — LaTeX 源码静态检查 (无需编译), 用于在编译前后快速定位结构性问题。

检查项:
  brace      花括号配对 (忽略注释与转义)
  env        \\begin/\\end 环境配对 (忽略 verbatim/lstlisting 内容)
  input      \\input/\\include 文件是否存在
  graphics   \\includegraphics 文件是否存在
  bib        \\cite 键是否都在 .bib 中; .bib 文件是否存在; \\bibliographystyle 是否缺失
  ref        \\ref/\\eqref/\\cref/\\autoref 是否都有 \\label; 重复 \\label
  required   模板必填项 (--require title,author,abstract,keywords,...)
  numbers    正文数字是否可追溯到材料 (--sources 目录 / --facts facts.json)  [提示级]

用法:
  python3 check_tex.py PROJECT [--main main.tex] [--sources DIR ...] [--facts facts.json]
                       [--require title,author,abstract] [--json check_report.json] [--quiet]
退出码: 0 无硬错误; 1 有硬错误 (括号/环境/文件/引用)
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from latex_build import find_main, read  # noqa: E402

COMMENT_RE = re.compile(r"(?<!\\)%.*$")
VERBATIM_ENVS = {"verbatim", "verbatim*", "lstlisting", "Verbatim", "BVerbatim", "LVerbatim", "minted", "comment"}
ENV_RE = re.compile(r"\\(begin|end)\{([^}]+)\}")
INPUT_RE = re.compile(r"\\(?:input|include)(?:\[[^\]]*\])?\{([^}]+)\}")
GRAPHICS_RE = re.compile(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}")
LABEL_RE = re.compile(r"\\label\{([^}]+)\}")
REF_RE = re.compile(r"\\(?:ref|eqref|autoref|pageref|cref|Cref|vref|nameref)\*?\{([^}]+)\}")
CITE_RE = re.compile(r"\\(?:cite|citep|citet|citealp|citealt|citeauthor|citeyear|citeyearpar|parencite|textcite|autocite|citep\*|citet\*|footcite|smartcite|textcites|cites|citetext|nocite)\*?(?:\[[^\]]*\])*\{([^}]+)\}")
BIB_KEY_RE = re.compile(r"^@\s*(\w+)\s*\{\s*([^,\s]+)\s*,", re.M)
BIB_FILE_RE = re.compile(r"\\bibliography\{([^}]+)\}|\\addbibresource(?:\[[^\]]*\])?\{([^}]+)\}")
USEPACKAGE_RE = re.compile(r"\\usepackage(?:\[([^\]]*)\])?\{([^}]+)\}")
DOCCLASS_RE = re.compile(r"\\documentclass(?:\[([^\]]*)\])?\{([^}]+)\}")
REQUIRED_PATTERNS = {
    "title": r"\\title\*?\{[^}]*\S[^}]*\}",
    "author": r"\\author\{[^}]*\S[^}]*\}",
    "date": r"\\date\{[^}]*\S[^}]*\}",
    "abstract": r"\\begin\{abstract\}[\s\S]*?\S[\s\S]*?\\end\{abstract\}",
    "keywords": r"\\keywords\{[^}]*\S[^}]*\}",
    "maketitle": r"\\maketitle",
    "bibliography": r"\\bibliography\{|\\printbibliography|\\begin\{thebibliography\}",
}
# 各文档类常见必填项 (提示用, 以模板说明为准)
TEMPLATE_HINTS = {
    "IEEEtran": ["title", "author", "abstract", "maketitle", "bibliography"],
    "elsarticle": ["title", "author", "abstract", "keywords", "bibliography"],
    "acmart": ["title", "author", "abstract", "keywords", "maketitle", "bibliography"],
    "revtex4-2": ["title", "author", "abstract", "keywords", "maketitle", "bibliography"],
    "llncs": ["title", "author", "abstract", "keywords", "maketitle", "bibliography"],
    "article": ["title", "author", "maketitle"],
    "ctexart": ["title", "author", "maketitle"],
    "report": ["title", "author", "maketitle"],
    "book": ["title", "author"],
}
NUM_RE = re.compile(r"(?<![\w.])[+\-−]?\d+(?:[.,]\d+)*(?:\s?%|\\%|\\,?\\si\{[^}]*\}|~?[a-zA-Zμ]{1,4})?")
SKIP_LINE_RE = re.compile(r"^\s*(%|\\documentclass|\\usepackage|\\RequirePackage|\\setlength|\\geometry|\\newcommand|\\renewcommand|\\definecolor|\\pagestyle|\\thispagestyle|\\includegraphics|\\label|\\bibliographystyle|\\graphicspath|\\captionsetup|\\hypersetup|\\ctexset|\\setmainfont|\\setCJK|\\linespread|\\vspace|\\hspace|\\setcounter)")


def strip_comments(text):
    return "\n".join(COMMENT_RE.sub("", ln) for ln in text.splitlines())


def split_verbatim(text):
    """返回 (code_text, verbatim_blocks). 用状态机跳过 verbatim 类环境."""
    out = []
    blocks = []
    cur_env = None
    buf = []
    for ln in text.splitlines():
        if cur_env:
            if re.search(r"\\end\{%s\}" % re.escape(cur_env), ln):
                blocks.append("\n".join(buf))
                buf = []
                cur_env = None
                out.append("")
            else:
                buf.append(ln)
            continue
        m = re.search(r"\\begin\{(verbatim\*?|lstlisting|Verbatim|BVerbatim|LVerbatim|minted|comment)\}", ln)
        if m:
            cur_env = m.group(1)
            out.append("")
            continue
        out.append(ln)
    if buf:
        blocks.append("\n".join(buf))
    return "\n".join(out), blocks


def brace_balance(code):
    depth = 0
    min_depth = 0
    line_of_min = None
    for i, ln in enumerate(code.splitlines(), 1):
        j = 0
        while j < len(ln):
            c = ln[j]
            if c == "\\":
                j += 2
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth < min_depth:
                    min_depth, line_of_min = depth, i
            j += 1
    return depth, line_of_min


def env_balance(code):
    stack = []
    errors = []
    for i, ln in enumerate(code.splitlines(), 1):
        for m in ENV_RE.finditer(ln):
            kind, name = m.group(1), m.group(2).strip()
            if kind == "begin":
                stack.append((name, i))
            else:
                if not stack:
                    errors.append({"line": i, "env": name, "problem": "\\end{%s} without \\begin" % name})
                elif stack[-1][0] != name:
                    errors.append({"line": i, "env": name, "problem": "\\begin{%s} (line %d) ended by \\end{%s}" % (stack[-1][0], stack[-1][1], name)})
                    stack.pop()
                else:
                    stack.pop()
    for name, ln in stack:
        errors.append({"line": ln, "env": name, "problem": "\\begin{%s} never closed" % name})
    return errors


def expand(project, main_path):
    """主文件 + 递归 \\input 子文件; 返回 [(path, text)]"""
    result = []
    seen = set()

    def rec(path, depth=0):
        key = os.path.normpath(path)
        if key in seen or depth > 6:
            return
        seen.add(key)
        text = read(path)
        result.append((path, text))
        for m in INPUT_RE.finditer(text):
            name = m.group(1).strip()
            for cand in (name if name.endswith(".tex") else name + ".tex", name):
                p = os.path.join(os.path.dirname(path), cand)
                if os.path.isfile(p):
                    rec(p, depth + 1)
                    break
    rec(main_path)
    return result


def parse_bib_keys(path):
    keys = {}
    for m in BIB_KEY_RE.finditer(read(path)):
        if m.group(1).lower() not in ("string", "comment", "preamble"):
            keys[m.group(2)] = m.group(1)
    return keys


def check_numbers(code_files, sources_text, facts_values):
    """正文数字追溯: 返回不可追溯的数字列表 (提示级)."""
    norm = lambda s: re.sub(r"\s+", "", s.replace("−", "-").replace(",", ""))
    src_norm = norm(sources_text)
    facts_norm = {norm(str(v)) for v in facts_values}
    unverified = []
    for path, text in code_files:
        code = strip_comments(text)
        body = code.split("\\begin{document}", 1)[-1] if "\\begin{document}" in code else ""
        for i, ln in enumerate(body.splitlines(), 1):
            if not ln.strip() or SKIP_LINE_RE.match(ln):
                continue
            for m in NUM_RE.finditer(ln):
                tok = m.group(0).strip()
                digits = re.sub(r"[^\d.\-]", "", tok).lstrip("+-")
                if not digits or digits in ("0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10"):
                    continue  # 小整数过于常见, 不逐一核对
                key = norm(digits)
                if key in src_norm or any(key in f or f in key and len(f) >= 3 for f in facts_norm):
                    continue
                unverified.append({"file": os.path.basename(path), "line": i, "number": tok, "snippet": ln.strip()[:120]})
    # 去重
    seen, out = set(), []
    for u in unverified:
        k = (u["file"], u["number"])
        if k not in seen:
            seen.add(k)
            out.append(u)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Static checks for LaTeX projects.")
    ap.add_argument("project")
    ap.add_argument("--main")
    ap.add_argument("--sources", nargs="*", default=[], help="材料目录/文件 (txt, md, pdf 已转文本), 用于数字追溯")
    ap.add_argument("--facts", help="facts.json: [{value, source, note}]")
    ap.add_argument("--require", default="", help="逗号分隔的必填项, 如 title,author,abstract")
    ap.add_argument("--json", default="check_report.json")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    project = os.path.abspath(a.project)
    rep = {"project": project, "ok": True, "hard_errors": [], "soft_warnings": [], "info": {}}
    try:
        main_path = find_main(project, a.main)
    except FileNotFoundError as e:
        rep["ok"] = False
        rep["hard_errors"].append({"code": "NO_MAIN", "message": str(e)})
        main_path = None
    files = expand(project, main_path) if main_path else []
    rep["info"]["files_checked"] = [os.path.relpath(p, project) for p, _ in files]
    all_code = ""
    main_text = files[0][1] if files else ""
    dc = DOCCLASS_RE.search(strip_comments(main_text))
    docclass = dc.group(2).strip() if dc else None
    rep["info"]["documentclass"] = docclass
    rep["info"]["packages"] = []
    for m in USEPACKAGE_RE.finditer(strip_comments(main_text)):
        for p in m.group(2).split(","):
            p = p.strip()
            if p and p not in rep["info"]["packages"]:
                rep["info"]["packages"].append(p)

    labels, refs, cites = {}, {}, {}
    for path, text in files:
        rel = os.path.relpath(path, project)
        code = strip_comments(text)
        code_nv, _ = split_verbatim(code)
        all_code += code_nv + "\n"
        d, lmin = brace_balance(code_nv)
        if d != 0 or lmin:
            rep["hard_errors"].append({"code": "BRACE_UNBALANCED", "file": rel, "line": lmin, "message": "花括号不配对 (净深度 %d%s)" % (d, ", 首次多出 } 在第 %s 行" % lmin if lmin else "")})
        for e in env_balance(code_nv):
            rep["hard_errors"].append({"code": "ENV_MISMATCH", "file": rel, "line": e["line"], "message": e["problem"]})
        base = os.path.dirname(path)
        for m in INPUT_RE.finditer(code):
            name = m.group(1).strip()
            cands = (name if name.endswith(".tex") else name + ".tex", name)
            if not any(os.path.isfile(os.path.join(base, c)) or os.path.isfile(os.path.join(project, c)) for c in cands):
                rep["hard_errors"].append({"code": "MISSING_INPUT", "file": rel, "message": "\\input 文件不存在: %s" % name})
        for m in GRAPHICS_RE.finditer(code):
            name = m.group(1).strip()
            cands = [name] + [name + ext for ext in (".pdf", ".png", ".jpg", ".jpeg", ".eps")]
            if not any(os.path.isfile(os.path.join(base, c)) or os.path.isfile(os.path.join(project, c)) for c in cands):
                rep["hard_errors"].append({"code": "MISSING_GRAPHICS", "file": rel, "message": "图片不存在: %s" % name})
        for m in LABEL_RE.finditer(code_nv):
            labels.setdefault(m.group(1).strip(), []).append(rel)
        for m in REF_RE.finditer(code_nv):
            for k in m.group(1).split(","):
                refs.setdefault(k.strip(), []).append(rel)
        for m in CITE_RE.finditer(code_nv):
            for k in m.group(1).split(","):
                cites.setdefault(k.strip(), []).append(rel)

    # 参考文献
    bib_files = []
    for m in BIB_FILE_RE.finditer(all_code):
        for name in (m.group(1) or m.group(2) or "").split(","):
            name = name.strip()
            if name:
                bib_files.append(name if name.endswith(".bib") else name + ".bib")
    bib_keys = {}
    bib_missing = []
    base = os.path.dirname(main_path) if main_path else project
    for b in sorted(set(bib_files)):
        p = os.path.join(base, b)
        if os.path.isfile(p):
            bib_keys.update(parse_bib_keys(p))
        else:
            bib_missing.append(b)
            rep["hard_errors"].append({"code": "MISSING_BIB_FILE", "message": ".bib 文件不存在: %s" % b})
    rep["info"]["bib_files"] = sorted(set(bib_files))
    rep["info"]["bib_entries"] = len(bib_keys)
    undef_cites = sorted(k for k in cites if k not in bib_keys) if (bib_keys or bib_missing) else []
    if cites and not bib_files and "\\begin{thebibliography}" not in all_code:
        rep["hard_errors"].append({"code": "NO_BIB", "message": "正文有 \\cite 但未找到 \\bibliography/\\addbibresource/thebibliography"})
    for k in undef_cites:
        rep["hard_errors"].append({"code": "UNDEF_CITE", "message": "\\cite{%s} 在 .bib 中不存在" % k, "used_in": sorted(set(cites[k]))})
    unused = sorted(k for k in bib_keys if k not in cites)
    if unused:
        rep["soft_warnings"].append({"code": "UNUSED_BIB_ENTRIES", "message": "未被引用的 .bib 条目: %s" % ", ".join(unused[:10])})
    # 引用
    undef_refs = sorted(k for k in refs if k not in labels)
    for k in undef_refs:
        rep["hard_errors"].append({"code": "UNDEF_REF", "message": "\\ref{%s} 无对应 \\label" % k, "used_in": sorted(set(refs[k]))})
    dup = {k: v for k, v in labels.items() if len(v) > 1}
    for k, v in dup.items():
        rep["hard_errors"].append({"code": "MULTI_LABEL", "message": "\\label{%s} 重复定义于 %s" % (k, ", ".join(v))})
    for k in sorted(k for k in labels if k not in refs):
        rep["soft_warnings"].append({"code": "UNUSED_LABEL", "message": "\\label{%s} 未被引用" % k})
    rep["info"]["labels"], rep["info"]["refs"], rep["info"]["cites"] = len(labels), len(refs), len(cites)

    # 必填项
    required = [r.strip() for r in a.require.split(",") if r.strip()]
    if not required and docclass:
        required = TEMPLATE_HINTS.get(docclass, [])
    missing_req = []
    for r in required:
        pat = REQUIRED_PATTERNS.get(r)
        if pat and not re.search(pat, strip_comments(main_text), re.S):
            missing_req.append(r)
            rep["hard_errors"].append({"code": "REQUIRED_FIELD_MISSING", "message": "模板必填项缺失: %s (documentclass=%s)" % (r, docclass)})
    rep["info"]["required_checked"] = required

    # 数字追溯 (提示)
    sources_text = ""
    for s in a.sources:
        if os.path.isdir(s):
            for root, _, fs in os.walk(s):
                for f in fs:
                    if f.endswith((".txt", ".md", ".tex", ".json", ".csv")):
                        sources_text += read(os.path.join(root, f)) + "\n"
        elif os.path.isfile(s):
            sources_text += read(s) + "\n"
    facts_values = []
    if a.facts and os.path.isfile(a.facts):
        try:
            for item in json.load(open(a.facts, encoding="utf-8")):
                if isinstance(item, dict) and "value" in item:
                    facts_values.append(item["value"])
        except (ValueError, OSError):
            pass
    if sources_text or facts_values:
        unv = check_numbers(files, sources_text, facts_values)
        rep["info"]["numbers_unverified"] = unv
        if unv:
            rep["soft_warnings"].append({"code": "NUMBERS_UNVERIFIED", "message": "%d 个数字未在材料/事实清单中找到, 请核对来源或标记为推算值" % len(unv)})
    else:
        rep["info"]["numbers_unverified"] = "skipped (no --sources/--facts)"
    rep["ok"] = not rep["hard_errors"]
    rp = os.path.abspath(a.json)
    os.makedirs(os.path.dirname(rp), exist_ok=True)
    with open(rp, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
    if not a.quiet:
        print("[check_tex] documentclass=%s files=%d labels=%d refs=%d cites=%d bib_entries=%d → 硬错误 %d, 提示 %d  (报告: %s)" % (
            docclass, len(files), len(labels), len(refs), len(cites), len(bib_keys), len(rep["hard_errors"]), len(rep["soft_warnings"]), rp))
        for e in rep["hard_errors"]:
            print("  ERROR %s: %s%s" % (e["code"], e.get("file", "") + (":%s " % e["line"] if e.get("line") else " "), e["message"]))
        for w in rep["soft_warnings"]:
            print("  WARN  %s: %s" % (w["code"], w["message"]))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
