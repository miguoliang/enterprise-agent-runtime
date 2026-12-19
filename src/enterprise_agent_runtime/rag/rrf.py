"""Reciprocal Rank Fusion."""

from __future__ import annotations


def reciprocal_rank_fusion(
    ranked_lists: list[list[int]],
    k: int = 60,
) -> list[tuple[int, float]]:
    """Merge multiple rankings of document indices.

    Returns indices sorted by descending RRF score.
    """
    scores: dict[int, float] = {}
    for ranking in ranked_lists:
        for rank, doc_idx in enumerate(ranking, start=1):
            scores[doc_idx] = scores.get(doc_idx, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
