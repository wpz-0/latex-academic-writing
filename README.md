# latex-academic-writing — LaTeX 学术写作与编译 Skill

基于科研材料撰写、修改并编译可复现的 LaTeX 学术稿件。围绕四个目标设计：**编译得通、改得对、交得可用、复现得了**，并在写作中坚持**事实可溯源、不新增材料外事实、未确认处明确标注**。

## 快速开始

```bash
# 0. 环境自检（需要 TeX Live；poppler-utils 与 fontconfig 可选）
for t in pdflatex xelatex bibtex kpsewhich pdftotext; do printf "%s=%s " $t "$(command -v $t >/dev/null && echo ok || echo MISSING)"; done

# 1. 盘点输入（识别 case.json 的 output_contract、模板、宏包/字体可用性，PDF 转文本）
python3 scripts/latex_inventory.py /input --work-dir /app/work

# 2. 写作：在 /app/output 建立 main.tex / sections/ / refs.bib / facts.json / CHANGES.md（规则见 references/writing-rules.md）

# 3. 静态检查（括号/环境/引用/文献/必填项/数字追溯）
python3 scripts/check_tex.py /app/output --sources /input --facts /app/output/facts.json --json /app/work/check.json

# 4. 多轮编译 + 根因诊断（自动选引擎、bibtex/biber、收敛检测）
python3 scripts/latex_build.py /app/output --report /app/work/build.json

# 5. 按 build.json 的 issues[].fix 修复后重复 3–4，直到 status=success

# 6. 生成并校验 result.json（覆盖 output_contract 全部字段）
python3 scripts/make_result.py --case /input/case.json --output-dir /app/output --build /app/work/build.json --check /app/work/check.json
```

完整流程与异常处理见 `SKILL.md`；最小可运行示例见 `examples/`。

## 目录

```
SKILL.md                      Skill 入口：适用场景、脚本、工作流、异常处理、硬规则
README.md                     本文件
scripts/
  latex_inventory.py          输入盘点与契约字段识别
  check_tex.py                静态检查与数字追溯
  latex_build.py              多轮编译编排与构建报告
  log_doctor.py               日志解析：文件/行号/根因/修复建议（可单独使用）
  make_result.py              result.json 组装与契约校验
references/
  workflow.md                 时间预算、阶段产出与决策点
  writing-rules.md            学术写作规则（事实底稿、结构、公式、表格、引用）
  error-taxonomy.md           错误分类表、宏包安装/替换、卡住时的策略
  result-contract.md          result.json 结构、字段映射、状态判定
  environment.md              依赖、引擎选择、安装、复现记录
checklists/
  pre-submit-checklist.md     提交前自查
  rubric-self-check.md        评分维度证据对照
examples/                     最小示例（输出为示意）
```

## 输入与输出

- 输入：`case.json`（case_id、任务、output_contract）、`task.md`、科研材料（PDF/Markdown/数据/模板/已有 .tex）
- 输出（`/app/output`）：可编译的 .tex 工程、PDF 与预览图、`facts.json`（事实-来源映射）、`CHANGES.md`（修改记录）、`UNCERTAINTIES.md`（缺口/冲突/待确认）、`result.json`、`build_report.json` 与 `build/run.log`（复现记录）

## 方法要点

1. **根因优先的修复闭环**：解析引擎日志为结构化问题（文件、行号、分类码、根因、修复建议），标记第一个错误为 primary、`Emergency stop` 等为级联；每轮只修一个根因并重编译，比较前后问题集合判断是否收敛。
2. **命令→宏包映射**：`Undefined control sequence` 时从日志上下文提取命令名，直接给出所需宏包或等价替换方案，减少查文档成本。
3. **数字可追溯检查**：正文中出现的数值必须能在材料文本或 facts.json 中找到，否则列入待确认，支撑"不新增材料外事实"。
4. **契约驱动的结果组装**：从 case.json 读取 output_contract，自动填充并校验，缺字段时退出码非零，避免漏交。
5. **可复现记录**：引擎版本、TeX Live 版本、宏包可用性、每轮命令与耗时写入 build_report.json。

## 依赖与限制

- Python ≥ 3.8（仅标准库）；TeX Live（pdflatex/xelatex/bibtex）；可选 poppler-utils、fontconfig。
- 静态检查为启发式，以编译结果为准；数字追溯只核对 ≥ 11 的数值。
- 不处理需要 shell-escape 的宏包（minted/svg）；不修改模板内部逻辑。
- 中文工程默认 xelatex + ctex；纯英文默认 pdflatex，可按模板要求覆盖。

## 维护

- 新增错误模式：在 `scripts/log_doctor.py` 的 `TAXONOMY` / `WARNINGS` 追加一行（正则、分类码、根因、修复模板）。
- 新增模板必填项：在 `scripts/check_tex.py` 的 `TEMPLATE_HINTS` / `REQUIRED_PATTERNS` 追加。
- 版本：1.0.0（2026-12-03）。许可：MIT。
