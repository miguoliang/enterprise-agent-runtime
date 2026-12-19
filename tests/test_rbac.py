from __future__ import annotations

import pytest

from enterprise_agent_runtime.exceptions import RbacDenied
from enterprise_agent_runtime.runtime import AgentRuntime
from enterprise_agent_runtime.types import Principal


def test_viewer_cannot_write(runtime: AgentRuntime) -> None:
    principal = Principal("v1", "viewer", "acme-corp")
    with pytest.raises(RbacDenied):
        runtime.tools.invoke(
            "crm.update_account",
            {"account_name": "ACME", "fields": {"status": "paused"}},
            principal,
        )


def test_viewer_can_read(runtime: AgentRuntime) -> None:
    principal = Principal("v1", "viewer", "acme-corp")
    result = runtime.tools.invoke("crm.get_account", {"account_name": "ACME"}, principal)
    assert result.ok
    assert result.output["credit_tier"] == "A"


def test_unknown_role_denied(runtime: AgentRuntime) -> None:
    with pytest.raises(RbacDenied):
        runtime.tools.authorize(Principal("x", "intern", "t"), "crm.get_account")


def test_graph_records_rbac_error_for_viewer_write_goal(runtime: AgentRuntime) -> None:
    view = runtime.submit_task(
        "查询 ACME 并创建 ThinkPad 采购订单",
        actor_role="viewer",
        task_id="rbac-graph",
    )
    # Viewer cannot request create_po; executor should record denial and skip HITL.
    assert view["status"] in {"completed", "rejected"}
    assert view["pending_action"] is None
    assert view["errors"] or any(not a.get("ok") for a in view["actions"])
