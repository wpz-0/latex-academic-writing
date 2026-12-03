---
name: latex-academic-writing
description: 基于科研材料撰写、修改并编译可复现的 LaTeX 学术稿件（期刊/会议/学位论文模板）。当任务涉及 LaTeX 源码、公式、表格、交叉引用与参考文献(.bib)、模板适配、编译报错定位修复、xelatex/pdflatex 多轮编译、中文(ctex)论文写作，或要求交付"可编译的 .tex + 事实来源映射 + 修改记录"时使用。提供材料盘点、静态检查、多轮编译与日志根因诊断、result.json 契约校验四个脚本。
---

# LaTeX 学术写作与编译 Skill

本 Skill 解决四个问题：**编译得通**（按模板与发行版多轮编译通过，报错定位到文件/行号/根因）、**改得对**（公式/表格/引用/版式符合原文意图与模板要求）、**交得可用**（交付可编辑的 .tex 源码而非 PDF 截图）、**复现得了**（记录引擎、宏包、字体、命令与轮次，他人可得到同一产物）。写作部分坚持：**每个数字与论断都能回溯到材料，不新增材料外事实，未确认内容明确标注**。

## 1. 适用场景

- 根据事实底稿/论文/实验记录撰写章节、摘要、方法、结果（中/英文）
- 把已有稿件迁入期刊/会议/学位模板并满足必填项
- 修复编译错误、未定义引用、缺宏包/字体、表格溢出等
- 校对/改写并保留修改记录与来源映射

不适用：纯排版设计（Logo/海报）、需要 Adobe 字体的商业模板、与 LaTeX 无关的 Markdown 写作。

## 2. 目录与脚本

脚本均为 Python 3 标准库，无需安装第三方包；依赖系统 TeX Live（pdflatex/xelatex/bibtex）、poppler-utils（pdftotext/pdfinfo/pdftoppm，可选）。

| 脚本 | 作用 | 典型调用 |
|-|-|-|
| `scripts/latex_inventory.py` | 盘点输入目录：case.json 契约字段、模板文件、PDF 转文本、宏包/字体可用性 | `python3 $SKILL_DIR/scripts/latex_inventory.py /input --work-dir /app/work` |
| `scripts/check_tex.py` | 静态检查：括号/环境配对、\input 与图片缺失、\cite 对 .bib、\ref 对 \label、模板必填项、数字可追溯 | `python3 $SKILL_DIR/scripts/check_tex.py $OUT --sources /input --facts $OUT/facts.json` |
| `scripts/latex_build.py` | 多轮编译（引擎自动选择、bibtex/biber、收敛检测），输出 build_report.json 与逐轮日志 | `python3 $SKILL_DIR/scripts/latex_build.py $OUT --report /app/work/build.json` |
| `scripts/log_doctor.py` | 单独解析某个 .log/.blg，给出根因与修复建议（被 latex_build 内部调用） | `python3 $SKILL_DIR/scripts/log_doctor.py main.log` |
| `scripts/make_result.py` | 按 case.json 的 output_contract 组装并校验 result.json | `python3 $SKILL_DIR/scripts/make_result.py --case /input/case.json --output-dir /app/output --build /app/work/build.json --check /app/work/check.json` |

`$SKILL_DIR` 为本 SKILL.md 所在目录（平台安装路径 `/skills/weekly-skill`；若不存在，用 `ls /skills/*/SKILL.md` 或当前目录确认）。

参考文档：`references/workflow.md`（流程细节）、`references/writing-rules.md`（写作规则）、`references/error-taxonomy.md`（错误分类与修复策略）、`references/result-contract.md`（result.json 约定）、`references/environment.md`（TeX 环境与依赖处理）。清单：`checklists/pre-submit-checklist.md`、`checklists/rubric-self-check.md`。示例：`examples/`（输出均为示意）。

## 3. 工作流程（按顺序执行，预算 900 秒 / 64 次模型请求）

约定：输入 `/input/case.json` + `/input/task.md`（或 `/input` 下材料）；工作目录 `/app/work`；最终产物 `/app/output`。

**Step 0 定位环境（1 次调用）**
```bash
mkdir -p /app/work /app/output; SKILL_DIR=/skills/weekly-skill; [ -d "$SKILL_DIR" ] || SKILL_DIR=$(dirname $(find / -name SKILL.md -path '*latex*' 2>/dev/null | head -1))
for t in pdflatex xelatex lualatex bibtex biber kpsewhich pdftotext pdftoppm; do printf "%s=%s " $t "$(command -v $t >/dev/null && echo ok || echo MISSING)"; done; echo
```
缺引擎 → 见 §5 异常处理；仍可完成源码交付并如实标注 `status: partial`。

**Step 1 读任务与材料（1–2 次调用）**
完整阅读 `/input/case.json` 与 `task.md`，明确：体裁（章节/摘要/全文/改稿）、受众、语言、格式约束（文档类、模板、必填项、篇幅）、**output_contract 的全部字段名**（result.json 必须逐字段覆盖）。然后运行 `latex_inventory.py`，用其输出的 `work/text/*.txt` 作为引用材料（PDF 已转文本，可按页/段落定位）。不要根据标签猜测材料内容，以实际文件为准。

**Step 2 建立事实底稿 facts.json（与写作同一次写入）**
在 `/app/output/facts.json` 记录将写入正文的每个数字、术语、引用与关键论断：
```json
[{"value":"1.42","unit":"S/m","claim":"样品 A 电导率","source":"materials/notes.md, '实验记录 2026-03' 第 2 行"},
 {"value":"3.14","claim":"估算值","source":"由 1.42/0.45 推算","note":"derived, 需人工确认"}]
```
规则：材料冲突 → 两值都记，列入 uncertainties；材料缺失 → 不写数字，写"材料未提供"并列入 uncertainties。

**Step 3 写作 / 修改 .tex（1–3 次写入）**
若输入已含 .tex 工程或模板文件（.cls/.sty/.bst/图片/.bib），先 `cp -r /input/. /app/output/`（保留原文件名与相对路径），在副本上修改，原输入不改。然后在 `/app/output` 下组织工程（主文件 `main.tex`，子文件放 `sections/`，图放 `figures/`，文献 `refs.bib`，模板 `.cls/.sty` 与主文件同目录）。遵循 `references/writing-rules.md`：按模板组织导言区；含中文用 `\documentclass{ctexart}`（xelatex）；三线表用 `booktabs`；公式有 `\label` 且用 `\eqref` 引用；`\cite` 的 key 必须存在于 `.bib`；待确认内容用 `% TODO(人工确认): ...` 注释并在 UNCERTAINTIES.md 登记。同时写 `CHANGES.md`（逐条：位置 → 改动 → 依据）。

**Step 4 静态检查（1 次调用）**
```bash
python3 $SKILL_DIR/scripts/check_tex.py /app/output --sources /input --facts /app/output/facts.json --json /app/work/check.json
```
先修 `ERROR`（括号/环境/缺文件/缺 bib/未定义引用/必填项），`NUMBERS_UNVERIFIED` 中的数字要么补来源、要么标为推算值。

**Step 5 编译与修复闭环（最多 5 轮）**
```bash
python3 $SKILL_DIR/scripts/latex_build.py /app/output --report /app/work/build.json --max-passes 4
```
读输出中的 `SUGGEST` 与 `build.json` 的 `issues[]`：
1. 只修 `primary`（第一个）错误，按 `fix` 字段执行；`cascade` 条目忽略。
2. `MISSING_STY/MISSING_FONT` 优先"替换为已安装等价物"（见 error-taxonomy.md），其次安装；不要为消除错误删除内容。
3. 修一处 → 重新编译 → 重新诊断；同一错误两轮未变 → 换策略（注释导言区二分、最小可编译示例、换引擎）。
4. `UNDEF_REF/UNDEF_CITE` 先核对 key，再确认 bibtex 已运行；`RERUN` 由脚本自动迭代。
5. 编译成功但 `overfull_boxes` 多 → 调整列宽/换行，禁止 `\resizebox` 缩放表格。

**Step 6 验收与预览（1 次调用）**
```bash
pdfinfo /app/output/main.pdf | grep Pages; pdftoppm -png -r 60 -f 1 -l 2 /app/output/main.pdf /app/output/preview
```
确认：PDF 存在且页数 > 0；无 undefined references/citations；模板必填项齐全；表格/公式在预览图中无裁切。

**Step 7 生成 result.json（1 次调用，必须退出码 0）**
```bash
python3 $SKILL_DIR/scripts/make_result.py --case /input/case.json --output-dir /app/output --build /app/work/build.json --check /app/work/check.json
```
若提示 `缺失字段`，把对应值写入 `/app/work/fields.json`（`{"字段名": "文件路径或文本"}`）后加 `--fields /app/work/fields.json` 重跑。`status` 自动推断：编译成功且检查通过 = complete，否则 partial/failed，不得手工改成高于事实的状态。

**早期保存**：Step 5 第一次编译后立即执行 Step 7 写出 `status: partial` 的 result.json，之后再迭代覆盖；预算过半（>450 s）时停止优化，确保 result.json、.tex、CHANGES.md、facts.json 已落盘。

## 4. 输入与输出

输入：`case.json`（case_id、任务说明、output_contract）、`task.md`、材料（PDF/md/txt/数据/模板/已有 .tex）。
输出目录 `/app/output`：

| 文件 | 说明 |
|-|-|
| `main.tex`（及 `sections/*.tex`, `figures/`, `refs.bib`, 模板文件） | 可编辑、可复编译的源码工程 |
| `main.pdf` + `preview-*.png` | 编译产物与预览（供核验，不替代源码） |
| `facts.json` | 事实-来源映射（value / claim / source / note） |
| `CHANGES.md` | 修改记录（位置、改动、依据） |
| `UNCERTAINTIES.md` | 材料缺口、冲突、需人工确认项 |
| `result.json` | 结构化结果：case_id、status、output_contract 全部字段、artifacts、sources、changes、uncertainties、build 摘要、environment |
| `build/build_report.json`, `build/run.log`, `build/passN.log` | 复现所需命令、引擎版本、宏包可用性、每轮日志 |

## 5. 异常处理

| 情况 | 识别 | 处置 |
|-|-|-|
| 无 TeX 引擎 | Step 0 显示 MISSING | 仍交付源码 + facts/changes；result.json `status: partial`，build.note 写明"引擎缺失，未编译"；若允许安装则 `tlmgr`/`apt` 安装后重试一次 |
| 缺宏包 `X.sty` | `MISSING_STY` | `kpsewhich X.sty` 确认 → 安装（`tlmgr install <pkg>`，映射见 error-taxonomy）或替换为已安装等价宏包（如 `algorithm2e`→`algorithmic`、`siunitx`→手工单位）；记录到 CHANGES |
| 缺字体 | `MISSING_FONT` / inventory `fonts` 非 ok | `fc-list :lang=zh` 选可用字体（Noto Serif CJK SC / FandolSong），改 `\setCJKmainfont`；记录 |
| 模板 .cls/.sty 缺失 | `MISSING_CLS` | 在 /input 中查找并复制到主文件目录；仍缺则如实标注，不改用其他文档类冒充 |
| biber 缺失但用 biblatex | build 提示 | 改 `\usepackage[backend=bibtex]{biblatex}` + bibtex 兼容样式，或安装 biber；记录 |
| 编译超时 | pass `timeout: true` | 缩小 `--timeout`，检查死循环宏/超大图；仍失败则交付源码并标注 |
| 无写权限 | `NO_WRITE_PERM` | 改用 `--outdir` 可写目录，或把工程复制到 /app/work 编译后拷回 |
| case.json 无 output_contract | inventory 提示 | 手动阅读 case.json/task.md，把要求的交付项写入 fields.json，并在 result.json `_note` 说明 |
| 材料为扫描 PDF 无文本 | inventory texts chars=0 | 标注"材料不可机读"，仅使用可读部分，列入 uncertainties，不臆造 |
| 数字无法追溯 | `NUMBERS_UNVERIFIED` | 补来源或标为推算值；无法确认则删除或加 TODO 注释 |

## 6. 硬规则

1. 不编造数据、引用、作者、结论；材料没有的，写明缺失。
2. 不通过删除内容、缩小字体、`\resizebox`、关闭警告来"修好"编译。
3. 不更改模板文件的版式逻辑；必填项缺失时填入占位并在 UNCERTAINTIES 标注。
4. 每轮修复只改一个根因，改后必须重新编译验证；修复记录写入 CHANGES.md。
5. result.json 必须覆盖 output_contract 全部字段，status 如实。
6. 含中文或 fontspec/xeCJK 的工程用 xelatex；纯英文默认 pdflatex；以模板说明为准。

## 7. 自查

提交前逐项过 `checklists/pre-submit-checklist.md`；对照 `checklists/rubric-self-check.md` 确认效果、增益、创新、可靠性、生态五类证据均已落盘。

## 8. 限制与维护

- 静态检查为启发式（verbatim 环境、自定义宏可能漏判），以编译结果为准；数字追溯只核对 ≥11 的数值。
- 修复建议覆盖常见错误（见 error-taxonomy.md），未分类错误需阅读上下文行人工定位。
- 维护：新增错误模式在 `scripts/log_doctor.py` 的 `TAXONOMY`/`WARNINGS` 追加一行；新增模板必填项在 `check_tex.py` 的 `TEMPLATE_HINTS`/`REQUIRED_PATTERNS` 追加。
