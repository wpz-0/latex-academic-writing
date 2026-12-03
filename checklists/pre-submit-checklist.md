# 提交前自查清单

逐项确认，未满足的项要么修复，要么写入 UNCERTAINTIES.md 并让 status=partial。

## 编译
- [ ] `build.json.status` 为 success，`final_errors=0`，`rerun_needed=false`
- [ ] PDF 存在，`pages ≥ 1`，预览图已生成并目视无裁切
- [ ] `undefined_refs` 与 `undefined_citations` 均为空
- [ ] Overfull box ≤ 10pt 或已在 CHANGES 说明

## 正确性
- [ ] 每个公式有 `\label`（若被引用）且正文用 `\eqref`/`\cref`
- [ ] 表格列数与每行 `&` 数一致；三线表用 booktabs；无 `\resizebox`
- [ ] 每个 `\cite` 的 key 存在于 `.bib`；参考文献样式符合模板
- [ ] 模板必填项（title/author/abstract/keywords/…）已填写或有占位 + TODO
- [ ] 中文工程使用 xelatex + ctex；英文工程无 inputenc 冲突

## 事实与来源
- [ ] facts.json 覆盖正文中所有数字（check.json 的 `numbers_unverified` 为空或已标注）
- [ ] 无材料外的数字、引用、结论
- [ ] 冲突值与推算值已标注

## 记录与契约
- [ ] CHANGES.md 逐条含位置、改动、依据
- [ ] UNCERTAINTIES.md 列出材料缺口、冲突、人工确认项
- [ ] result.json 覆盖 output_contract 全部字段，`_missing_fields=[]`
- [ ] result.json 的 status 与实际情况一致
- [ ] build_report.json 与 build/run.log 在交付目录中（可复现）

## 源码质量
- [ ] 文件命名清楚（main.tex、sections/、figures/、refs.bib）
- [ ] 无硬编码绝对路径、无个人文件依赖
- [ ] 注释标明 TODO(人工确认) 处，正文无可见的 TODO 字样
