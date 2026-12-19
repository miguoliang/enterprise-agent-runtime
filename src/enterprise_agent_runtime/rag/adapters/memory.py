"""In-memory vector store used for tests and offline demos."""

from __future__ import annotations

from dataclasses import dataclass

from enterprise_agent_runtime.rag.vector import VectorIndex, cosine, embed


@dataclass
class MemoryHit:
    idx: int
    score: float


class MemoryVectorStore:
    name = "memory"

    def __init__(self, texts: list[str], dim: int = 256) -> None:
        self.texts = texts
        self.index = VectorIndex(texts, dim=dim)

    def search(self, query: str, top_k: int = 8) -> list[MemoryHit]:
        scores = self.index.scores(query)
        ranked = sorted(enumerate(scores), key=lambda kv: kv[1], reverse=True)
        return [MemoryHit(idx=i, score=s) for i, s in ranked[:top_k]]

    def upsert(self, texts: list[str]) -> None:
        self.texts.extend(texts)
        self.index = VectorIndex(self.texts, dim=self.index.dim)


def score_query_against(query: str, text: str, dim: int = 256) -> float:
    return cosine(embed(query, dim), embed(text, dim))
