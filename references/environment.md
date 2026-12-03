# 环境与依赖

## 1. 运行时依赖

| 组件 | 用途 | 缺失时的影响 |
|-|-|-|
| pdflatex / xelatex / lualatex (TeX Live ≥ 2020) | 编译 | 无法生成 PDF，仍可交付源码（status=partial） |
| bibtex / biber | 参考文献 | 引用无法解析；biblatex 需 biber |
| kpsewhich | 宏包可用性检测 | 无法预检缺宏包，编译时才暴露 |
| pdftotext / pdfinfo / pdftoppm (poppler-utils) | 材料 PDF 转文本、页数、预览图 | 无法读取 PDF 材料 → 标注不可机读；预览可省略 |
| fc-list / fc-match (fontconfig) | 字体检测 | 字体替换需手工确认 |
| python3 ≥ 3.8 | 本 Skill 脚本（仅标准库） | 无法运行脚本，需手工编译与检查 |

检查命令：
```bash
for t in pdflatex xelatex lualatex bibtex biber kpsewhich pdftotext pdfinfo pdftoppm fc-list; do printf "%s=%s " $t "$(command -v $t >/dev/null && echo ok || echo MISSING)"; done
```

## 2. 引擎选择

| 条件 | 引擎 |
|-|-|
| 源码含 `% !TeX program = xelatex` | xelatex（magic comment 优先） |
| 使用 fontspec / xeCJK / ctex / polyglossia / 含中文 | xelatex |
| 模板要求 LuaLaTeX（如部分 fontspec + Lua 回调） | lualatex |
| 其他 | pdflatex |

`latex_build.py --engine auto` 按此规则选择并在报告 `engine.reason` 中说明；模板说明与自动判断冲突时以模板为准，用 `--engine` 指定。

## 3. 安装缺宏包/字体

- 有 sudo（Debian/Ubuntu）：`apt install texlive-latex-extra texlive-science texlive-lang-chinese texlive-fonts-recommended biber`；字体 `apt install fonts-noto-cjk`。
- 无 sudo：`tlmgr init-usertree && tlmgr --usermode install <pkg>`（需匹配发行版年份的仓库）；或在用户目录放 `.sty` 并用 `TEXINPUTS=.:$TEXINPUTS`。
- 完全无网络/无权限：按 `error-taxonomy.md §3` 替换为已安装等价方案，并在 CHANGES.md 记录替代关系。

## 4. 复现记录

`build_report.json` 记录：引擎名与版本首行、TeX Live 版本、使用的宏包与 `kpsewhich` 可用性、每轮命令（含参数）、每轮耗时、日志路径、页数。`build/run.log` 记录摘要行。把这两份文件与源码一起交付，他人可在同版本 TeX Live 下复现。

## 5. 沙箱注意事项

- `-no-shell-escape` 已默认加入：`minted`、`svg` 等需要 shell-escape 的宏包会失败 → 改用 `listings` 或预转换图片。
- 工作目录只读：用 `latex_build.py` 在可写目录运行，`--outdir` 指向可写路径，再把源码与 PDF 拷回 `/app/output`。
- 时间预算：单轮编译超时默认 180 s，总预算 600 s；超时后在报告中标记并停止。
