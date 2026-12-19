"""Typed failure modes used across orchestration, gateway, MCP, and safety."""


class AgentRuntimeError(Exception):
    """Base error for the enterprise agent runtime."""


class BudgetExceeded(AgentRuntimeError):
    """A task or tenant token budget would be exceeded."""


class RateLimitExceeded(AgentRuntimeError):
    """Tenant or global QPS limit hit."""


class CircuitOpenError(AgentRuntimeError):
    """Primary model circuit is open and no fallback succeeded."""


class RbacDenied(AgentRuntimeError):
    """Principal is not allowed to invoke the requested tool."""


class ApprovalRejected(AgentRuntimeError):
    """Human-in-the-loop rejected a high-risk write."""


class ApprovalPending(AgentRuntimeError):
    """Graph is paused waiting for a human decision."""


class ContentFilterBlocked(AgentRuntimeError):
    """Input or output failed the safety filter."""


class ProviderError(AgentRuntimeError):
    """Upstream LLM provider failed."""


class RetrievalError(AgentRuntimeError):
    """Hybrid retrieval pipeline failed."""


class CheckpointError(AgentRuntimeError):
    """Checkpointer could not persist or restore state."""


class TaskNotFound(AgentRuntimeError):
    """Unknown task / thread id."""


class ConfigurationError(AgentRuntimeError):
    """Invalid runtime configuration."""
