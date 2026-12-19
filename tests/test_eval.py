from __future__ import annotations

from enterprise_agent_runtime.config import Settings
from enterprise_agent_runtime.eval.metrics import faithfulness, mrr, recall_at_k
from enterprise_agent_runtime.eval.report import write_reports
from enterprise_agent_runtime.eval.runner import EvaluationRunner
from enterprise_agent_runtime.types import RetrievedChunk


def test_metrics_helpers() -> None:
    hits = [
        RetrievedChunk("b", "b::0", "B", "x", 0.1, "b.md"),
        RetrievedChunk("a", "a::0", "A", "y", 0.2, "a.md"),
    ]
    assert recall_at_k(["a"], hits, 2) == 1.0
    assert mrr(["a"], hits) == 0.5
    assert faithfulness("金额 100000 会签", "单笔金额 100000 必须会签") > 0
    assert faithfulness("完全不相关的幻觉内容 xyzabc", "采购政策阈值") < 1


def test_eval_runner_writes_reports(tmp_settings: Settings, tmp_path) -> None:
    runner = EvaluationRunner(tmp_settings)
    result = runner.run(k=4)
    assert result["n_queries"] == 6
    assert "vector_only" in result["pipelines"]
    assert "hybrid_rerank" in result["pipelines"]
    for pipe in result["pipelines"].values():
        assert 0.0 <= pipe["recall_at_k"] <= 1.0
        assert 0.0 <= pipe["mrr"] <= 1.0
    md, js = write_reports(result, tmp_path)
    assert md.exists() and js.exists()
    text = md.read_text(encoding="utf-8")
    assert "不是" in text and "第三方" in text
    # Hybrid should be at least as useful as vector on this lexical-heavy sample set
    # (not a public benchmark — sample dataset only).
    assert result["pipelines"]["hybrid_rerank"]["recall_at_k"] >= 0.5
