from __future__ import annotations

from enterprise_agent_runtime.runtime import AgentRuntime
from enterprise_agent_runtime.types import Principal


def test_operator_high_risk_pauses_for_human(runtime: AgentRuntime) -> None:
    view = runtime.submit_task(
        "创建 ThinkPad 采购订单并查询 ACME 账户",
        actor_role="operator",
        task_id="hitl-1",
    )
    assert view["status"] == "awaiting_approval"
    assert view["pending_action"]["tool"] == "erp.create_po"
    pending = runtime.approvals.pending_for_task("hitl-1")
    assert pending and pending[0]["status"] == "pending"
    # PO must not exist yet
    created = [p for p in runtime.systems.pos.values() if p.get("status") == "created"]
    assert created == []


def test_approver_role_auto_executes_high_risk(runtime: AgentRuntime) -> None:
    view = runtime.submit_task(
        "查询 ACME 并创建 ThinkPad 采购订单",
        actor_role="approver",
        actor_id="cfo",
        task_id="hitl-auto",
    )
    assert view["status"] == "completed"
    assert any(a.get("name") == "erp.create_po" and a.get("ok") for a in view["actions"])


def test_tool_level_hitl_flag(runtime: AgentRuntime) -> None:
    principal = Principal("op", "operator", "acme-corp")
    result = runtime.tools.invoke(
        "erp.create_po",
        {"vendor": "Lenovo", "item": "ThinkPad T14", "qty": 1, "unit_price": 10},
        principal,
        task_id="direct",
    )
    assert result.error == "hitl_required"
    bypass = runtime.tools.invoke(
        "erp.create_po",
        {"vendor": "Lenovo", "item": "ThinkPad T14", "qty": 1, "unit_price": 10},
        principal,
        task_id="direct",
        bypass_hitl=True,
    )
    assert bypass.ok
