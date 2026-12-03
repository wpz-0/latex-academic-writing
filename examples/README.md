# 最小调用示例

> 本目录中的全部输出均为**示意**，用来说明接口与流程，不是评测案例的正式结果。

## 输入（示例）

`case.example.json`：要求根据 `materials/notes.md` 撰写中文"方法与结果"章节（ctexart），含三线表、编号公式、引用 `refs.bib`，并交付 output_contract 中的四个字段。

`project-broken/`：一份故意含错的初稿——正文有 `R&D`、使用 `\toprule` 却未加载 booktabs、`\cite` 一个不存在的 key、引用不存在的 `\ref`、`\input` 不存在的文件。

## 调用

```bash
S=scripts
python3 $S/latex_inventory.py examples/input --work-dir /tmp/w
python3 $S/check_tex.py examples/project-broken --sources examples/input/materials --json /tmp/w/check.json
python3 $S/latex_build.py examples/project-broken --report /tmp/w/build.json
# 按 SUGGEST 修复后:
python3 $S/latex_build.py examples/project-fixed --report /tmp/w/build2.json
python3 $S/make_result.py --case examples/case.example.json --output-dir examples/project-fixed \
    --build /tmp/w/build2.json --check /tmp/w/check2.json --fields examples/fields.example.json
```

## 示意输出

broken 工程的编译诊断（节选）：

```
1. (error/MISPLACED_AMP) [PRIMARY] Misplaced alignment tab character &.  @./main.tex:6
   根因: & 出现在 tabular/align 之外
   修复: 正文中的 & 改为 \&; 在多行公式中用 aligned/split/gathered 包裹
2. (error/UNDEF_CS) Undefined control sequence.  @./main.tex:10
   根因: 命令 \toprule 未定义: 缺宏包、拼写错误或把命令写在了数学模式外
   修复: 若为宏包命令则补 \usepackage{booktabs} (放在导言区, 且在依赖它的宏包之前)
...
```

fixed 工程的构建报告（示意）：

```
[latex_build] main=main.tex engine=xelatex (source uses fontspec/xeCJK/ctex/polyglossia) bib=bibtex packages=4
[latex_build] pass 1: exit=0 errors=0 warnings=4 rerun=True
[latex_build] bibtex main: exit=0
[latex_build] pass 2: exit=0 errors=0 warnings=1 rerun=False
```

`result.example.json` 展示了 `make_result.py` 的输出结构（内容为示意）。
