from __future__ import annotations

from enterprise_agent_runtime.agents.nodes import TransientNodeError
from enterprise_agent_runtime.runtime import AgentRuntime


def test_planner_researcher_executor_reviewer_flow(runtime: AgentRuntime) -> None:
    view = runtime.submit_task(
        "查询 ACME 账户并创建 50 台 ThinkPad 采购订单",
        actor_role="operator",
        task_id="orch-1",
    )
    assert view["plan"], "planner should produce steps"
    assert view["research_notes"], "researcher should write notes"
    assert any(
        d["doc_id"].startswith("pol-proc") or "fin-po" in d["doc_id"]
        for d in view["retrieved_docs"]
    )
    assert view["status"] == "awaiting_approval"
    reads = [a for a in view["actions"] if a["name"] == "crm.get_account"]
    assert reads and reads[0]["ok"]


def test_researcher_retries_on_transient_error(runtime: AgentRuntime, monkeypatch) -> None:
    calls = {"n": 0}
    real_complete = runtime.gateway.complete

    def flaky_complete(**kwargs):
        extra = kwargs.get("extra") or {}
        if extra.get("role") == "researcher":
            calls["n"] += 1
            if calls["n"] < 3:
                raise TransientNodeError("llm blip")
        return real_complete(**kwargs)

    monkeypatch.setattr(runtime.gateway, "complete", flaky_complete)
    view = runtime.submit_task("查询 ACME 账户状态", actor_role="analyst", task_id="retry-1")
    assert view["research_notes"]
    assert calls["n"] >= 3
