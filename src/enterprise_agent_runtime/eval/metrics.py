"""Ragas-style retrieval & generation metrics on the sample dataset."""

from __future__ import annotations

import re

from enterprise_agent_runtime.rag.tokenize import tokenize
from enterprise_agent_runtime.types import RetrievedChunk


def recall_at_k(gold_ids: list[str], retrieved: list[RetrievedChunk], k: int) -> float:
    if not gold_ids:
        return 0.0
    got = {h.doc_id for h in retrieved[:k]}
    return len(got.intersection(gold_ids)) / len(set(gold_ids))


def mrr(gold_ids: list[str], retrieved: list[RetrievedChunk]) -> float:
    gold = set(gold_ids)
    for rank, hit in enumerate(retrieved, start=1):
        if hit.doc_id in gold:
            return 1.0 / rank
    return 0.0


def _sentences(text: str) -> list[str]:
    parts = re.split(r"[。.!?\n]+", text)
    return [p.strip() for p in parts if len(p.strip()) >= 4]


def faithfulness(answer: str, context: str) -> float:
    """Heuristic: share of answer sentences whose tokens overlap the context."""
    sents = _sentences(answer)
    if not sents:
        return 0.0
    ctx = set(tokenize(context))
    if not ctx:
        return 0.0
    supported = 0
    for sent in sents:
        toks = set(tokenize(sent))
        if not toks:
            continue
        overlap = len(toks & ctx) / len(toks)
        if overlap >= 0.25:
            supported += 1
    return supported / len(sents)


def answer_relevancy(answer: str, question: str) -> float:
    q = set(tokenize(question))
    a = set(tokenize(answer))
    if not q or not a:
        return 0.0
    return len(q & a) / len(q)


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0
