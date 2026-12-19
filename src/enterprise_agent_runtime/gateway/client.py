"""Unified model gateway: cache, budget, rate limit, circuit breaker, fallback."""

from __future__ import annotations

from typing import Any

from enterprise_agent_runtime.config import Settings
from enterprise_agent_runtime.exceptions import CircuitOpenError, ProviderError
from enterprise_agent_runtime.gateway.budget import TokenBudget
from enterprise_agent_runtime.gateway.cache import ResponseCache, cache_key
from enterprise_agent_runtime.gateway.circuit_breaker import CircuitBreaker
from enterprise_agent_runtime.gateway.providers import (
    AnthropicProvider,
    LiteLLMProvider,
    LLMProvider,
    MockProvider,
    OpenAICompatibleProvider,
)
from enterprise_agent_runtime.gateway.ratelimit import RateLimiter
from enterprise_agent_runtime.observability.tracing import traced
from enterprise_agent_runtime.types import Completion


def build_providers(settings: Settings) -> dict[str, LLMProvider]:
    providers: dict[str, LLMProvider] = {
        "mock": MockProvider(),
        "openai": OpenAICompatibleProvider(
            "openai",
            settings.openai_base_url,
            settings.openai_api_key,
        ),
        "vllm": OpenAICompatibleProvider(
            "vllm",
            settings.vllm_base_url,
            api_key="not-needed",
        ),
        "anthropic": AnthropicProvider(settings.anthropic_api_key),
        "litellm": LiteLLMProvider(),
    }
    return providers


class ModelGateway:
    def __init__(
        self,
        settings: Settings,
        budget: TokenBudget,
        *,
        providers: dict[str, LLMProvider] | None = None,
        cache: ResponseCache | None = None,
        limiter: RateLimiter | None = None,
        breaker: CircuitBreaker | None = None,
    ) -> None:
        self.settings = settings
        self.budget = budget
        self.providers = providers or build_providers(settings)
        self.cache = cache or ResponseCache(ttl_seconds=settings.cache_ttl_seconds)
        self.limiter = limiter or RateLimiter(settings.rate_limit_qps)
        self.breaker = breaker or CircuitBreaker(
            failure_threshold=settings.circuit_failure_threshold,
            reset_seconds=settings.circuit_reset_seconds,
        )
        self.calls = 0
        self.fallback_calls = 0

    def complete(
        self,
        *,
        messages: list[dict[str, str]],
        tenant_id: str,
        task_id: str,
        model: str | None = None,
        temperature: float = 0.0,
        extra: dict[str, Any] | None = None,
        use_cache: bool = True,
    ) -> Completion:
        model = model or self.settings.llm_model
        extra = extra or {}
        self.limiter.check(tenant_id)
        key = cache_key(model, messages, temperature, extra)
        if use_cache:
            hit = self.cache.get(key)
            if hit is not None:
                self.budget.consume(tenant_id, task_id, hit.total_tokens)
                return hit

        with traced(
            "llm.complete",
            {
                "llm.model": model,
                "llm.provider": _provider_name(model, self.settings),
                "ear.tenant_id": tenant_id,
                "ear.task_id": task_id,
            },
        ):
            completion = self._call_with_fallback(model, messages, temperature, extra)

        if use_cache:
            self.cache.put(key, completion)
        self.budget.consume(tenant_id, task_id, completion.total_tokens)
        self.calls += 1
        return completion

    def _call_with_fallback(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float,
        extra: dict[str, Any],
    ) -> Completion:
        primary_ok = self.breaker.allow()
        if primary_ok:
            try:
                result = self._dispatch(model, messages, temperature, extra)
                self.breaker.record_success()
                return result
            except ProviderError:
                self.breaker.record_failure()
        fallback = self.settings.llm_fallback_model
        if fallback and fallback != model:
            self.fallback_calls += 1
            return self._dispatch(fallback, messages, temperature, extra)
        if not primary_ok:
            raise CircuitOpenError(f"circuit open for model {model} and no fallback available")
        raise CircuitOpenError(f"primary model {model} failed and fallback is not configured")

    def _dispatch(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float,
        extra: dict[str, Any],
    ) -> Completion:
        provider_name = _provider_name(model, self.settings)
        provider = self.providers.get(provider_name)
        if provider is None:
            raise ProviderError(f"unknown provider {provider_name}")
        return provider.complete(
            model=model, messages=messages, temperature=temperature, extra=extra
        )

    def metrics(self) -> dict[str, Any]:
        return {
            "calls": self.calls,
            "fallback_calls": self.fallback_calls,
            "cache": self.cache.stats(),
            "circuit_breaker": self.breaker.snapshot(),
            "tokens": self.budget.totals(),
            "tokens_by_tenant": self.budget.by_tenant(),
        }


def _provider_name(model: str, settings: Settings) -> str:
    if "/" in model:
        return model.split("/", 1)[0]
    return settings.llm_provider
