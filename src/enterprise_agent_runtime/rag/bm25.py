"""Okapi BM25 lexical ranker (pure Python)."""

from __future__ import annotations

import math

from enterprise_agent_runtime.rag.tokenize import tokenize


class BM25Index:
    def __init__(self, corpus: list[str], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.docs = [tokenize(doc) for doc in corpus]
        self.n = len(self.docs)
        self.doc_len = [len(d) or 1 for d in self.docs]
        self.avgdl = (sum(self.doc_len) / self.n) if self.n else 1.0
        self.df: dict[str, int] = {}
        self.tf: list[dict[str, int]] = []
        for doc in self.docs:
            counts: dict[str, int] = {}
            for tok in doc:
                counts[tok] = counts.get(tok, 0) + 1
            self.tf.append(counts)
            for tok in counts:
                self.df[tok] = self.df.get(tok, 0) + 1
        self.idf = {
            tok: math.log(1 + (self.n - df + 0.5) / (df + 0.5)) for tok, df in self.df.items()
        }

    def scores(self, query: str) -> list[float]:
        q_tokens = tokenize(query)
        out = [0.0] * self.n
        for i, tf in enumerate(self.tf):
            score = 0.0
            dl = self.doc_len[i]
            for tok in q_tokens:
                freq = tf.get(tok, 0)
                if not freq:
                    continue
                idf = self.idf.get(tok, 0.0)
                denom = freq + self.k1 * (1 - self.b + self.b * dl / self.avgdl)
                score += idf * (freq * (self.k1 + 1) / denom)
            out[i] = score
        return out
