#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""log_doctor.py — 把 TeX / BibTeX / Biber 日志解析成结构化问题列表，定位到文件/行号并给出根因与修复建议。

用法:
  python3 log_doctor.py main.log [--json report.json] [--quiet]
  作为模块:  from log_doctor import parse_log   # 返回 dict

每个问题(issue)的字段:
  kind      error | warning | info
  code      分类码 (见 TAXONOMY / WARNINGS)
  file,line 定位 (可能为 None)
  message   原始首行信息
  context   日志上下文 (最多 6 行)
  root_cause 根因解释
  fix       可执行的修复建议
  package   相关宏包 (缺宏包时)
  token     相关命令 (Undefined control sequence 时)
  cascade   True 表示这是前一个错误的连锁反应 (如 Emergency stop)
  primary   True 表示这是本次编译的第一个错误, 应优先修复
"""
import json
import re
import sys

# ---------------------------------------------------------------------------
# 1. 命令/环境 → 宏包 (用于 "Undefined control sequence" / "Environment undefined" 的修复建议)
# ---------------------------------------------------------------------------
CS_TO_PACKAGE = {
    "\\toprule": "booktabs", "\\midrule": "booktabs", "\\bottomrule": "booktabs",
    "\\SI": "siunitx", "\\si": "siunitx", "\\num": "siunitx", "\\unit": "siunitx",
    "\\citep": "natbib", "\\citet": "natbib", "\\citeauthor": "natbib", "\\citeyear": "natbib",
    "\\autocite": "biblatex", "\\textcite": "biblatex", "\\parencite": "biblatex", "\\printbibliography": "biblatex",
    "\\includegraphics": "graphicx", "\\rotatebox": "graphicx",
    "\\textcolor": "xcolor", "\\definecolor": "xcolor",
    "\\multirow": "multirow",
    "\\captionsetup": "caption", "\\captionof": "caption",
    "\\subcaptionbox": "subcaption", "\\subref": "subcaption",
    "\\setlist": "enumitem",
    "\\href": "hyperref", "\\url": "hyperref",
    "\\cref": "cleveref", "\\Cref": "cleveref", "\\cpageref": "cleveref",
    "\\State": "algpseudocode", "\\algorithmic": "algpseudocode",
    "\\KwIn": "algorithm2e", "\\KwOut": "algorithm2e", "\\SetKwInOut": "algorithm2e",
    "\\lstset": "listings", "\\lstinputlisting": "listings",
    "\\titleformat": "titlesec", "\\titlespacing": "titlesec",
    "\\fancyhead": "fancyhdr", "\\fancyfoot": "fancyhdr", "\\fancyhf": "fancyhdr",
    "\\usetikzlibrary": "tikz", "\\tikzset": "tikz",
    "\\addplot": "pgfplots",
    "\\makecell": "makecell", "\\thead": "makecell",
    "\\tnote": "threeparttable",
    "\\newcolumntype": "array", "\\textwidth": "array",
    "\\setmainfont": "fontspec", "\\setsansfont": "fontspec",
    "\\setCJKmainfont": "xeCJK",
    "\\ctexset": "ctex",
    "\\setdefaultlanguage": "polyglossia",
    "\\selectlanguage": "babel",
    "\\enquote": "csquotes",
    "\\coloneqq": "mathtools", "\\DeclarePairedDelimiter": "mathtools",
    "\\bm": "bm", "\\boldsymbol": "bm",
    "\\textdegree": "textcomp", "\\textcelsius": "textcomp", "\\textmu": "textcomp",
    "\\ce": "mhchem",
    "\\dv": "physics", "\\pdv": "physics", "\\abs": "physics",
    "\\linenumbers": "lineno",
    "\\doublespacing": "setspace", "\\setstretch": "setspace",
    "\\sout": "ulem", "\\uline": "ulem",
    "\\xspace": "xspace",
    "\\StrSubstitute": "xstring",
    "\\ifstrequal": "etoolbox", "\\patchcmd": "etoolbox", "\\newbool": "etoolbox",
    "\\IEEEauthorblockN": "IEEEtran(文档类)",
    "\\acmJournal": "acmart(文档类)",
    "\\keywords": "revtex/elsarticle/acmart 等文档类",
    "\\affiliation": "acmart/elsarticle 等文档类",
}
ENV_TO_PACKAGE = {
    "align": "amsmath", "align*": "amsmath", "gather": "amsmath", "multline": "amsmath", "split": "amsmath",
    "subfigure": "subcaption", "algorithm": "algorithm", "algorithm2e": "algorithm2e",
    "algorithmic": "algpseudocode", "lstlisting": "listings", "tikzpicture": "tikz",
    "axis": "pgfplots", "threeparttable": "threeparttable", "tabularx": "tabularx",
    "longtable": "longtable", "H": "float(\\begin{H} 需要 \\usepackage{float})",
    "proof": "amsthm", "dcases": "mathtools", "enumerate*": "enumitem(\\begin{enumerate*} 需 shortlabels)",
}
STY_TO_TLMGR = {
    "booktabs": "booktabs", "siunitx": "siunitx", "natbib": "natbib", "biblatex": "biblatex",
    "caption": "caption", "subcaption": "caption", "multirow": "multirow", "enumitem": "enumitem",
    "cleveref": "cleveref", "algpseudocode": "algorithmicx", "algorithm": "algorithms", "algorithm2e": "algorithms",
    "titlesec": "titlesec", "fancyhdr": "fancyhdr", "tikz": "pgf", "pgfplots": "pgfplots", "makecell": "makecell",
    "threeparttable": "threeparttable", "array": "tools", "tabularx": "tools", "longtable": "tools",
    "csquotes": "csquotes", "mathtools": "mathtools", "bm": "tools", "textcomp": "latex-bin", "mhchem": "mhchem",
    "physics": "physics", "lineno": "lineno", "setspace": "setspace", "ulem": "ulem", "xstring": "xstring",
    "etoolbox": "etoolbox", "xcolor": "xcolor", "hyperref": "hyperref", "geometry": "geometry",
    "ctex": "ctex", "xeCJK": "xecjk", "fontspec": "fontspec", "polyglossia": "polyglossia", "babel": "babel",
    "microtype": "microtype", "graphicx": "graphicx", "amsmath": "amsmath", "amssymb": "amsfonts",
    "float": "float", "listings": "listings", "IEEEtran": "ieeetran", "acmart": "acmart", "elsarticle": "elsarticle",
    "revtex4-2": "revtex4-2", "revtex4-1": "revtex4-1", "llncs": "llncs", "llncsdoc": "llncs",
    "apacite": "apacite", "biblatex": "biblatex", "biber": "biber",
}

# ---------------------------------------------------------------------------
# 2. 错误分类表: (正则, code, 根因, 修复模板)
#    修复模板中的占位符: {file} {line} {pkg} {token} {name} {env}
# ---------------------------------------------------------------------------
TAXONOMY = [
    (r"File `([^']+)\.sty' not found", "MISSING_STY",
     "宏包 {pkg} 未安装, 对应 \\usepackage{{{pkg}}} 无法加载",
     "安装宏包: tlmgr install {tlmgr} (Debian/Ubuntu: apt install texlive-<collection>; 无权限时) ; "
     "或在导言区改用已安装的等价宏包并替换命令; 不要重复加 \\usepackage"),
    (r"File `([^']+)\.cls' not found", "MISSING_CLS",
     "文档类/模板文件 {pkg}.cls 不在工程目录也不在 TeX 树中",
     "把模板 .cls/.sty 放到主文件同目录 (或 \\documentclass 的路径); 确认模板文件名大小写; 不要改成其他文档类蒙混"),
    (r"LaTeX Error: Environment (\S+) undefined", "UNDEF_ENV",
     "环境 {env} 未定义: 缺宏包或拼写错误",
     "按环境名补宏包 (见 package 字段); 核对 \\begin{{...}} 拼写; 自定义环境需先 \\newenvironment"),
    (r"Undefined control sequence", "UNDEF_CS",
     "命令 {token} 未定义: 缺宏包、拼写错误或把命令写在了数学模式外",
     "若为宏包命令则补 \\usepackage{{{pkg}}} (放在导言区, 且在依赖它的宏包之前); 否则核对拼写或改为核心命令"),
    (r"LaTeX Error: Command \\?(\w+) already defined", "CMD_REDEF",
     "命令 \\{name} 被重复定义 (通常由两个宏包同时定义)",
     "删除重复的 \\newcommand, 或改用 \\providecommand / \\renewcommand; 检查宏包加载顺序"),
    (r"Option clash for package (\w+)", "OPTION_CLASH",
     "宏包 {name} 被加载两次且选项不同",
     "合并为一次 \\usepackage[opts]{{{name}}}, 把两处选项写在一起"),
    (r"Misplaced alignment tab character &", "MISPLACED_AMP",
     "& 出现在 tabular/align 之外",
     "正文中的 & 改为 \\&; 在多行公式中用 aligned/split/gathered 包裹"),
    (r"Extra alignment tab has been changed to \\cr", "EXTRA_TAB",
     "表格一行中的 & 多于列数减一",
     "检查该行列数, 或用 \\multicolumn / 增加列定义"),
    (r"Missing \$ inserted", "MISSING_DOLLAR",
     "数学符号 (_ ^ \\ 有时 %) 出现在文本模式",
     "把变量/上下标放进 $...$; 文本中的下划线用 \\_, 百分号用 \\%"),
    (r"LaTeX Error: \\begin\{(\w+\*?)\} on input line (\d+) ended by \\end\{(\w+\*?)\}", "ENV_MISMATCH",
     "环境 {env} 与 \\end{{{name}}} 不配对",
     "把 \\end{{{name}}} 改为 \\end{{{env}}}, 或检查嵌套顺序"),
    (r"Too many \}'s|Too many \{'s|Runaway argument|File ended while scanning", "BRACE_UNBALANCED",
     "花括号或参数未闭合/多闭合",
     "检查第 {line} 行附近的 { } 配对; 逐段注释定位"),
    (r"LaTeX Error: File `([^']+)' not found", "MISSING_FILE",
     "引用的文件 {pkg} 不存在 (\\input/\\includegraphics/字体文件)",
     "补齐文件并核对扩展名与路径 (建议相对主文件目录); \\includegraphics 不要写扩展名以外的路径错误"),
    (r"Font [^ ]+ (not found|cannot be found)|fontspec error: \"[^\"]+\"|The font '([^']+)' cannot be found|! fontspec Error", "MISSING_FONT",
     "系统缺少指定字体 (fontspec/xeCJK 设定的字体)",
     "fc-list 查看可用字体, 改为已安装字体 (如 Noto Serif CJK SC / FandolSong); 或安装字体后刷新 fc-cache"),
    (r"Package fontspec Warning: Font \"[^\"]+\" does not contain requested Script", "FONT_SCRIPT",
     "字体不含所需字符集 (Script), 中文/希腊字母会掉字",
     "为该字符集指定 \\setCJKmainfont / \\newfontfamily 的备用字体"),
    (r"Unicode character [^ ]+ \(U\+[0-9A-Fa-f]+\) not set up|Package inputenc Error: Unicode char", "CJK_WITH_PDFLATEX",
     "pdflatex 无法直接排版中文/特殊 Unicode 字符",
     "含中文时改用 xelatex + \\documentclass{{ctexart}} 或 xeCJK; 并删掉 \\usepackage{{inputenc}}"),
    (r"LaTeX Error: This file needs format `?(\w+)'", "ENGINE_MISMATCH",
     "源码需要另一种引擎 ({name})",
     "用 {name} 编译 (latex_build.py --engine {name}); 或删除仅该引擎支持的宏包"),
    (r"Fatal error occurred|Emergency stop", "FATAL_CASCADE",
     "致命错误后的停止, 是前一个错误的连锁结果",
     "忽略本条, 修复前一个 primary 错误后重新编译"),
    (r"Package babel Error: You haven't specified a language option|Package babel Error: Unknown option `(\w+)'", "BABEL_LANG",
     "babel 缺语言选项或语言名拼写错误",
     "\\usepackage[english]{{babel}} 写明语言; xelatex 下改用 polyglossia"),
    (r"Package geometry Error|\\geometry 需要合法长度", "GEOMETRY_OPT",
     "geometry 参数名或单位不合法",
     "核对 geometry 支持的键名 (a4paper, margin=2cm, includeheadfoot 等)"),
    (r"I can't write on file `([^']+)'", "NO_WRITE_PERM",
     "无法写入 {name}: 目录只读、文件被占用或权限不足",
     "换到可写的工作目录编译 (--outdir), 关闭正在打开该 PDF 的阅读器, 检查目录权限"),
    (r"LaTeX Error: \\usepackage before \\documentclass", "PKG_BEFORE_CLASS",
     "\\usepackage 出现在 \\documentclass 之前",
     "把所有 \\usepackage 移到 \\documentclass 之后"),
    (r"\\documenclass|LaTeX Error: Missing \\begin\{document\}", "NO_DOCUMENT",
     "导言区有错误或缺少 \\begin{{document}}",
     "检查 \\documentclass 与 \\begin{{document}} 之间是否有文本/错误命令"),
    (r"Package natbib Warning: Citation `([^']+)' on page", "UNDEF_CITE", "引用 {name} 未解析", "见 UNDEF_CITE"),
]

# 警告分类: (正则, code, 根因, 修复)
WARNINGS = [
    (r"LaTeX Warning: Reference `([^']+)' undefined on input line (\d+)", "UNDEF_REF",
     "交叉引用 {name} 无对应 \\label", "补 \\label{{{name}}} 或改正 \\ref; 新增标签后需再编译一遍"),
    (r"LaTeX Warning: Citation `([^']+)' (?:undefined|on page \d+ undefined)", "UNDEF_CITE",
     "文献引用 {name} 未解析", "确认 .bib 中存在该 key, 并运行 bibtex/biber 后再编译两遍"),
    (r"Package natbib Warning: Citation `([^']+)' on page \d+ undefined", "UNDEF_CITE",
     "文献引用 {name} 未解析", "确认 .bib 中存在该 key, 并运行 bibtex 后再编译两遍"),
    (r"Label\(s\) may have changed|Rerun to get cross-references right|Citation\(s\) may have changed", "RERUN",
     "交叉引用尚未收敛", "再运行一遍引擎, 直到该警告消失 (latex_build.py 会自动迭代)"),
    (r"Overfull \\[hv]box \((\d+(?:\.\d+)?)pt too wide\) (?:in paragraph|in alignment|detected) at lines? (\d+)", "OVERFULL_BOX",
     "第 {line} 行内容超出页面 {name}pt", "调整列宽/换行/\\linewidth, 不要用 \\resizebox 缩放掩盖; 表格可用 tabularx/small"),
    (r"LaTeX Warning: Float too large for page", "FLOAT_TOO_LARGE",
     "浮动体超过页面高度", "缩小图像 (width=0.9\\linewidth) 或拆分"),
    (r"LaTeX Font Warning: Font shape `[^']+' undefined|Some font shapes were not available", "FONT_SHAPE",
     "缺少字形, LaTeX 用替代字体", "改用可用字体或安装字体包; 不影响编译但影响版式一致性"),
    (r"LaTeX Warning: File `([^']+)' not found", "MISSING_FILE",
     "引用文件 {name} 不存在", "补齐文件或修正路径"),
    (r"pdfTeX warning: dest with the same identifier", "DUP_PAGENUM",
     "hyperref 与 \\pagenumbering 重复导致链接目标重复", "在 \\pagenumbering 切换处加 \\phantomsection 或 hyperref 选项 hypertexnames=false"),
    (r"LaTeX Warning: Label `([^']+)' multiply defined", "MULTI_LABEL",
     "同一 \\label 定义了多次", "删除或重命名重复标签"),
    (r"LaTeX Warning: There were undefined references|Package hyperref Warning: Citation `([^']+)' on page", "UNDEF_REF",
     "存在未解析引用", "查看 UNDEF_REF/UNDEF_CITE 条目并修复"),
    (r"Package hyperref Warning: Token not allowed in a PDF string", "PDF_STRING_TOKEN",
     "PDF 书签中含不被允许的命令", "\\texorpdfstring{{{cmd}}}{{{text}}} 包裹"),
]
# BibTeX .blg
BIB_WARNINGS = [
    (r"Warning--I didn't find a database entry for \"([^\"]+)\"", "BIB_MISSING_ENTRY",
     ".bib 中没有 key 为 {name} 的条目", "补全该条目, 或把 \\cite 的 key 改为存在的 key"),
    (r"I couldn't open database file ([^\s,]+)", "BIB_FILE_MISSING",
     "找不到 .bib 文件 {name}", "核对 \\bibliography{{{name}}} 与文件名/路径 (不要带 .bib 扩展名)"),
    (r"I found no \\citation commands", "BIB_NO_CITE",
     "正文没有 \\cite", "若需参考文献请添加 \\cite; 否则删除 \\bibliography"),
    (r"I found no \\bibstyle command", "BIB_NO_STYLE",
     "缺 \\bibliographystyle", "添加 \\bibliographystyle{{plain}} 或模板指定样式"),
    (r"You're missing a field name---line (\d+) of file ([^\s]+)", "BIB_FIELD_ERROR",
     ".bib 第 {line} 行字段格式错误 (缺逗号/等号)", "修正 .bib 该行"),
    (r"Warning--entry type for \"([^\"]+)\" isn't style-file defined", "BIB_TYPE_INVALID",
     "条目类型 {name} 不被 .bst 支持", "改为 @article/@inproceedings 等标准类型"),
    (r"Warning--(empty|missing) (\w+) in ([^\s]+)", "BIB_FIELD_MISSING",
     "条目缺字段", "补全 .bib 条目字段 (作者/标题/年份等)"),
    (r"^ERROR - (.*)$", "BIBER_ERROR", "Biber 运行错误: {name}", "查看 .blg 全文; 常见原因为 biber 未安装或 .bib 编码问题"),
]
BIB_ERRORS = [
    (r"I couldn't open (?:database|style) file ([^\s,]+)", "BIB_FILE_MISSING"),
    (r"I found no \\citation commands", "BIB_NO_CITE"),
    (r"^ERROR - (.*)$", "BIBER_ERROR"),
]

FATAL_CODES = {"FATAL_CASCADE"}
LINE_RE = re.compile(r"^l\.(\d+)\s?(.*)$")
FILE_LINE_RE = re.compile(r"^(\.{0,2}/?[^\s:(]+\.(?:tex|sty|cls|cfg|def|clo|bbl|aux|fd|ldf)):(\d+): (.*)$")
OPEN_FILE_RE = re.compile(r"\((\.{0,2}/[^\s()]+?\.(?:tex|sty|cls|cfg|def|clo|bbl|aux|fd|ldf)|[A-Za-z0-9_\-]+\.tex)")
CMD_RE = re.compile(r"\\[a-zA-Z@]+\*?")


def _classify_error(msg):
    for pat, code, cause, fix in TAXONOMY:
        m = re.search(pat, msg)
        if m:
            return code, cause, fix, m
    return "OTHER_ERROR", "未分类错误", "阅读上下文行, 定位到源码该行; 必要时二分注释导言区", None


def _classify_warning(msg, table):
    for pat, code, cause, fix in table:
        m = re.search(pat, msg)
        if m:
            return code, cause, fix, m
    return None


def _fill(template, **kw):
    out = template
    for k, v in kw.items():
        out = out.replace("{" + k + "}", str(v))
    return out.replace("{{", "{").replace("}}", "}")


def _extract_token(context_lines, l_text):
    """从 'Undefined control sequence' 的上下文中猜出未定义的命令名."""
    if context_lines:
        m = re.match(r"^\\[a-zA-Z@]+\*?", context_lines[0].strip())
        if m:
            return m.group(0)
    toks = CMD_RE.findall(l_text or "")
    return toks[-1] if toks else None


def parse_log(text):
    """解析一份 TeX 引擎日志文本, 返回 {issues: [...], stats: {...}}"""
    lines = text.splitlines()
    issues = []
    open_stack = []  # 当前打开的文件栈 (近似)
    primary_set = False
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        # 近似维护文件栈
        for m in OPEN_FILE_RE.finditer(line):
            open_stack.append(m.group(1))
        if line.count(")") > line.count("(") and open_stack:
            for _ in range(line.count(")") - line.count("(")):
                if open_stack:
                    open_stack.pop()

        err = None
        if line.startswith("!"):
            err = line[1:].strip()
        else:
            m = FILE_LINE_RE.match(line)
            if m:
                err_file, err_line, err = m.group(1), int(m.group(2)), m.group(3)
                cur_file, cur_line = err_file, err_line
                # 跳过通用处理, 直接构造
                i, issue = _build_error(lines, i, cur_file, cur_line, err, open_stack, primary_set)
                if issue:
                    issues.append(issue)
                    primary_set = True
                continue
        if err is not None:
            cur_file = next((f for f in reversed(open_stack) if f.endswith(".tex")), None)
            cur_line = None
            i2, issue = _build_error(lines, i, cur_file, cur_line, err, open_stack, primary_set)
            issues.append(issue)
            primary_set = True
            i = i2
            continue

        # 警告
        w = _classify_warning(line, WARNINGS)
        if w:
            code, cause, fix, m = w
            name = m.group(1) if m.groups() else None
            lineno = None
            lm = re.search(r"input line (\d+)|at lines? (\d+)|on input line (\d+)", line)
            if lm:
                lineno = next(int(g) for g in lm.groups() if g)
            f = re.search(r"in `([^']+)'|in ([^\s]+\.(?:tex|sty|cls))", line)
            issues.append({
                "kind": "warning", "code": code, "file": f.group(1) if f else None, "line": lineno,
                "message": line.strip()[:300], "context": [line.strip()[:300]],
                "root_cause": _fill(cause, name=name or "?", line=lineno or "?"),
                "fix": _fill(fix, name=name or "?"),
                "package": None, "token": None, "cascade": False, "primary": False,
            })
        i += 1

    # 缺行号的错误 (如 File not found) 从紧随其后的 Emergency stop 的 l.N 回填
    for k in range(len(issues) - 1):
        a, b = issues[k], issues[k + 1]
        if a["kind"] == "error" and a["line"] is None and b.get("cascade") and b.get("line"):
            a["line"] = b["line"]
    # 去重 (同文件同行同类型)
    seen = set()
    uniq = []
    for it in issues:
        key = (it["kind"], it["code"], it["file"], it["line"], it["message"][:80])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(it)
    stats = {
        "errors": sum(1 for x in uniq if x["kind"] == "error"),
        "warnings": sum(1 for x in uniq if x["kind"] == "warning"),
        "undefined_refs": sorted({m.group(1) for x in uniq if x["code"] == "UNDEF_REF" for m in [re.search(r"Reference `([^']+)'", x["message"])] if m}),
        "undefined_citations": sorted({m.group(1) for x in uniq if x["code"] == "UNDEF_CITE" for m in [re.search(r"Citation `([^']+)'", x["message"])] if m}),
        "rerun_needed": any(x["code"] == "RERUN" for x in uniq),
        "overfull_boxes": sum(1 for x in uniq if x["code"] == "OVERFULL_BOX"),
    }
    return {"issues": uniq, "stats": stats}


def _build_error(lines, i, cur_file, cur_line, err, open_stack, primary_set):
    """收集一个错误块 (从 i 起到 l.N 行之后), 返回 (新索引, issue)"""
    ctx = []
    l_text = ""
    j = i + 1
    while j < len(lines) and j < i + 12:
        s = lines[j]
        lm = LINE_RE.match(s)
        if lm:
            cur_line = cur_line or int(lm.group(1))
            l_text = lm.group(2)
            ctx.append(s.rstrip()[:300])
            if j + 1 < len(lines):
                ctx.append(lines[j + 1].rstrip()[:300])
            j += 2
            break
        if s.startswith("!") or FILE_LINE_RE.match(s):
            break
        ctx.append(s.rstrip()[:300])
        j += 1
    code, cause, fix, m = _classify_error(err)
    token = None
    pkg = None
    tlmgr = None
    name = None
    env = None
    if code == "UNDEF_CS":
        token = _extract_token([c for c in ctx if c.startswith("\\")], l_text) or _extract_token(ctx[1:2], l_text)
        pkg = CS_TO_PACKAGE.get(token or "", None)
    elif code == "UNDEF_ENV":
        env = m.group(1) if m else None
        pkg = ENV_TO_PACKAGE.get(env or "", None)
    elif code in ("MISSING_STY", "MISSING_CLS"):
        name = m.group(1) if m else None
        pkg = name
        tlmgr = STY_TO_TLMGR.get(name or "", name)
    elif code in ("MISSING_FILE", "NO_WRITE_PERM"):
        name = m.group(1) if m else None
    elif code == "ENV_MISMATCH":
        env = m.group(1) if m else None
        name = m.group(3) if m else None
    elif code == "ENGINE_MISMATCH":
        name = (m.group(1) if m else "").lower()
        name = {"xetex": "xelatex", "luatex": "lualatex", "pdftex": "pdflatex"}.get(name, name)
    issue = {
        "kind": "error", "code": code, "file": cur_file, "line": cur_line,
        "message": err[:300], "context": ctx[:6],
        "root_cause": _fill(cause, file=cur_file or "?", line=cur_line or "?", pkg=pkg or "?", token=token or "?", name=name or "?", env=env or "?"),
        "fix": _fill(fix, file=cur_file or "?", line=cur_line or "?", pkg=pkg or "?", tlmgr=tlmgr or pkg or "?", token=token or "?", name=name or "?", env=env or "?"),
        "package": pkg, "token": token, "cascade": code in FATAL_CODES, "primary": (not primary_set) and code not in FATAL_CODES,
    }
    return j, issue


def parse_bib_log(text, tool="bibtex"):
    """解析 bibtex/biber 的 .blg 日志."""
    issues = []
    table = BIB_WARNINGS
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("This is") or s.startswith("The style file") or s.startswith("Database file") or s.startswith("The top-level auxiliary"):
            continue
        w = _classify_warning(s, table)
        if w:
            code, cause, fix, m = w
            name = m.group(1) if m.groups() else None
            is_err = any(re.search(p, s) for p, _ in BIB_ERRORS)
            issues.append({
                "kind": "error" if is_err else "warning", "code": code, "file": None, "line": None,
                "message": s[:300], "context": [s[:300]], "root_cause": _fill(cause, name=name or "?"),
                "fix": _fill(fix, name=name or "?"), "package": None, "token": None, "cascade": False, "primary": False,
            })
        elif s.startswith("Warning--"):
            issues.append({"kind": "warning", "code": "BIB_WARNING", "file": None, "line": None, "message": s[:300],
                           "context": [s[:300]], "root_cause": "BibTeX 警告", "fix": "阅读 .blg 该行并修正对应 .bib 条目",
                           "package": None, "token": None, "cascade": False, "primary": False})
        elif tool == "biber" and s.startswith("WARN - "):
            issues.append({"kind": "warning", "code": "BIBER_WARN", "file": None, "line": None, "message": s[:300],
                           "context": [s[:300]], "root_cause": "Biber 警告", "fix": "阅读 .blg 该行并修正 .bib 条目",
                           "package": None, "token": None, "cascade": False, "primary": False})
    return {"issues": issues, "stats": {"errors": sum(1 for x in issues if x["kind"] == "error"),
                                         "warnings": sum(1 for x in issues if x["kind"] == "warning")}}


def format_report(parsed, max_items=25):
    """人类可读摘要, 供 Agent 直接阅读."""
    out = []
    st = parsed["stats"]
    out.append("错误 %d  警告 %d  未定义引用 %d  未解析引用 %d  需重跑 %s  溢出盒 %d" % (
        st["errors"], st["warnings"], len(st.get("undefined_refs", [])), len(st.get("undefined_citations", [])),
        "是" if st.get("rerun_needed") else "否", st.get("overfull_boxes", 0)))
    order = {"error": 0, "warning": 1, "info": 2}
    items = sorted(parsed["issues"], key=lambda x: (order.get(x["kind"], 3), not x.get("primary", False)))
    for k, it in enumerate(items[:max_items], 1):
        loc = "%s%s" % (it["file"] or "?", ":%s" % it["line"] if it["line"] else "")
        flag = " [PRIMARY]" if it.get("primary") else (" [级联,忽略]" if it.get("cascade") else "")
        out.append("%d. (%s/%s)%s %s  @%s" % (k, it["kind"], it["code"], flag, it["message"], loc))
        out.append("   根因: %s" % it["root_cause"])
        out.append("   修复: %s" % it["fix"])
        if it.get("context"):
            out.append("   上下文: " + " | ".join(c.strip() for c in it["context"][:3] if c.strip()))
    if len(items) > max_items:
        out.append("... 另有 %d 条, 见 JSON" % (len(items) - max_items))
    return "\n".join(out)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Parse TeX/BibTeX log into structured issues with root causes.")
    ap.add_argument("log")
    ap.add_argument("--json", help="also write JSON report here")
    ap.add_argument("--bib", action="store_true", help="treat as bibtex/biber .blg log")
    ap.add_argument("--biber", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    with open(a.log, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    parsed = parse_bib_log(text, "biber" if a.biber else "bibtex") if a.bib else parse_log(text)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(parsed, f, ensure_ascii=False, indent=2)
    if not a.quiet:
        print(format_report(parsed))
    return 0 if parsed["stats"]["errors"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
