"""Explicit multi-agent state schema with reducer annotations."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


def _merge_dicts(left: dict[str, Any] | None, right: dict[str, Any] | None) -> dict[str, Any]:
    merged = dict(left or {})
    merged.update(right or {})
    return merged


class AgentState(TypedDict, total=False):
    task_id: str
    tenant_id: str
    actor_id: str
    actor_role: str
    goal: str
    status: str
    plan: list[str]
    research_notes: Annotated[list[str], operator.add]
    retrieved_docs: list[dict[str, Any]]
    actions: Annotated[list[dict[str, Any]], operator.add]
    pending_action: dict[str, Any] | None
    review: dict[str, Any]
    errors: Annotated[list[str], operator.add]
    prompt_versions: Annotated[dict[str, str], _merge_dicts]
    token_usage: dict[str, int]
    events: Annotated[list[str], operator.add]
