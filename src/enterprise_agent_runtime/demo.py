"""Offline end-to-end demo: multi-agent → hybrid RAG → HITL write → resume → audit."""

from __future__ import annotations

import json
from typing import Any

from enterprise_agent_runtime.config import Settings
from enterprise_agent_runtime.runtime import AgentRuntime

DEMO_GOAL = (
    "查询 ACME 公司账户状态，检索笔记本电脑采购政策 POL-PROC-004 与资产白名单，"
    "并创建一份 50 台 ThinkPad T14 的采购订单。"
)


def _print(title: str, payload: Any) -> None:
    print(f"\n=== {title} ===")
    if isinstance(payload, (dict, list)):
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    else:
        print(payload)


def run_demo(
    *,
    auto_approve: bool = True,
    simulate_interrupt: bool = True,
    settings: Settings | None = None,
) -> dict[str, Any]:
    runtime = AgentRuntime(settings)
    try:
        print("Enterprise Agent Runtime — offline mock demo")
        print(f"checkpoint backend: {runtime.settings.checkpoint_backend}")
        print(f"llm: {runtime.settings.llm_model}")
        view = runtime.submit_task(
            DEMO_GOAL,
            tenant_id="acme-corp",
            actor_id="operator-1",
            actor_role="operator",
            task_id="demo-po-001",
        )
        _print(
            "task after first run (expect awaiting_approval)",
            {
                "task_id": view["task_id"],
                "status": view["status"],
                "plan": view["plan"],
                "research_notes": view["research_notes"],
                "retrieved_doc_ids": [d.get("doc_id") for d in view["retrieved_docs"]],
                "actions": view["actions"],
                "pending_action": view["pending_action"],
                "interrupts": view["interrupts"],
            },
        )
        if simulate_interrupt and view["status"] == "awaiting_approval":
            checkpoints = runtime.checkpoints_for(view["task_id"])
            _print("durable checkpoints (paused at HITL)", checkpoints[:6])

        if view["status"] == "awaiting_approval" and auto_approve:
            approval_id = (view["pending_action"] or {}).get("approval_id")
            if not approval_id and view["approvals"]:
                approval_id = view["approvals"][0]["id"]
            print(f"\nHuman-in-the-loop: approving {approval_id} ...")
            view = runtime.approve(
                view["task_id"],
                approval_id,
                approved=True,
                actor_id="cfo-approver",
            )
            _print(
                "task after resume",
                {
                    "status": view["status"],
                    "actions": view["actions"],
                    "review": view["review"],
                    "token_usage": view["token_usage"],
                    "errors": view["errors"],
                },
            )

        audit = runtime.audit.query(task_id=view["task_id"], limit=20)
        _print("audit log (PII-redacted)", audit)
        _print("gateway metrics", runtime.gateway.metrics())

        pos = [a for a in view["actions"] if a.get("name") == "erp.create_po" and a.get("ok")]
        assert view["status"] in {"completed", "rejected"}
        if auto_approve:
            assert pos, "expected an approved purchase order to be created"
        print("\nDemo completed successfully.")
        return view
    finally:
        runtime.close()


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run the offline enterprise agent demo")
    parser.add_argument("--no-approve", action="store_true", help="stop at HITL without resuming")
    args = parser.parse_args(argv)
    run_demo(auto_approve=not args.no_approve)
    return 0
