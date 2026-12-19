"""Hybrid retrieval: BM25 + vector + RRF + rerank, with vector-only comparison."""

from __future__ import annotations

from typing import Any, Literal

from enterprise_agent_runtime.observability.tracing import traced
from enterprise_agent_runtime.rag.adapters.memory import MemoryVectorStore
from enterprise_agent_runtime.rag.bm25 import BM25Index
from enterprise_agent_runtime.rag.rerank import Reranker, get_reranker
from enterprise_agent_runtime.rag.rrf import reciprocal_rank_fusion
from enterprise_agent_runtime.rag.store import DocumentChunk, load_knowledge_dir
from enterprise_agent_runtime.types import RetrievedChunk

RetrievalMode = Literal["vector", "bm25", "hybrid", "hybrid_rerank"]


class HybridRetriever:
    def __init__(
        self,
        chunks: list[DocumentChunk],
        *,
        dim: int = 256,
        reranker: Reranker | None = None,
        vector_store: MemoryVectorStore | None = None,
    ) -> None:
        self.chunks = chunks
        self.texts = [c.text for c in chunks]
        self.bm25 = BM25Index(self.texts)
        self.vectors = vector_store or MemoryVectorStore(self.texts, dim=dim)
        self.reranker = reranker or get_reranker("local")

    @classmethod
    def from_settings(cls, knowledge_dir, *, dim: int, reranker_name: str) -> HybridRetriever:
        chunks = load_knowledge_dir(knowledge_dir)
        return cls(chunks, dim=dim, reranker=get_reranker(reranker_name))

    def retrieve(
        self,
        query: str,
        *,
        mode: RetrievalMode = "hybrid_rerank",
        top_k: int = 8,
        rerank_top_k: int = 4,
    ) -> list[RetrievedChunk]:
        with traced("rag.retrieve", {"rag.mode": mode, "rag.top_k": top_k}):
            n = len(self.chunks)
            if n == 0:
                return []
            bm25_scores = self.bm25.scores(query)
            vector_scores = self.vectors.index.scores(query)

            def top_indices(scores: list[float], k: int) -> list[int]:
                return [
                    i for i, _ in sorted(enumerate(scores), key=lambda kv: kv[1], reverse=True)[:k]
                ]

            fetch_k = min(n, max(top_k * 3, top_k))
            if mode == "vector":
                fused = [(i, vector_scores[i]) for i in top_indices(vector_scores, fetch_k)]
            elif mode == "bm25":
                fused = [(i, bm25_scores[i]) for i in top_indices(bm25_scores, fetch_k)]
            else:
                fused = reciprocal_rank_fusion(
                    [top_indices(bm25_scores, fetch_k), top_indices(vector_scores, fetch_k)]
                )

            candidate_idx = [i for i, _ in fused[: max(fetch_k, rerank_top_k)]]
            candidate_scores = [dict(fused).get(i, 0.0) for i in candidate_idx]
            if mode == "hybrid_rerank" and candidate_idx:
                texts = [self.texts[i] for i in candidate_idx]
                reranked = self.reranker.rerank(query, texts, candidate_scores)
                order = sorted(
                    zip(candidate_idx, reranked, strict=False),
                    key=lambda kv: kv[1],
                    reverse=True,
                )
            else:
                order = list(zip(candidate_idx, candidate_scores, strict=False))

            limit = rerank_top_k if mode == "hybrid_rerank" else top_k
            results: list[RetrievedChunk] = []
            for idx, score in order[:limit]:
                chunk = self.chunks[idx]
                results.append(
                    RetrievedChunk(
                        doc_id=chunk.doc_id,
                        chunk_id=chunk.chunk_id,
                        title=chunk.title,
                        text=chunk.text,
                        score=float(score),
                        source=chunk.source,
                        metadata=dict(chunk.metadata),
                    )
                )
            return results

    def as_context(self, hits: list[RetrievedChunk]) -> str:
        parts = []
        for hit in hits:
            parts.append(f"[{hit.doc_id} | {hit.title} | score={hit.score:.4f}]\n{hit.text}")
        return "\n\n---\n\n".join(parts)

    def stats(self) -> dict[str, Any]:
        return {
            "chunks": len(self.chunks),
            "docs": len({c.doc_id for c in self.chunks}),
            "reranker": getattr(self.reranker, "name", "unknown"),
            "vector_backend": getattr(self.vectors, "name", "memory"),
        }
