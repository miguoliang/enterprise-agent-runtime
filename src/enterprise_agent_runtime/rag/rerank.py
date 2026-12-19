"""Pluggable rerankers: local lexical/vector mix, optional BGE adapter."""

from __future__ import annotations

from typing import Protocol

from enterprise_agent_runtime.rag.tokenize import tokenize
from enterprise_agent_runtime.rag.vector import cosine, embed


class Reranker(Protocol):
    name: str

    def rerank(self, query: str, texts: list[str], scores: list[float]) -> list[float]: ...


class LocalReranker:
    """Offline reranker combining overlap, phrase bonus, and embedding cosine."""

    name = "local"

    def rerank(self, query: str, texts: list[str], scores: list[float]) -> list[float]:
        q_tokens = set(tokenize(query))
        q_vec = embed(query)
        q_lower = query.lower()
        out: list[float] = []
        for text, base in zip(texts, scores, strict=False):
            t_tokens = set(tokenize(text))
            overlap = len(q_tokens & t_tokens) / (len(q_tokens) or 1)
            phrase = 1.0 if q_lower and q_lower in text.lower() else 0.0
            semantic = cosine(q_vec, embed(text))
            out.append(0.35 * base + 0.35 * overlap + 0.2 * semantic + 0.1 * phrase)
        return out


class BGEReranker:
    """Optional FlagEmbedding BGE reranker; falls back to local if unavailable."""

    name = "bge"

    def __init__(self, model_name: str = "BAAI/bge-reranker-base") -> None:
        self.model_name = model_name
        self._model = None
        try:  # pragma: no cover - optional heavy dep
            from FlagEmbedding import FlagReranker

            self._model = FlagReranker(model_name, use_fp16=True)
        except Exception:  # noqa: BLE001
            self._fallback = LocalReranker()

    def rerank(self, query: str, texts: list[str], scores: list[float]) -> list[float]:
        if self._model is None:
            return self._fallback.rerank(query, texts, scores)
        pairs = [[query, text] for text in texts]  # pragma: no cover
        return [float(s) for s in self._model.compute_score(pairs, normalize=True)]


def get_reranker(name: str) -> Reranker:
    if name == "bge":
        return BGEReranker()
    return LocalReranker()
