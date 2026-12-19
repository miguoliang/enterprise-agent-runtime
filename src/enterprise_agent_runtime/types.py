"""Shared dataclasses used at service boundaries."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

RiskLevel = Literal["read", "write", "high_risk_write"]
TaskStatus = Literal[
    "pending",
    "planning",
    "researching",
    "executing",
    "awaiting_approval",
    "reviewing",
    "completed",
    "rejected",
    "failed",
]


def utcnow() -> datetime:
    return datetime.now(UTC)


def iso(ts: datetime | None = None) -> str:
    return (ts or utcnow()).isoformat()


@dataclass
class Principal:
    actor_id: str
    role: str
    tenant_id: str


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any]
    risk: RiskLevel = "read"


@dataclass
class ToolResult:
    name: str
    ok: bool
    output: Any
    error: str | None = None
    risk: RiskLevel = "read"
    redacted: bool = False


@dataclass
class RetrievedChunk:
    doc_id: str
    chunk_id: str
    title: str
    text: str
    score: float
    source: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Completion:
    text: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    cached: bool = False
    provider: str = "mock"
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens
