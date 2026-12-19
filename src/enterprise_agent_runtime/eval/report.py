"""Markdown + JSON eval report writers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def write_reports(result: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "eval-report.json"
    md_path = out_dir / "eval-report.md"
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(result), encoding="utf-8")
    return md_path, json_path


def render_markdown(result: dict[str, Any]) -> str:
    lines = [
        "# 混合检索评测报告",
        "",
        "> 数值仅来自本仓库 `data/eval` 样本知识库，**不是**第三方公开榜单。",
        "",
        f"- 样本数：{result.get('n_queries')}",
        f"- 知识库文档数：{result.get('n_docs')}",
        f"- 切块数：{result.get('n_chunks')}",
        f"- Reranker：`{result.get('reranker')}`",
        "",
        "## 汇总",
        "",
        "| 管线 | Recall@K | MRR | Faithfulness | Relevancy |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for name, metrics in result.get("pipelines", {}).items():
        lines.append(
            f"| `{name}` | {metrics['recall_at_k']:.3f} | {metrics['mrr']:.3f} | "
            f"{metrics['faithfulness']:.3f} | {metrics['relevancy']:.3f} |"
        )
    lines += ["", "## 逐条样本", ""]
    for row in result.get("details", []):
        lines.append(f"### {row['id']}: {row['question']}")
        lines.append("")
        lines.append(f"- gold docs: `{', '.join(row['gold_doc_ids'])}`")
        for pipe, metrics in row.get("pipelines", {}).items():
            hits = ", ".join(metrics.get("retrieved_doc_ids", []))
            lines.append(
                f"- `{pipe}` recall={metrics['recall_at_k']:.2f} mrr={metrics['mrr']:.2f} "
                f"hits=[{hits}]"
            )
        lines.append("")
    return "\n".join(lines)
