"""Compare vector-only vs hybrid+rerank on the sample enterprise dataset."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from enterprise_agent_runtime.config import Settings, get_settings
from enterprise_agent_runtime.eval.metrics import (
    answer_relevancy,
    faithfulness,
    mean,
    mrr,
    recall_at_k,
)
from enterprise_agent_runtime.eval.report import write_reports
from enterprise_agent_runtime.rag.pipeline import HybridRetriever, RetrievalMode


def _synthetic_answer(question: str, context: str) -> str:
    """Offline generation stand-in: quote the top context span plus the question topic."""
    snippet = context.split("\n\n---\n\n")[0] if context else ""
    return f"针对问题「{question}」，依据知识库：{snippet[:500]}"


class EvaluationRunner:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.retriever = HybridRetriever.from_settings(
            self.settings.knowledge_dir,
            dim=self.settings.embedding_dim,
            reranker_name=self.settings.reranker,
        )

    def load_dataset(self) -> list[dict[str, Any]]:
        path = Path(self.settings.eval_dataset)
        return json.loads(path.read_text(encoding="utf-8"))

    def run(self, k: int | None = None) -> dict[str, Any]:
        dataset = self.load_dataset()
        k = k or self.settings.rerank_top_k
        modes: list[tuple[str, RetrievalMode]] = [
            ("vector_only", "vector"),
            ("hybrid_rerank", "hybrid_rerank"),
        ]
        pipeline_scores: dict[str, dict[str, list[float]]] = {
            name: {"recall_at_k": [], "mrr": [], "faithfulness": [], "relevancy": []}
            for name, _ in modes
        }
        details: list[dict[str, Any]] = []
        for row in dataset:
            question = row["question"]
            gold = list(row["gold_doc_ids"])
            item: dict[str, Any] = {
                "id": row["id"],
                "question": question,
                "gold_doc_ids": gold,
                "pipelines": {},
            }
            for name, mode in modes:
                hits = self.retriever.retrieve(
                    question,
                    mode=mode,
                    top_k=self.settings.retrieval_top_k,
                    rerank_top_k=k,
                )
                context = self.retriever.as_context(hits)
                answer = _synthetic_answer(question, context)
                rec = recall_at_k(gold, hits, k)
                rr = mrr(gold, hits)
                faith = faithfulness(answer, context)
                rel = answer_relevancy(answer, question)
                pipeline_scores[name]["recall_at_k"].append(rec)
                pipeline_scores[name]["mrr"].append(rr)
                pipeline_scores[name]["faithfulness"].append(faith)
                pipeline_scores[name]["relevancy"].append(rel)
                item["pipelines"][name] = {
                    "recall_at_k": rec,
                    "mrr": rr,
                    "faithfulness": faith,
                    "relevancy": rel,
                    "retrieved_doc_ids": [h.doc_id for h in hits],
                    "scores": [round(h.score, 4) for h in hits],
                }
            details.append(item)

        pipelines = {
            name: {metric: round(mean(vals), 4) for metric, vals in scores.items()}
            for name, scores in pipeline_scores.items()
        }
        stats = self.retriever.stats()
        return {
            "dataset": "data/eval (sample knowledge base, not a public benchmark)",
            "n_queries": len(dataset),
            "n_docs": stats["docs"],
            "n_chunks": stats["chunks"],
            "k": k,
            "reranker": stats["reranker"],
            "pipelines": pipelines,
            "details": details,
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run hybrid vs vector retrieval evaluation")
    parser.add_argument("--out", default=None, help="output directory for reports")
    args = parser.parse_args(argv)
    settings = get_settings()
    settings.ensure_dirs()
    runner = EvaluationRunner(settings)
    result = runner.run()
    out_dir = Path(args.out) if args.out else settings.reports_dir
    md_path, json_path = write_reports(result, out_dir)
    print(json.dumps(result["pipelines"], ensure_ascii=False, indent=2))
    print(f"wrote {md_path}")
    print(f"wrote {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
