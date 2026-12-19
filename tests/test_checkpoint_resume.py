from __future__ import annotations

from enterprise_agent_runtime.config import Settings
from enterprise_agent_runtime.runtime import AgentRuntime


def test_sqlite_checkpoint_survives_new_runtime(tmp_settings: Settings) -> None:
    first = AgentRuntime(tmp_settings)
    try:
        view = first.submit_task(
            "查询 ACME 并创建 ThinkPad 采购订单",
            actor_role="operator",
            task_id="persist-1",
        )
        assert view["status"] == "awaiting_approval"
        approval_id = view["pending_action"]["approval_id"]
    finally:
        first.close()

    second = AgentRuntime(tmp_settings)
    try:
        restored = second.get_task("persist-1")
        assert restored["status"] == "awaiting_approval"
        resumed = second.approve("persist-1", approval_id, approved=True)
        assert resumed["status"] == "completed"
        assert any(a.get("name") == "erp.create_po" and a.get("ok") for a in resumed["actions"])
        history = second.checkpoints_for("persist-1")
        assert len(history) >= 3
    finally:
        second.close()


def test_reject_path_does_not_create_po(runtime: AgentRuntime) -> None:
    view = runtime.submit_task(
        "为 ACME 创建 50 台 ThinkPad 采购订单",
        actor_role="operator",
        task_id="reject-1",
    )
    approval_id = view["pending_action"]["approval_id"]
    done = runtime.approve("reject-1", approval_id, approved=False)
    assert done["status"] in {"rejected", "completed"}
    assert not any(a.get("name") == "erp.create_po" and a.get("ok") for a in done["actions"])
    created = [po for po in runtime.systems.pos.values() if po.get("status") == "created"]
    assert created == []
