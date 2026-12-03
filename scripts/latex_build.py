#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""latex_build.py — 可复现的 LaTeX 构建编排器 (纯标准库, 依赖系统 TeX 发行版)。

功能:
  1. 自动找主文件、自动选引擎 (ctex/fontspec/xeCJK → xelatex, magic comment 优先)
  2. 多轮编译: 引擎 → bibtex/biber (如有文献) → 引擎 … 直到交叉引用收敛或达到最大轮数
  3. 每轮日志用 log_doctor 解析成结构化问题 (文件/行号/根因/修复建议)
  4. 记录环境 (引擎版本、宏包可用性、字体、命令序列) 以便他人复现
  5. 输出 build_report.json + build/run.log; 退出码: 0 成功, 1 有错误, 2 环境问题(引擎缺失等)

用法:
  python3 latex_build.py PROJECT_DIR [--main main.tex] [--engine auto|pdflatex|xelatex|lualatex]
                         [--bib auto|bibtex|biber|none] [--max-passes 4] [--timeout 180]
                         [--budget 600] [--outdir build] [--report build_report.json] [--quiet]
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import log_doctor  # noqa: E402
except Exception:  # pragma: no cover
    log_doctor = None

ENGINES = ["pdflatex", "xelatex", "lualatex"]
MAGIC_RE = re.compile(r"^\s*%\s*!\s*(?:TeX|tex)\s+(?:program|root|program=)\s*=?\s*(\w+)", re.M)
DOCCLASS_RE = re.compile(r"\\documentclass(?:\[[^\]]*\])?\{([^}]+)\}")
XETEX_HINTS = [r"\\usepackage(\[[^\]]*\])?\{[^}]*\b(fontspec|xeCJK|ctex|polyglossia|ucharclasses|ucharin)\b",
               r"\\set(main|sans|mono|CJKmain)font", r"\\documentclass(\[[^\]]*\])?\{ctex",
               r"\\usepackage(\[[^\]]*\])?\{[^}]*\bctex\b"]
INPUT_RE = re.compile(r"\\(?:input|include)\{([^}]+)\}")
GRAPHICS_RE = re.compile(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}")
BIBTEX_RE = re.compile(r"\\bibliography\{([^}]+)\}")
ADDBIB_RE = re.compile(r"\\addbibresource(?:\[[^\]]*\])?\{([^}]+)\}")
BIBLATEX_RE = re.compile(r"\\usepackage(?:\[([^\]]*)\])?\{[^}]*\bbiblatex\b[^}]*\}")
USEPACKAGE_RE = re.compile(r"\\usepackage(?:\[([^\]]*)\])?\{([^}]+)\}")
OUTPUT_RE = re.compile(r"Output written on\s+.*?\((\d+)\s+pages?(?:,\s*(\d+)\s+bytes)?\)")
RERUN_RE = re.compile(r"Rerun to get cross-references right|Label\(s\) may have changed|Citation\(s\) may have changed|rerunfilecheck|Rerun LaTeX")


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run(cmd, cwd, timeout, env=None):
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=timeout, env=env)
        out = p.stdout.decode("utf-8", errors="replace")
        return {"cmd": " ".join(cmd), "exit_code": p.returncode, "seconds": round(time.time() - t0, 2), "output": out, "timeout": False}
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode("utf-8", errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        return {"cmd": " ".join(cmd), "exit_code": -1, "seconds": round(time.time() - t0, 2), "output": out + "\n[TIMEOUT after %ss]" % timeout, "timeout": True}
    except FileNotFoundError:
        return {"cmd": " ".join(cmd), "exit_code": 127, "seconds": 0.0, "output": "executable not found", "timeout": False, "missing": True}


def tool_available(name):
    return shutil.which(name) is not None


def tool_version(name):
    r = run([name, "--version"], cwd=".", timeout=20)
    return (r["output"].splitlines() or [""])[0].strip()


def find_main(project, main=None):
    """定位主 .tex: --main > 唯一含 \\documentclass 的文件 > main.tex/paper.tex > 唯一的 .tex"""
    tex_files = []
    for root, dirs, files in os.walk(project):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("build", "output")]
        for f in files:
            if f.endswith(".tex"):
                tex_files.append(os.path.join(root, f))
    if main:
        p = os.path.join(project, main)
        if os.path.isfile(p):
            return p
        for t in tex_files:
            if os.path.basename(t) == main:
                return t
        raise FileNotFoundError("main not found: %s" % main)
    with_class = []
    for t in tex_files:
        try:
            with open(t, "r", encoding="utf-8", errors="replace") as f:
                if DOCCLASS_RE.search(f.read()):
                    with_class.append(t)
        except OSError:
            pass
    if len(with_class) == 1:
        return with_class[0]
    for name in ("main.tex", "paper.tex", "manuscript.tex", "article.tex", "report.tex", "thesis.tex", "document.tex"):
        for t in with_class or tex_files:
            if os.path.basename(t) == name:
                return t
    # 多个候选: 排除被其他文件 \input 的
    included = set()
    for t in tex_files:
        try:
            with open(t, "r", encoding="utf-8", errors="replace") as f:
                for m in INPUT_RE.finditer(f.read()):
                    included.add(os.path.normpath(os.path.join(os.path.dirname(t), m.group(1) + ".tex")))
                    included.add(os.path.normpath(os.path.join(os.path.dirname(t), m.group(1))))
        except OSError:
            pass
    cand = [t for t in with_class if os.path.normpath(t) not in included]
    if len(cand) >= 1:
        return cand[0]
    if tex_files:
        return sorted(tex_files)[0]
    raise FileNotFoundError("no .tex file found under %s" % project)


def read(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def read_project_text(project, main_path):
    """主文件 + 其 \\input/\\include 的子文件 (一层递归) 的文本, 用于探测引擎/宏包."""
    texts = [read(main_path)]
    seen = {os.path.normpath(main_path)}
    for m in INPUT_RE.finditer(texts[0]):
        cand = [os.path.join(os.path.dirname(main_path), m.group(1) + ".tex"), os.path.join(os.path.dirname(main_path), m.group(1))]
        for c in cand:
            if os.path.isfile(c) and os.path.normpath(c) not in seen:
                seen.add(os.path.normpath(c))
                texts.append(read(c))
                break
    return "\n".join(texts)


def choose_engine(text, requested="auto"):
    if requested != "auto":
        return requested, "user"
    m = MAGIC_RE.search(text)
    if m:
        name = m.group(1).lower()
        name = {"xetex": "xelatex", "luatex": "lualatex", "pdftex": "pdflatex", "latex": "pdflatex"}.get(name, name)
        if name in ENGINES:
            return name, "magic comment"
    for pat in XETEX_HINTS:
        if re.search(pat, text):
            return "xelatex", "source uses fontspec/xeCJK/ctex/polyglossia"
    return "pdflatex", "default (no XeTeX-only packages)"


def bib_info(text, main_dir):
    """返回 (backend, bib_files, style): backend ∈ bibtex|biber|none"""
    files = []
    for m in BIBTEX_RE.finditer(text):
        for name in m.group(1).split(","):
            name = name.strip()
            if name:
                files.append(name if name.endswith(".bib") else name + ".bib")
    for m in ADDBIB_RE.finditer(text):
        name = m.group(1).strip()
        if name:
            files.append(name if name.endswith(".bib") else name + ".bib")
    m = BIBLATEX_RE.search(text)
    if m:
        opts = (m.group(1) or "").replace(" ", "")
        backend = "bibtex" if "backend=bibtex" in opts else "biber"
    else:
        backend = "bibtex" if files else "none"
    if not files:
        return "none", [], None
    style = None
    ms = re.search(r"\\bibliographystyle\{([^}]+)\}", text)
    if ms:
        style = ms.group(1)
    return backend, sorted(set(files)), style


def packages_used(text):
    pkgs = []
    for m in USEPACKAGE_RE.finditer(text):
        for p in m.group(2).split(","):
            p = p.strip()
            if p and p not in pkgs:
                pkgs.append(p)
    return pkgs


def package_availability(pkgs):
    res = {}
    if not tool_available("kpsewhich"):
        return {"_note": "kpsewhich not available", "checked": {}}
    for p in pkgs:
        base = p.split("=")[0].strip()
        if not base:
            continue
        r = run(["kpsewhich", base + ".sty"], cwd=".", timeout=15)
        res[base] = "ok" if r["exit_code"] == 0 and r["output"].strip() else "MISSING"
    return res


def graphics_missing(project, main_path, text):
    missing = []
    for m in GRAPHICS_RE.finditer(text):
        name = m.group(1).strip()
        cands = [name] + [name + ext for ext in (".pdf", ".png", ".jpg", ".jpeg", ".eps")]
        if not any(os.path.isfile(os.path.join(os.path.dirname(main_path), c)) or os.path.isfile(os.path.join(project, c)) for c in cands):
            missing.append(name)
    return sorted(set(missing))


def parse_output_line(log_text):
    # .log 在 79 列处折行, 先拼成一行再匹配
    m = OUTPUT_RE.search(log_text.replace("\n", ""))
    if m:
        return int(m.group(1)), (int(m.group(2)) if m.group(2) else None)
    return None, None


def build(project, main=None, engine="auto", bib="auto", max_passes=4, timeout=180, budget=600,
          outdir="build", report="build_report.json", quiet=False, extra_args=None):
    project = os.path.abspath(project)
    rep = {"started_at": now_iso(), "project": project, "ok": False, "status": "started", "passes": [],
           "issues": [], "environment": {}, "fix_suggestions": []}
    log_lines = []

    def say(s):
        log_lines.append(s)
        if not quiet:
            print(s)

    try:
        main_path = find_main(project, main)
    except FileNotFoundError as e:
        rep["status"] = "failed"
        rep["error"] = str(e)
        say("[latex_build] ERROR: %s" % e)
        return finish(rep, report, project, outdir, log_lines, 2)
    rep["main"] = os.path.relpath(main_path, project)
    text = read_project_text(project, main_path)
    engine, reason = choose_engine(text, engine)
    if not tool_available(engine):
        alt = next((e for e in ("pdflatex", "xelatex", "lualatex") if tool_available(e)), None)
        rep["status"] = "failed"
        rep["error"] = "engine %s not available" % engine
        rep["fix_suggestions"].append("engine %s not found; available fallback: %s (install TeX Live: tlmgr/apt)" % (engine, alt))
        say("[latex_build] ERROR: engine %s not available" % engine)
        return finish(rep, report, project, outdir, log_lines, 2)
    backend, bib_files, bib_style = bib_info(text, os.path.dirname(main_path))
    if bib != "auto":
        backend = bib
    if backend == "biber" and not tool_available("biber"):
        rep["warnings_env"] = ["biber not available but biblatex (default backend=biber) is used"]
        rep["fix_suggestions"].append("biber 未安装: 安装 biber (tlmgr install biber / apt install biber), 或 \\usepackage[backend=bibtex]{biblatex} 并使用 bibtex 兼容样式")
        backend_actual = "biber(missing)"
    else:
        backend_actual = backend
    pkgs = packages_used(text)
    rep["engine"] = {"name": engine, "version": tool_version(engine), "reason": reason}
    rep["bib"] = {"backend": backend_actual, "files": bib_files, "style": bib_style,
                  "files_exist": {b: os.path.isfile(os.path.join(os.path.dirname(main_path), b)) for b in bib_files}}
    rep["environment"] = {"texlive": texlive_version(), "packages_used": pkgs, "package_availability": package_availability(pkgs),
                          "graphics_missing": graphics_missing(project, main_path, text),
                          "tools": {t: tool_available(t) for t in ("pdflatex", "xelatex", "lualatex", "bibtex", "biber", "kpsewhich", "pdftotext", "pdfinfo")}}
    say("[latex_build] main=%s engine=%s (%s) bib=%s packages=%d" % (rep["main"], engine, reason, backend_actual, len(pkgs)))
    for p, st in rep["environment"]["package_availability"].items():
        if st == "MISSING":
            rep["fix_suggestions"].append("宏包 %s 未安装 (kpsewhich 无结果): 安装或替换" % p)
    for g in rep["environment"]["graphics_missing"]:
        rep["fix_suggestions"].append("图片文件缺失: %s" % g)
    for b, ex in rep["bib"]["files_exist"].items():
        if not ex:
            rep["fix_suggestions"].append("参考文献文件缺失: %s" % b)

    build_dir = os.path.join(project, outdir)
    os.makedirs(build_dir, exist_ok=True)
    job = os.path.splitext(os.path.basename(main_path))[0]
    jobdir = os.path.dirname(main_path)
    env = dict(os.environ)
    env.setdefault("max_print_line", "1000")
    start = time.time()
    passes = []
    bib_done = False
    converged = False
    last_err = 0

    def do_engine(tag):
        cmd = [engine, "-interaction=nonstopmode", "-file-line-error", "-no-shell-escape"] + (extra_args or []) + [os.path.basename(main_path)]
        r = run(cmd, cwd=jobdir, timeout=timeout, env=env)
        log_path = os.path.join(build_dir, "%s.log" % tag)
        with open(log_path, "w", encoding="utf-8") as f:
            f.write(r["output"])
        # 引擎 .log 比 stdout 更完整
        real_log = os.path.join(jobdir, job + ".log")
        log_text = read(real_log) if os.path.isfile(real_log) else r["output"]
        parsed = log_doctor.parse_log(log_text) if log_doctor else {"issues": [], "stats": {}}
        pages, size = parse_output_line(log_text)
        rerun = bool(RERUN_RE.search(log_text))
        return r, parsed, pages, size, rerun, log_path

    def do_bib(tag):
        tool = "biber" if backend == "biber" else "bibtex"
        if not tool_available(tool):
            return {"cmd": tool, "exit_code": 127, "output": "%s not available" % tool, "seconds": 0}
        arg = job if tool == "bibtex" else job
        r = run([tool, arg], cwd=jobdir, timeout=timeout, env=env)
        blg = os.path.join(jobdir, job + ".blg")
        r["bib_issues"] = (log_doctor.parse_bib_log(read(blg), tool) if (log_doctor and os.path.isfile(blg)) else {"issues": []})["issues"]
        with open(os.path.join(build_dir, "%s.blg" % tag), "w", encoding="utf-8") as f:
            f.write(read(blg) + "\n" + r["output"])
        return r

    for n in range(1, max_passes + 1):
        if time.time() - start > budget:
            rep["fix_suggestions"].append("超过时间预算 %.0fs, 停止编译" % budget)
            break
        r, parsed, pages, size, rerun, log_path = do_engine("pass%d" % n)
        st = parsed["stats"]
        say("[latex_build] pass %d: exit=%d errors=%d warnings=%d pages=%s rerun=%s (%.1fs)" % (
            n, r["exit_code"], st["errors"], st["warnings"], pages, rerun, r["seconds"]))
        passes.append({"step": "engine", "tag": "pass%d" % n, "cmd": r["cmd"], "exit_code": r["exit_code"], "seconds": r["seconds"],
                       "timeout": r["timeout"], "errors": st["errors"], "warnings": st["warnings"], "pages": pages,
                       "undefined_refs": st.get("undefined_refs", []), "undefined_citations": st.get("undefined_citations", []),
                       "rerun_needed": rerun, "log": os.path.relpath(log_path, project), "issues": parsed["issues"]})
        last_err = st["errors"]
        rep["pages"], rep["pdf_bytes"] = pages, size
        if r["exit_code"] == 127:
            rep["status"] = "failed"
            rep["error"] = "engine executable missing"
            break
        if st["errors"] > 0 and r["exit_code"] != 0:
            break  # 有错误: 先修复再谈收敛
        # 文献
        if backend in ("bibtex", "biber") and not bib_done and (parsed["stats"].get("undefined_citations") or bib_files):
            b = do_bib("bib")
            passes.append({"step": "bib", "tag": "bib", "cmd": b["cmd"], "exit_code": b["exit_code"], "seconds": b["seconds"],
                           "issues": b.get("bib_issues", [])})
            bib_done = True
            say("[latex_build] %s: exit=%d issues=%d" % (b["cmd"], b["exit_code"], len(b.get("bib_issues", []))))
            continue  # 文献后再跑引擎
        if rerun and n < max_passes:
            continue
        if not rerun:
            converged = True
            break

    rep["passes"] = passes
    rep["converged"] = converged
    rep["engine_passes"] = sum(1 for p in passes if p["step"] == "engine")
    rep["bib_passes"] = sum(1 for p in passes if p["step"] == "bib")
    all_issues = []
    for p in passes:
        all_issues.extend(p.get("issues", []))
    rep["issues"] = all_issues
    last_engine = next((p for p in reversed(passes) if p["step"] == "engine"), None)
    if last_engine:
        rep["final_errors"] = last_engine["errors"]
        rep["final_warnings"] = last_engine["warnings"]
        rep["undefined_refs"] = last_engine["undefined_refs"]
        rep["undefined_citations"] = last_engine["undefined_citations"]
        rep["rerun_needed"] = last_engine["rerun_needed"]
    pdf = os.path.join(jobdir, job + ".pdf")
    rep["pdf"] = os.path.relpath(pdf, project) if os.path.isfile(pdf) else None
    rep["wall_time_s"] = round(time.time() - start, 2)
    if rep["pdf"] and (last_engine or {}).get("errors", 1) == 0 and not rep.get("rerun_needed"):
        rep["ok"] = True
        rep["status"] = "success" if converged else "success_with_rerun_warning"
    elif rep["pdf"]:
        rep["status"] = "partial"  # 生成了 PDF 但有错误/未收敛
    else:
        rep["status"] = "failed"
    for it in all_issues:
        if it["kind"] == "error" and it.get("primary"):
            rep["fix_suggestions"].insert(0, "优先修复: %s @%s:%s → %s" % (it["message"], it.get("file"), it.get("line"), it["fix"]))
            break
    if rep.get("undefined_refs"):
        rep["fix_suggestions"].append("未定义 \\ref: %s → 补 \\label 或改键名" % ", ".join(rep["undefined_refs"][:10]))
    if rep.get("undefined_citations"):
        rep["fix_suggestions"].append("未解析 \\cite: %s → 核对 .bib key 并运行 %s" % (", ".join(rep["undefined_citations"][:10]), backend_actual))
    return finish(rep, report, project, outdir, log_lines, 0 if rep["ok"] else (1 if rep["pdf"] else 1))


def texlive_version():
    for cmd in (["tlmgr", "--version"], ["pdflatex", "--version"]):
        r = run(cmd, cwd=".", timeout=20)
        m = re.search(r"(TeX Live \d{4}[^)\n]*)", r["output"])
        if m:
            return m.group(1).strip()
    return "unknown"


def finish(rep, report, project, outdir, log_lines, code):
    rep["finished_at"] = now_iso()
    rep["exit_code_hint"] = code
    try:
        bdir = os.path.join(project, outdir)
        os.makedirs(bdir, exist_ok=True)
        with open(os.path.join(bdir, "run.log"), "a", encoding="utf-8") as f:
            f.write("\n".join(log_lines) + "\n")
        if report:
            rp = os.path.abspath(report)
            os.makedirs(os.path.dirname(rp), exist_ok=True)
            with open(rp, "w", encoding="utf-8") as f:
                json.dump(rep, f, ensure_ascii=False, indent=2)
    except OSError as e:
        print("[latex_build] warning: cannot write report: %s" % e, file=sys.stderr)
    if not rep.get("ok"):
        for s in rep.get("fix_suggestions", [])[:5]:
            print("[latex_build] SUGGEST: " + s)
    return code


def main(argv=None):
    ap = argparse.ArgumentParser(description="Reproducible multi-pass LaTeX build with structured diagnostics.")
    ap.add_argument("project")
    ap.add_argument("--main")
    ap.add_argument("--engine", default="auto", choices=["auto"] + ENGINES)
    ap.add_argument("--bib", default="auto", choices=["auto", "bibtex", "biber", "none"])
    ap.add_argument("--max-passes", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--budget", type=int, default=600)
    ap.add_argument("--outdir", default="build")
    ap.add_argument("--report", default="build_report.json")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    return build(a.project, a.main, a.engine, a.bib, a.max_passes, a.timeout, a.budget, a.outdir, a.report, a.quiet)


if __name__ == "__main__":
    sys.exit(main())
