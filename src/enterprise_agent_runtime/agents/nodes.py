"""Planner → Researcher → Executor → Approval gate → Reviewer node implementations."""

from __future__ import annotations

import json
from contextlib import suppress
from typing import Any

from enterprise_agent_runtime.agents.prompts import DEFAULT_PROMPTS
from enterprise_agent_runtime.agents.state import AgentState
from enterprise_agent_runtime.exceptions import ContentFilterBlocked, RbacDenied
from enterprise_agent_runtime.observability.tracing import traced
from enterprise_agent_runtime.types import Principal, RetrievedChunk


def _parse_json(text: str) -> dict[str, Any]:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start : end + 1])
        return {"text": text}


def _principal(state: AgentState) -> Principal:
    return Principal(
        actor_id=state.get("actor_id") or "system",
        role=state.get("actor_role") or "operator",
        tenant_id=state.get("tenant_id") or "default",
    )


def _chunk_to_dict(chunk: RetrievedChunk) -> dict[str, Any]:
    return {
        "doc_id": chunk.doc_id,
        "chunk_id": chunk.chunk_id,
        "title": chunk.title,
        "text": chunk.text,
        "score": chunk.score,
        "source": chunk.source,
    }


def make_nodes(runtime: Any) -> dict[str, Any]:
    def planner(state: AgentState) -> dict[str, Any]:
        with traced("agent.planner", {"ear.task_id": state.get("task_id", "")}):
            prompt = runtime.prompts.get("planner")
            goal = runtime.filters.check_input(state["goal"])
            completion = runtime.gateway.complete(
                messages=[
                    {"role": "system", "content": "You are the Planner agent."},
                    {"role": "user", "content": prompt.template.format(goal=goal)},
                ],
                tenant_id=state["tenant_id"],
                task_id=state["task_id"],
                extra={"role": "planner", "goal": goal},
            )
            data = _parse_json(completion.text)
            steps = list(data.get("steps") or [])
            runtime.audit.log(
                "agent.planner",
                tenant_id=state["tenant_id"],
                task_id=state["task_id"],
                actor_id=state.get("actor_id"),
                payload={
                    "steps": steps,
                    "prompt_version": prompt.version,
                    "model": completion.model,
                },
            )
            return {
                "plan": steps,
                "status": "researching",
                "prompt_versions": {"planner": prompt.version},
                "events": ["planner"],
            }

    def researcher(state: AgentState) -> dict[str, Any]:
        with traced("agent.researcher", {"ear.task_id": state.get("task_id", "")}):
            query = " ".join(state.get("plan") or []) or state["goal"]
            hits = runtime.retriever.retrieve(
                query,
                mode="hybrid_rerank",
                top_k=runtime.settings.retrieval_top_k,
                rerank_top_k=runtime.settings.rerank_top_k,
            )
            context = runtime.retriever.as_context(hits)
            prompt = runtime.prompts.get("researcher")
            completion = runtime.gateway.complete(
                messages=[
                    {"role": "system", "content": "You are the Researcher agent."},
                    {
                        "role": "user",
                        "content": prompt.template.format(
                            goal=state["goal"],
                            plan="\n".join(state.get("plan") or []),
                            context=context,
                        ),
                    },
                ],
                tenant_id=state["tenant_id"],
                task_id=state["task_id"],
                extra={
                    "role": "researcher",
                    "goal": state["goal"],
                    "context": context,
                    "doc_ids": [h.doc_id for h in hits],
                },
            )
            data = _parse_json(completion.text)
            notes = str(data.get("notes") or completion.text)
            runtime.audit.log(
                "agent.researcher",
                tenant_id=state["tenant_id"],
                task_id=state["task_id"],
                actor_id=state.get("actor_id"),
                payload={"doc_ids": [h.doc_id for h in hits], "prompt_version": prompt.version},
            )
            return {
                "retrieved_docs": [_chunk_to_dict(h) for h in hits],
                "research_notes": [notes],
                "status": "executing",
                "prompt_versions": {"researcher": prompt.version},
                "events": ["researcher"],
            }

    def executor(state: AgentState) -> dict[str, Any]:
        with traced("agent.executor", {"ear.task_id": state.get("task_id", "")}):
            prompt = runtime.prompts.get("executor")
            tools_blob = json.dumps(runtime.tools.list_tools(), ensure_ascii=False)
            completion = runtime.gateway.complete(
                messages=[
                    {"role": "system", "content": "You are the Executor agent."},
                    {
                        "role": "user",
                        "content": prompt.template.format(
                            tools=tools_blob,
                            goal=state["goal"],
                            plan="\n".join(state.get("plan") or []),
                            notes="\n".join(state.get("research_notes") or []),
                        ),
                    },
                ],
                tenant_id=state["tenant_id"],
                task_id=state["task_id"],
                extra={"role": "executor", "goal": state["goal"]},
            )
            data = _parse_json(completion.text)
            calls = list(data.get("tool_calls") or [])
            principal = _principal(state)
            executed: list[dict[str, Any]] = []
            pending: dict[str, Any] | None = None
            errors: list[str] = []
            for call in calls:
                name = call.get("name")
                arguments = call.get("arguments") or {}
                try:
                    decision = runtime.tools.authorize(principal, name)
                except (RbacDenied, ContentFilterBlocked, Exception) as exc:
                    errors.append(str(exc))
                    executed.append({"name": name, "ok": False, "error": str(exc)})
                    continue
                if decision.require_hitl:
                    approval = runtime.approvals.create(
                        task_id=state["task_id"],
                        tenant_id=state["tenant_id"],
                        tool=name,
                        arguments=arguments,
                        reason=decision.reason,
                    )
                    pending = {
                        "approval_id": approval["id"],
                        "tool": name,
                        "arguments": arguments,
                        "reason": decision.reason,
                    }
                    # High-risk writes wait; continue collecting reads only.
                    continue
                result = runtime.tools.invoke(name, arguments, principal, task_id=state["task_id"])
                executed.append(
                    {
                        "name": result.name,
                        "ok": result.ok,
                        "output": result.output,
                        "error": result.error,
                        "risk": result.risk,
                    }
                )
            status = "awaiting_approval" if pending else "reviewing"
            return {
                "actions": executed,
                "pending_action": pending,
                "status": status,
                "errors": errors,
                "prompt_versions": {"executor": prompt.version},
                "events": ["executor"],
            }

    def approval_gate(state: AgentState) -> dict[str, Any]:
        pending = state.get("pending_action")
        if not pending:
            return {"status": "reviewing", "events": ["approval_gate_skip"]}
        from langgraph.types import interrupt

        decision = interrupt(
            {
                "question": "Approve high-risk MCP write?",
                "approval_id": pending.get("approval_id"),
                "tool": pending.get("tool"),
                "arguments": pending.get("arguments"),
                "reason": pending.get("reason"),
            }
        )
        approved = _is_approved(decision)
        actor = state.get("actor_id") or "human"
        approval_id = pending.get("approval_id")
        if approval_id:
            with suppress(Exception):
                runtime.approvals.decide(approval_id, approved=approved, actor_id=actor)
        if not approved:
            runtime.audit.log(
                "hitl.rejected",
                tenant_id=state["tenant_id"],
                task_id=state["task_id"],
                actor_id=actor,
                payload=pending,
            )
            return {
                "pending_action": None,
                "status": "reviewing",
                "errors": ["human rejected high-risk write"],
                "events": ["hitl_rejected"],
            }
        principal = _principal(state)
        result = runtime.tools.invoke(
            pending["tool"],
            pending.get("arguments") or {},
            principal,
            task_id=state["task_id"],
            bypass_hitl=True,
        )
        runtime.audit.log(
            "hitl.approved",
            tenant_id=state["tenant_id"],
            task_id=state["task_id"],
            actor_id=actor,
            payload={"tool": pending["tool"], "ok": result.ok},
        )
        return {
            "pending_action": None,
            "status": "reviewing",
            "actions": [
                {
                    "name": result.name,
                    "ok": result.ok,
                    "output": result.output,
                    "error": result.error,
                    "risk": result.risk,
                    "hitl": True,
                }
            ],
            "events": ["hitl_approved"],
        }

    def reviewer(state: AgentState) -> dict[str, Any]:
        with traced("agent.reviewer", {"ear.task_id": state.get("task_id", "")}):
            prompt = runtime.prompts.get("reviewer")
            rejected = any("rejected" in e for e in (state.get("errors") or []))
            completion = runtime.gateway.complete(
                messages=[
                    {"role": "system", "content": "You are the Reviewer agent."},
                    {
                        "role": "user",
                        "content": prompt.template.format(
                            goal=state["goal"],
                            actions=json.dumps(
                                state.get("actions") or [], ensure_ascii=False, default=str
                            ),
                            errors=json.dumps(state.get("errors") or [], ensure_ascii=False),
                        ),
                    },
                ],
                tenant_id=state["tenant_id"],
                task_id=state["task_id"],
                extra={"role": "reviewer", "goal": state["goal"], "rejected": rejected},
            )
            data = _parse_json(completion.text)
            status = "rejected" if data.get("verdict") == "reject" or rejected else "completed"
            usage = runtime.gateway.budget.remaining(state["tenant_id"], state["task_id"])
            runtime.audit.log(
                "agent.reviewer",
                tenant_id=state["tenant_id"],
                task_id=state["task_id"],
                actor_id=state.get("actor_id"),
                payload={"verdict": data.get("verdict"), "status": status},
            )
            return {
                "review": data,
                "status": status,
                "token_usage": usage,
                "prompt_versions": {"reviewer": prompt.version},
                "events": ["reviewer"],
            }

    return {
        "planner": planner,
        "researcher": with_retry(researcher, attempts=3),
        "executor": executor,
        "approval_gate": approval_gate,
        "reviewer": reviewer,
    }


def with_retry(fn, attempts: int = 3):
    def wrapped(state: AgentState) -> dict[str, Any]:
        last: Exception | None = None
        for _ in range(attempts):
            try:
                return fn(state)
            except TransientNodeError as exc:
                last = exc
        assert last is not None
        raise last

    wrapped.__name__ = getattr(fn, "__name__", "retried")
    return wrapped


class TransientNodeError(RuntimeError):
    """Injected in tests to exercise automatic retry."""


def _is_approved(decision: Any) -> bool:
    if decision is True:
        return True
    if decision is False or decision is None:
        return False
    if isinstance(decision, str):
        return decision.lower() in {"approve", "approved", "yes", "true"}
    if isinstance(decision, dict):
        if "approved" in decision:
            return bool(decision["approved"])
        if decision.get("decision") in {"approve", "approved"}:
            return True
        if decision.get("decision") in {"reject", "rejected"}:
            return False
    return False


# Imported by tests that monkeypatch retry.
RESEARCHER_PROMPT = DEFAULT_PROMPTS["researcher"]
