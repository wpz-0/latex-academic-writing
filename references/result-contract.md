# result.json 契约与结构化输出约定

## 1. 来源：case.json 的 output_contract

评测案例在 `/input/case.json` 中声明 `output_contract`（或同名变体 `outputContract` / `required_outputs` / `deliverables` / `result_fields` / `outputs`）。`latex_inventory.py` 会打印识别到的字段名；`make_result.py` 自动读取并逐字段填充、校验。

字段形状兼容：`["draft_tex", ...]`、`[{"name": "draft_tex", "description": "..."}]`、`{"draft_tex": "可编译源码"}`。

## 2. 结构

```json
{
  "case_id": "从 case.json 的 case_id/id 读取",
  "status": "complete | partial | failed",
  "generated_at": "UTC ISO 时间",
  "_contract_key": "output_contract",
  "<contract 字段 1>": "...",
  "<contract 字段 2>": "...",
  "artifacts": [{"file": "main.tex", "bytes": 3421}],
  "sources": [ {"value": "1.42", "claim": "...", "source": "materials/notes.md 第 2 行"} ],
  "changes": "CHANGES.md 全文",
  "uncertainties": ["..."],
  "build": {"ok": true, "status": "success", "engine": {"name": "xelatex", "version": "..."}, "pages": 3,
            "engine_passes": 3, "bib_passes": 1, "final_errors": 0, "undefined_refs": [], "undefined_citations": [],
            "pdf": "main.pdf", "fix_suggestions": [], "report_file": "/app/work/build.json"},
  "checks": {"ok": true, "hard_errors": [], "soft_warnings": []},
  "environment": {"texlive": "TeX Live 2022", "packages_used": ["amsmath", "booktabs"], "package_availability": {...}, "graphics_missing": []},
  "_missing_fields": []
}
```

## 3. 字段名到默认值的映射

| 契约字段名含 | 自动填充 |
|-|-|
| fact / evidence / provenance / source_map | `facts.json` 内容 |
| tex / source_code / draft / manuscript / document / artifact | 输出目录中的 .tex 文件清单 |
| change / diff / revision / history / record | `CHANGES.md` 内容 |
| uncertain / gap / limit / manual / confirm / todo | `UNCERTAINTIES.md` + 源码中的 TODO 注释 |
| build / compile / command / reproduc | `build_report.json` 摘要 |
| pdf / preview / render | 输出目录中的 PDF 清单 |
| status | 推断状态 |

字段名不在表内或需要特定格式时，写 `/app/work/fields.json`：

```json
{"draft_tex": "/app/output/main.tex",
 "fact_sources": "/app/output/facts.json",
 "changes": "/app/output/CHANGES.md",
 "uncertainties": "/app/output/UNCERTAINTIES.md",
 "summary": "已按 ctexart 模板完成方法与结果章节，共 3 页。"}
```
值若为存在的文件路径，脚本读取其文本填入（超过 20 KB 截断并保留路径）。

## 4. 状态判定（如实填写）

| status | 条件 |
|-|-|
| complete | 编译通过（`build.ok=true`），静态检查无硬错误，契约字段齐全 |
| partial | 有可编译源码但仍有未解决错误/未确认项；或引擎缺失未能编译；或材料缺口导致部分内容缺失 |
| failed | 无法产出 .tex 或 case 无法理解 |

`make_result.py --status auto` 按上表推断；只有当事实确实满足时才可用 `--status complete`。partial 必须在 `uncertainties` 或 `build.fix_suggestions` 中写明限制。

## 5. 核验要求

- 他人按 `build` 中的引擎、轮次、宏包列表与 `build/run.log` 中的命令序列可重新编译得到相同 PDF。
- `sources` 中每条可回溯到 /input 中的文件与位置；`changes` 每条含位置与依据。
- `artifacts` 为输出目录实际文件清单（脚本自动生成，不要手改）。
