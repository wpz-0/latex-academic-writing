# 写作规则：完成产物，也保留来源

适用：依据科研材料撰写/修改 LaTeX 学术文本。目标：**可编译、可编辑、可追溯、未确认处明确标注**。

## 1. 先读约束，再动笔

从 `case.json` / `task.md` 提取并写在 CHANGES.md 顶部作为"任务约束"：
- 体裁：摘要 / 引言 / 方法 / 结果 / 讨论 / 全文 / 改稿 / 校对
- 受众与语言：期刊审稿人、会议读者、学位论文委员会；中文（ctex）、英文（pdfLaTeX）或双语
- 格式约束：文档类与模板（如 `IEEEtran`、`elsarticle`、`acmart`、`ctexart`、校/期刊模板 `.cls`）、篇幅、章节结构、必填项（标题、作者、摘要、关键词、基金、致谢、参考文献样式）
- 交付要求：output_contract 字段（必须逐项覆盖）

模板文件（.cls/.sty/.bst）与主文件放在同一目录；不要修改模板内部逻辑，只填写其提供的命令。

## 2. 事实底稿（facts.json）先行

写正文前先列事实，正文只写底稿中有的内容。每条：

```json
{"value": "1.42", "unit": "S/m", "claim": "样品 A 在 298 K 的电导率",
 "source": "materials/notes.md › 实验记录 2026-03 › 第 2 行",
 "note": ""}
```

| 情形 | 处理 |
|-|-|
| 材料直接给出 | `source` 写文件 + 章节/页/行，正文照用 |
| 由材料计算得出 | `note: "derived: 1.42/0.45"`，正文说明"由…计算得"，列入 uncertainties 待确认 |
| 多份材料数值冲突 | 两个值都记录，正文用主材料并在 UNCERTAINTIES.md 说明冲突 |
| 材料未提供 | 不写数字；正文写"材料未提供"，列入 uncertainties |
| 引用他人工作 | `\cite{key}`，key 必须在 `.bib` 中；.bib 条目字段以材料为准，不补造作者/年份 |

## 3. 文本层面

- **结构**：每节开头一句说明该节回答什么问题；段落 = 主张 → 证据（引用/数据）→ 解释。
- **术语一致**：同一概念只用一个术语，首次出现给出定义；缩写首次给全称。
- **数字与单位**：数值用阿拉伯数字；单位用 `siunitx`（`\SI{1.42}{\si{\s\per\m}}`）或手工 `\\,\\mathrm{S/m}`；千分位/小数位与材料一致，不随意四舍五入。
- **论断强度**：材料只显示相关性时不写"导致"；推断用"表明/提示"，并引用支撑。
- **双语**：中文用 `ctexart`/`ctexbook`（xelatex）；英文摘要与中文摘要分别撰写，不逐字直译导致歧义；专有名词首次出现附英文。
- **标注未确认**：在源码中用 `% TODO(人工确认): 原因` 注释，并同步写入 UNCERTAINTIES.md；不要让 TODO 出现在正文可见文本中。

## 4. LaTeX 源码层面

### 4.1 工程结构
```
main.tex            % \documentclass、导言区、\begin{document}、\input 各节
sections/*.tex      % 每节一个文件，便于局部修改
figures/            % 矢量优先 (pdf)，位图 ≥300 dpi
refs.bib            % 参考文献数据库
template.cls/.sty   % 模板文件，与 main.tex 同目录
```
`\input{sections/intro}` 不写扩展名；`\include` 会换页，章节文件用 `\input`。

### 4.2 导言区与宏包
- 加载顺序：`fontspec`/`ctex` → 字体与编码 → `geometry` → 数学（`amsmath`, `amssymb`）→ 表格（`booktabs`, `tabularx`, `multirow`）→ 图（`graphicx`, `caption`）→ 引用（`natbib` 或 `biblatex`）→ `hyperref` **最后** → `cleveref` 在 `hyperref` 之后。
- 同一宏包只 `\usepackage` 一次，选项合并（避免 Option clash）。
- 中文：`\documentclass[UTF8]{ctexart}`；不再加载 `inputenc`/`babel`（xelatex 下冲突）。
- 需要的命令 → 必需宏包速查：`\toprule` booktabs；`\multirow` multirow；`\citep` natbib；`\autocite` biblatex；`\cref` cleveref；`\includegraphics` graphicx；`\textcolor` xcolor；`\SI` siunitx；`\State` algpseudocode；`\begin{algorithm}` algorithm。

### 4.3 公式
- 单行编号 `equation`，多行对齐 `align`（每行独立编号）或 `aligned`（整体一个编号）；不需要编号用 `align*`/`\notag`。
- 每个被引用的公式加 `\label{eq:name}`，正文用 `\eqref{eq:name}`（自带括号），不要手写"式 (1)"。
- 变量斜体（`$x$），单位正体（`\mathrm{m}`），向量/矩阵 `\bm`/`\mathbf`，微分 `d` 正体；文本下标用 `\text{}`。
- 定理环境先 `\newtheorem{theorem}{定理}`，再使用；`amsthm` 的 `proof` 环境自带证毕符。

### 4.4 表格与浮动体
- 三线表：`\toprule`/`\midrule`/`\bottomrule`，不用竖线；列对齐 `l c r`，数字按小数点对齐用 `siunitx` 的 `S` 列。
- 宽表：`tabularx`（自动换行列 `X`）、跨页用 `longtable`；合并单元格 `\multicolumn`/`\multirow`；不用 `\resizebox`/`\small` 掩盖溢出，改为调整列宽或换行。
- 浮动体给 `\caption` 与 `\label`，`\label` 放在 `\caption` 之后；位置参数 `[tbp]` 优于 `[h]`；正文必须引用每个图表。
- `\includegraphics[width=0.9\linewidth]{figures/fig1}` 不写扩展名以外的路径错误；确认文件存在。

### 4.5 交叉引用与参考文献
- `\label` 唯一且有前缀（`sec:`、`tab:`、`fig:`、`eq:`）；`\ref`/`\eqref`/`\cref` 只引用存在的标签。
- `\cite{key}` 的 key 来自 `.bib`；多条 `\cite{a,b}`；`.bib` 中未被引用的条目可保留。
- bibtex：`\bibliographystyle{plainnat}` + `\bibliography{refs}`（无扩展名）；biblatex：`\addbibresource{refs.bib}` + `\printbibliography`，默认后端 biber。
- 编译顺序：引擎 → bibtex/biber → 引擎 → 引擎（直到引用收敛；`latex_build.py` 自动完成）。

## 5. 修改记录（CHANGES.md）

每条：`位置（文件:行或节名）→ 改动（前 → 后）→ 依据（材料位置 / 模板要求 / 编译修复）`。改稿任务保留原意，不擅自改变论断；无法判断是否该改的地方标记 TODO 并列入 uncertainties。

## 6. 交付前对照

- [ ] 正文每个数字可在 facts.json 中找到来源
- [ ] 每个 `\cite` 在 `.bib` 中存在；每个 `\ref` 有 `\label`
- [ ] 模板必填项已填写（或占位 + TODO）
- [ ] 编译通过，无 undefined references，无裁切溢出
- [ ] CHANGES.md、UNCERTAINTIES.md 与源码一致
