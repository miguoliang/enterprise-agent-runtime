from __future__ import annotations

from enterprise_agent_runtime.mcp.server import handle_request as mcp_handle
from enterprise_agent_runtime.runtime import AgentRuntime


def test_end_to_end_audit_trail(runtime: AgentRuntime) -> None:
    view = runtime.submit_task(
        "查询 ACME 账户并创建 ThinkPad 采购订单",
        actor_role="operator",
        task_id="trail-1",
    )
    runtime.approve("trail-1", view["pending_action"]["approval_id"], approved=True)
    events = runtime.audit.query(task_id="trail-1", limit=50)
    types = {e["event_type"] for e in events}
    assert "task.started" in types
    assert "agent.planner" in types
    assert "agent.researcher" in types
    assert "tool.invoke" in types
    assert "hitl.approved" in types
    assert "agent.reviewer" in types


def test_mcp_stdio_protocol_tools_list_and_call(runtime: AgentRuntime) -> None:
    listed = mcp_handle(runtime.tools, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert listed["result"]["tools"]
    called = mcp_handle(
        runtime.tools,
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "crm.get_account",
                "arguments": {"account_name": "ACME"},
                "role": "viewer",
            },
        },
    )
    assert called["result"]["isError"] is False
    init = mcp_handle(runtime.tools, {"jsonrpc": "2.0", "id": 3, "method": "initialize"})
    assert init["result"]["protocolVersion"]
