# 修改记录（示例）
- main.tex:6 R&D → R\&D（编译修复：Misplaced alignment tab）
- 导言区新增 booktabs、natbib（编译修复：Undefined control sequence \toprule / \cite）
- 删除对不存在文件 sections/results 的 \input 与不存在标签的 \ref（静态检查）
- 删除不存在的引用 \cite{missing2020}（静态检查）
