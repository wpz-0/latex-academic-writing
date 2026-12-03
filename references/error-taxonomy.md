# 编译错误分类与修复策略

原则：**先定位根因，再改一处，再重编译**。不要同时改多处，不要靠删除内容或缩放掩盖错误。

## 1. 诊断闭环

```
latex_build.py → build.json.issues[]
  ├─ 只取 primary=true 的第一个 error（cascade 条目忽略）
  ├─ 按 code 查下表 → 执行 fix
  ├─ 重新编译 → 比较前后 issues 的 (code, file, line, message)
  ├─ 变化/减少 → 继续；完全不变 → 换策略 (§4)
  └─ errors=0 → 检查 warnings（undefined refs/citations、overfull）→ 收敛
```

判定"收敛"：`rerun_needed=false` 且 `final_errors=0`；若 `rerun_needed` 在 4 轮后仍为真，可能存在 `\label` 依赖循环（如 `\pageref` 在标题中）——改写该处而非无限重跑。

## 2. 错误分类表

| code | 日志特征 | 根因 | 修复 |
|-|-|-|-|
| MISSING_STY | `File 'X.sty' not found` | 宏包未安装 | 安装（§3 映射）或换等价宏包并替换命令；不要重复 `\usepackage` |
| MISSING_CLS | `File 'X.cls' not found` | 模板文件不在目录 | 从 /input 复制到主文件目录；核对大小写；不改文档类冒充 |
| UNDEF_CS | `Undefined control sequence` | 缺宏包 / 拼写 / 用错模式 | 报告 `token` 字段给出命令名 → 查 §3 的命令→宏包表；否则核对拼写（如 `\refstepcounter`） |
| UNDEF_ENV | `Environment X undefined` | 缺宏包 / 拼写 | `\begin{algorithm}`→algorithm；`algorithmic`→algpseudocode；`H`→float；`proof`→amsthm；`subfigure`→subcaption |
| OPTION_CLASH | `Option clash for package X` | 宏包加载两次且选项不同 | 合并为一次 `\usepackage[opts]{X}` |
| CMD_REDEF | `Command \X already defined` | 两个宏包定义同名命令 | 删自定义重复定义；或 `\renewcommand`；调整加载顺序 |
| MISPLACED_AMP | `Misplaced alignment tab character &` | `&` 在表格/align 之外 | 正文 `&`→`\&`；多行公式用 `aligned`/`split` 包裹 |
| EXTRA_TAB | `Extra alignment tab has been changed to \cr` | 一行 `&` 过多 | 核对列数；`\multicolumn`；列定义补齐 |
| MISSING_DOLLAR | `Missing $ inserted` | 数学符号在文本模式 | `_`→`\_`，`%`→`\%`，变量放 `$...$` |
| ENV_MISMATCH | `\begin{X} ... ended by \end{Y}` | 环境不配对 | 修正 `\end`；检查嵌套（figure 内 tabular 未关） |
| BRACE_UNBALANCED | `Too many }'s` / `Runaway argument` | 括号不配对 | `check_tex.py` 给出文件与首次多出 `}` 的行；逐段注释定位 |
| MISSING_FILE | `File 'X' not found`（非 sty/cls） | `\input`/图片/字体文件缺失 | 补文件或修正路径；`\includegraphics` 路径相对主文件目录 |
| MISSING_FONT | `The font 'X' cannot be found` | 系统无该字体 | `fc-list` 选替代字体；中文推荐 `Noto Serif CJK SC`/`FandolSong`；改 `\setCJKmainfont` |
| FONT_SCRIPT | `Font "X" does not contain requested Script` | 字体不含字符集 | 为该 Script 指定备用字体（`\newfontfamily\cjkfont{...}`） |
| CJK_WITH_PDFLATEX | `Unicode character ... not set up` | pdflatex 排中文 | 改 `\documentclass{ctexart}` + xelatex；删除 `inputenc` |
| ENGINE_MISMATCH | `This file needs format 'xetex'` | 引擎不对 | `--engine xelatex`/`lualatex` |
| BABEL_LANG | `babel Error: You haven't specified a language` | 缺语言选项 | `\usepackage[english]{babel}`；xelatex 改 polyglossia |
| GEOMETRY_OPT | `geometry Error` | 参数名/单位错 | 核对键名（a4paper, margin=2cm, includeheadfoot） |
| NO_WRITE_PERM | `I can't write on file 'X'` | 目录只读/文件占用 | 换 `--outdir`；关闭占用 PDF 的程序；检查权限 |
| PKG_BEFORE_CLASS | `\usepackage before \documentclass` | 顺序错 | 移到 `\documentclass` 之后 |
| NO_DOCUMENT | `Missing \begin{document}` | 导言区有文本/错误 | 检查导言区命令拼写与位置 |
| FATAL_CASCADE | `Emergency stop` / `Fatal error` | 前一错误连锁 | 忽略，修前一个 primary |

## 3. 宏包安装与等价替换

sty → tlmgr 包名（Debian/Ubuntu 用 `apt install texlive-<collection>`，无 sudo 时优先替换）：

| sty / 需求 | tlmgr 包 | 无安装权限时的等价方案 |
|-|-|---|
| booktabs | booktabs | `\hline` 替代（保留三线表语义：`\hline\hline`） |
| siunitx | siunitx | 手工 `$1.42\,\mathrm{S/m}$` |
| natbib | natbib | 用标准 `\cite` + `plain` 样式 |
| biblatex / biber | biblatex / biber | 改 `\usepackage[backend=bibtex]{biblatex}`；或改回 `\bibliography` + `\bibliographystyle{plainnat}` |
| algorithm / algorithm2e | algorithms | `algorithm`+`algorithmic`(algorithmicx)；或 `lstlisting` 排版伪代码 |
| algpseudocode | algorithmicx | 同上 |
| caption / subcaption | caption | 用 `\subfloat` 需 subfig；否则分图并排 `minipage` |
| multirow | multirow | 用空单元格 + 文字放在首行 |
| cleveref | cleveref | 改 `\ref`/`\eqref` |
| enumitem | enumitem | 去掉 `[label=...]` 选项 |
| titlesec / fancyhdr / geometry | 同名 | 删除相关设置，用文档类默认 |
| tikz / pgfplots | pgf / pgfplots | 改为外部图片 `\includegraphics`（需材料提供） |
| ctex / xeCJK | ctex / xecjk | 用 `\usepackage{xeCJK}` + `\setCJKmainfont` |
| IEEEtran / elsarticle / acmart / revtex | 同名 | 从 /input 获取模板文件；不得改文档类冒充 |

字体：`fc-list :lang=zh family` 列出可用中文字体；`fc-match "Times New Roman"` 查替代。常用可替换：FandolSong/FandolHei（TeX Live 自带）、Noto Serif CJK SC、AR PL UMing。

## 4. 卡住时的策略（按顺序）

1. **最小示例**：只保留 `\documentclass` + 导言区 + `\begin{document}X\end{document}` 编译；通过则逐步加回内容，定位触发段。
2. **导言区二分**：注释一半 `\usepackage` 编译，再减半，3 次定位冲突宏包。
3. **换引擎**：pdflatex 报字体/Unicode 错 → xelatex；xelatex 报 fontspec 错且工程纯英文 → pdflatex。
4. **看 .log 而非 stdout**：`build/passN.log` 末尾 40 行、搜索 `!` 与 `l.N`；`check_tex.py` 给出括号/环境配对位置。
5. **时间预算**：修复超过 5 轮或 300 秒 → 交付当前可编译部分（若 PDF 可生成）或源码 + 诊断报告，`status: partial` 并写明剩余问题，不再消耗预算。

## 5. 警告处理优先级

1. `UNDEF_REF` / `UNDEF_CITE`：必须清零（影响正确性）。
2. `RERUN`：脚本自动迭代；4 轮未收敛 → 检查循环引用。
3. `OVERFULL_BOX` > 10pt：调整表格列宽、换行、`\linewidth`；不用缩放。
4. `FONT_SHAPE`、`PDF_STRING_TOKEN`、`DUP_PAGENUM`：版式/书签问题，有余力再修，记录到 CHANGES。
5. `UNUSED_LABEL`、`UNUSED_BIB_ENTRIES`：提示，不必处理。
