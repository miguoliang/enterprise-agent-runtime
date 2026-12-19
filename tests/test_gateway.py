from __future__ import annotations

import pytest

from enterprise_agent_runtime.exceptions import BudgetExceeded, CircuitOpenError, ProviderError
from enterprise_agent_runtime.gateway.circuit_breaker import CircuitBreaker
from enterprise_agent_runtime.gateway.providers import MockProvider
from enterprise_agent_runtime.runtime import AgentRuntime
from enterprise_agent_runtime.types import Completion


class BoomProvider:
    name = "boom"

    def complete(self, **kwargs) -> Completion:
        raise ProviderError("boom")


def test_token_budget_enforced(runtime: AgentRuntime) -> None:
    runtime.budget.task_limit = 10
    runtime.gateway.budget.task_limit = 10
    with pytest.raises(BudgetExceeded):
        runtime.gateway.complete(
            messages=[{"role": "user", "content": "hello world " * 50}],
            tenant_id="t",
            task_id="budget-1",
            extra={"role": "generic"},
        )


def test_response_cache_hit(runtime: AgentRuntime) -> None:
    msgs = [{"role": "user", "content": "ping cache please"}]
    a = runtime.gateway.complete(
        messages=msgs, tenant_id="t", task_id="c1", extra={"role": "generic"}
    )
    b = runtime.gateway.complete(
        messages=msgs, tenant_id="t", task_id="c1", extra={"role": "generic"}
    )
    assert a.cached is False
    assert b.cached is True
    assert runtime.gateway.cache.hits >= 1


def test_circuit_breaker_fallback(runtime: AgentRuntime) -> None:
    boom = BoomProvider()
    runtime.gateway.providers["mock"] = boom  # type: ignore[assignment]
    runtime.gateway.breaker = CircuitBreaker(failure_threshold=1, reset_seconds=60)
    runtime.settings.llm_fallback_model = "mock/enterprise-small"
    # After first failure, fallback still uses the same provider name derived from model.
    runtime.gateway.providers["mock"] = MockProvider()
    runtime.gateway.providers["primary"] = boom  # type: ignore[assignment]
    runtime.settings.llm_model = "primary/x"
    runtime.settings.llm_fallback_model = "mock/enterprise-small"
    result = runtime.gateway.complete(
        messages=[{"role": "user", "content": "hi"}],
        tenant_id="t",
        task_id="cb-1",
        model="primary/x",
        extra={"role": "generic"},
        use_cache=False,
    )
    assert result.provider == "mock"
    assert runtime.gateway.fallback_calls >= 1


def test_circuit_open_without_fallback(runtime: AgentRuntime) -> None:
    runtime.gateway.providers["mock"] = BoomProvider()  # type: ignore[assignment]
    runtime.gateway.breaker.failure_threshold = 1
    runtime.settings.llm_fallback_model = "mock/enterprise-small"
    with pytest.raises((ProviderError, CircuitOpenError)):
        runtime.gateway.complete(
            messages=[{"role": "user", "content": "x"}],
            tenant_id="t",
            task_id="cb-2",
            model="mock/x",
            extra={"role": "generic"},
            use_cache=False,
        )


def test_prompt_version_rollback(runtime: AgentRuntime) -> None:
    runtime.prompts.register("planner", "v2", "v2 template {goal}", "mock/x", activate=True)
    assert runtime.prompts.get("planner").version == "v2"
    rolled = runtime.prompts.rollback("planner", "v1")
    assert rolled.version == "v1"
    assert runtime.prompts.get("planner").active


def test_rate_limiter(runtime: AgentRuntime) -> None:
    runtime.gateway.limiter.qps = 100
    runtime.gateway.limiter.check("t")
    runtime.gateway.limiter.qps = 0.01
    # Recreate bucket with tiny rate and empty tokens
    from enterprise_agent_runtime.gateway.ratelimit import TokenBucket

    runtime.gateway.limiter._buckets["t"] = TokenBucket(0.0001, burst=0.5)
    from enterprise_agent_runtime.exceptions import RateLimitExceeded

    with pytest.raises(RateLimitExceeded):
        runtime.gateway.limiter.check("t")
