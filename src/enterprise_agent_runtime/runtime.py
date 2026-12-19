"""Composition root: wires gateway, MCP, RAG, graph, and durable checkpoints."""

from __future__ import annotations

import uuid
from typing import Any

from langgraph.types import Command

from enterprise_agent_runtime.agents.graph import (
    build_graph,
    interrupt_payloads,
    thread_config,
)
from enterprise_agent_runtime.agents.prompts import DEFAULT_PROMPTS, PLANNER_V2
from enterprise_agent_runtime.checkpointing.factory import CheckpointFactory
from enterprise_agent_runtime.config import Settings, get_settings
from enterprise_agent_runtime.db import open_sqlite
from enterprise_agent_runtime.exceptions import TaskNotFound
from enterprise_agent_runtime.gateway.budget import TokenBudget
from enterprise_agent_runtime.gateway.client import ModelGateway
from enterprise_agent_runtime.gateway.versions import PromptRegistry
from enterprise_agent_runtime.mcp.hitl import ApprovalStore
from enterprise_agent_runtime.mcp.registry import ToolRegistry
from enterprise_agent_runtime.mcp.tools import EnterpriseSystems, build_tool_specs
from enterprise_agent_runtime.observability.langfuse import LangfuseHook
from enterprise_agent_runtime.observability.metrics import MetricsRegistry
from enterprise_agent_runtime.observability.tracing import configure_tracing
from enterprise_agent_runtime.rag.pipeline import HybridRetriever
from enterprise_agent_runtime.safety.audit import AuditLogger
from enterprise_agent_runtime.safety.filters import ContentFilter
from enterprise_agent_runtime.safety.pii import PiiRedactor
from enterprise_agent_runtime.types import Principal


class AgentRuntime:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = (settings or get_settings()).resolve()
        self.settings.ensure_dirs()
        configure_tracing(
            enabled=self.settings.otel_enabled,
            exporter="none"
            if self.settings.mock_mode and self.settings.otel_exporter == "console"
            else self.settings.otel_exporter,
            endpoint=self.settings.otel_endpoint,
        )
        self.app_db = open_sqlite(self.settings.app_db_path)
        self.redactor = PiiRedactor()
        self.filters = ContentFilter(self.redactor)
        self.audit = AuditLogger(self.app_db, self.redactor)
        self.approvals = ApprovalStore(self.app_db)
        self.prompts = PromptRegistry(self.app_db)
        self._seed_prompts()
        self.budget = TokenBudget(
            self.app_db,
            task_limit=self.settings.task_token_budget,
            tenant_limit=self.settings.tenant_token_budget,
        )
        self.gateway = ModelGateway(self.settings, self.budget)
        self.retriever = HybridRetriever.from_settings(
            self.settings.knowledge_dir,
            dim=self.settings.embedding_dim,
            reranker_name=self.settings.reranker,
        )
        self.systems = EnterpriseSystems()
        self.tools = ToolRegistry(
            build_tool_specs(self.systems, kb_search=self._kb_search),
            audit=self.audit,
            content_filter=self.filters,
        )
        self.checkpoints = CheckpointFactory(self.settings)
        self.graph = build_graph(self, checkpointer=self.checkpoints.get())
        self.metrics = MetricsRegistry()
        self.langfuse = LangfuseHook(
            public_key=self.settings.langfuse_public_key,
            secret_key=self.settings.langfuse_secret_key,
            host=self.settings.langfuse_host,
        )

    def close(self) -> None:
        self.checkpoints.close()
        self.app_db.close()

    def submit_task(
        self,
        goal: str,
        *,
        tenant_id: str | None = None,
        actor_id: str = "operator-1",
        actor_role: str | None = None,
        task_id: str | None = None,
    ) -> dict[str, Any]:
        self.filters.check_input(goal)
        task_id = task_id or str(uuid.uuid4())
        tenant_id = tenant_id or self.settings.default_tenant
        actor_role = actor_role or self.settings.default_role
        config = thread_config(task_id)
        initial: dict[str, Any] = {
            "task_id": task_id,
            "tenant_id": tenant_id,
            "actor_id": actor_id,
            "actor_role": actor_role,
            "goal": goal,
            "status": "planning",
            "plan": [],
            "research_notes": [],
            "retrieved_docs": [],
            "actions": [],
            "pending_action": None,
            "review": {},
            "errors": [],
            "prompt_versions": {},
            "token_usage": {},
            "events": [],
        }
        self.audit.log(
            "task.started",
            tenant_id=tenant_id,
            task_id=task_id,
            actor_id=actor_id,
            payload={"goal": self.redactor.redact(goal).text, "role": actor_role},
        )
        self.metrics.incr("tasks.started")
        result = self.graph.invoke(initial, config)
        return self._view(task_id, result)

    def resume_task(
        self,
        task_id: str,
        decision: dict[str, Any] | bool,
        *,
        actor_id: str = "approver-1",
    ) -> dict[str, Any]:
        config = thread_config(task_id)
        try:
            self.graph.get_state(config)
        except Exception as exc:  # noqa: BLE001
            raise TaskNotFound(task_id) from exc
        result = self.graph.invoke(Command(resume=decision), config)
        self.metrics.incr("tasks.resumed")
        return self._view(task_id, result)

    def retry_task(self, task_id: str) -> dict[str, Any]:
        """Resume after a node failure from the last successful checkpoint."""
        config = thread_config(task_id)
        result = self.graph.invoke(None, config)
        return self._view(task_id, result)

    def approve(
        self,
        task_id: str,
        approval_id: str,
        *,
        approved: bool,
        actor_id: str = "approver-1",
    ) -> dict[str, Any]:
        record = self.approvals.get(approval_id)
        if record["task_id"] != task_id:
            raise TaskNotFound("approval does not belong to task")
        return self.resume_task(
            task_id,
            {"approved": approved, "approval_id": approval_id, "actor_id": actor_id},
            actor_id=actor_id,
        )

    def get_task(self, task_id: str) -> dict[str, Any]:
        config = thread_config(task_id)
        snapshot = self.graph.get_state(config)
        values = getattr(snapshot, "values", None)
        if not values:
            raise TaskNotFound(task_id)
        return self._view(task_id)

    def checkpoints_for(self, task_id: str) -> list[dict[str, Any]]:
        config = thread_config(task_id)
        history = []
        for snap in self.graph.get_state_history(config):
            history.append(
                {
                    "checkpoint_id": (snap.config or {})
                    .get("configurable", {})
                    .get("checkpoint_id"),
                    "created_at": getattr(snap, "created_at", None),
                    "next": list(getattr(snap, "next", ()) or ()),
                    "status": (snap.values or {}).get("status"),
                    "metadata": getattr(snap, "metadata", {}) or {},
                }
            )
        return history

    def _view(self, task_id: str, result: Any = None) -> dict[str, Any]:
        config = thread_config(task_id)
        snapshot = self.graph.get_state(config)
        values = dict(getattr(snapshot, "values", None) or {})
        if not values and isinstance(result, dict):
            values = {k: v for k, v in result.items() if k != "__interrupt__"}
        interrupts = interrupt_payloads(self.graph, config, result)
        pending = values.get("pending_action")
        status = values.get("status") or "pending"
        if interrupts and status not in {"completed", "rejected", "failed"}:
            status = "awaiting_approval"
        return {
            "task_id": task_id,
            "status": status,
            "goal": values.get("goal"),
            "tenant_id": values.get("tenant_id"),
            "actor_role": values.get("actor_role"),
            "plan": values.get("plan") or [],
            "research_notes": values.get("research_notes") or [],
            "retrieved_docs": values.get("retrieved_docs") or [],
            "actions": values.get("actions") or [],
            "pending_action": pending,
            "interrupts": interrupts,
            "review": values.get("review") or {},
            "errors": values.get("errors") or [],
            "prompt_versions": values.get("prompt_versions") or {},
            "token_usage": values.get("token_usage")
            or self.budget.remaining(values.get("tenant_id") or "default", task_id),
            "approvals": self.approvals.pending_for_task(task_id),
            "next": list(getattr(snapshot, "next", ()) or ()),
        }

    def _kb_search(self, query: str, top_k: int = 4) -> list[dict[str, Any]]:
        hits = self.retriever.retrieve(query, mode="hybrid_rerank", rerank_top_k=top_k)
        return [
            {"doc_id": h.doc_id, "title": h.title, "text": h.text, "score": h.score} for h in hits
        ]

    def _seed_prompts(self) -> None:
        model = self.settings.llm_model
        for name, (version, template) in DEFAULT_PROMPTS.items():
            self.prompts.register(name, version, template, model, activate=True)
        self.prompts.register("planner", "v2", PLANNER_V2, model, activate=False)

    def principal(self, actor_id: str, role: str, tenant_id: str) -> Principal:
        return Principal(actor_id=actor_id, role=role, tenant_id=tenant_id)
