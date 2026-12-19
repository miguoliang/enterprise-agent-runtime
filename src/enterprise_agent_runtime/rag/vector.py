"""Deterministic hashing embeddings + cosine similarity (no model download)."""

from __future__ import annotations

import hashlib
import math

from enterprise_agent_runtime.rag.tokenize import tokenize


def embed(text: str, dim: int = 256) -> list[float]:
    vec = [0.0] * dim
    for tok in tokenize(text):
        digest = hashlib.md5(tok.encode("utf-8")).digest()
        h1 = int.from_bytes(digest[:8], "little")
        h2 = int.from_bytes(digest[8:], "little")
        vec[h1 % dim] += 1.0
        vec[h2 % dim] -= 0.35
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def cosine(a: list[float], b: list[float]) -> float:
    return float(sum(x * y for x, y in zip(a, b, strict=False)))


class VectorIndex:
    def __init__(self, corpus: list[str], dim: int = 256) -> None:
        self.dim = dim
        self.vectors = [embed(doc, dim) for doc in corpus]

    def scores(self, query: str) -> list[float]:
        q = embed(query, self.dim)
        return [cosine(q, v) for v in self.vectors]
