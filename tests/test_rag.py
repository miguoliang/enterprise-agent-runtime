from __future__ import annotations

from enterprise_agent_runtime.rag.pipeline import HybridRetriever
from enterprise_agent_runtime.rag.rrf import reciprocal_rank_fusion
from enterprise_agent_runtime.runtime import AgentRuntime


def test_hybrid_retrieves_policy_code(runtime: AgentRuntime) -> None:
    hits = runtime.retriever.retrieve(
        "POL-PROC-004 金额阈值 CFO 会签",
        mode="hybrid_rerank",
        top_k=8,
        rerank_top_k=4,
    )
    ids = [h.doc_id for h in hits]
    assert "pol-proc-004-laptop-procurement" in ids


def test_vector_only_vs_hybrid_structure(runtime: AgentRuntime) -> None:
    q = "VND-LENOVO-01 供应商编码"
    vector = runtime.retriever.retrieve(q, mode="vector", top_k=4)
    hybrid = runtime.retriever.retrieve(q, mode="hybrid_rerank", rerank_top_k=4)
    assert vector and hybrid
    assert any(h.doc_id == "vnd-onb-03-vendor-onboarding" for h in hybrid)


def test_rrf_merges_rankings() -> None:
    fused = reciprocal_rank_fusion([[0, 1, 2], [2, 0, 3]], k=60)
    assert fused[0][0] in {0, 2}
    assert {i for i, _ in fused} == {0, 1, 2, 3}


def test_empty_knowledge_dir(tmp_path) -> None:
    retriever = HybridRetriever.from_settings(tmp_path, dim=32, reranker_name="local")
    assert retriever.retrieve("anything") == []
