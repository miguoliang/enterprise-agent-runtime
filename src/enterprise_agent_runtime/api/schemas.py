from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class TaskCreate(BaseModel):
    goal: str
    tenant_id: str | None = None
    actor_id: str = "operator-1"
    actor_role: str | None = None


class ApprovalDecision(BaseModel):
    approved: bool
    actor_id: str = "approver-1"


class TaskOut(BaseModel):
    task_id: str
    status: str
    goal: str | None = None
    tenant_id: str | None = None
    actor_role: str | None = None
    plan: list[str] = Field(default_factory=list)
    research_notes: list[str] = Field(default_factory=list)
    retrieved_docs: list[dict[str, Any]] = Field(default_factory=list)
    actions: list[dict[str, Any]] = Field(default_factory=list)
    pending_action: dict[str, Any] | None = None
    interrupts: list[Any] = Field(default_factory=list)
    review: dict[str, Any] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)
    prompt_versions: dict[str, str] = Field(default_factory=dict)
    token_usage: dict[str, Any] = Field(default_factory=dict)
    approvals: list[dict[str, Any]] = Field(default_factory=list)
    next: list[str] = Field(default_factory=list)


class HealthOut(BaseModel):
    status: str
    mock_mode: bool
    checkpoint_backend: str
    llm_provider: str
