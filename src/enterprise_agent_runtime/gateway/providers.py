"""LiteLLM-compatible provider abstractions plus a deterministic mock."""

from __future__ import annotations

import json
import re
from typing import Any, Protocol

import httpx

from enterprise_agent_runtime.exceptions import ProviderError
from enterprise_agent_runtime.types import Completion


def _estimate_tokens(text: str) -> int:
    if not text:
        return 0
    # Cheap, stable estimator: ~4 chars / token for latin, 1.5 for CJK-heavy.
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    other = max(len(text) - cjk, 0)
    return max(1, int(cjk / 1.5 + other / 4))


class LLMProvider(Protocol):
    name: str

    def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.0,
        extra: dict[str, Any] | None = None,
    ) -> Completion: ...


class MockProvider:
    """Offline, deterministic provider used by tests and `scripts/run_demo.py`."""

    name = "mock"

    def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.0,
        extra: dict[str, Any] | None = None,
    ) -> Completion:
        extra = extra or {}
        role = str(extra.get("role") or _infer_role(messages))
        user = str(extra.get("goal") or _last_user(messages))
        text = _mock_content(role, user, extra)
        prompt_tokens = sum(_estimate_tokens(m.get("content", "")) for m in messages)
        completion_tokens = _estimate_tokens(text)
        return Completion(
            text=text,
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cached=False,
            provider=self.name,
            raw={"role": role, "temperature": temperature},
        )


def _infer_role(messages: list[dict[str, str]]) -> str:
    blob = " ".join(m.get("content", "") for m in messages[:2]).lower()
    for role in ("planner", "researcher", "executor", "reviewer"):
        if role in blob:
            return role
    return "generic"


def _last_user(messages: list[dict[str, str]]) -> str:
    for message in reversed(messages):
        if message.get("role") == "user":
            return message.get("content") or ""
    return messages[-1].get("content", "") if messages else ""


def _mock_content(role: str, user: str, extra: dict[str, Any]) -> str:
    lowered = user.lower()
    if role == "planner":
        steps = [
            "查询 CRM 中目标账户的状态、信用与开票信息",
            "使用混合检索查阅采购政策、资产标准与审批阈值",
        ]
        if any(k in lowered for k in ("po", "采购", "purchase", "thinkpad", "订单")):
            steps.append("在 ERP 中创建采购订单（高风险写操作，需人工审批）")
        else:
            steps.append("如需变更，准备工单或账户更新并交由执行器处理")
        return json.dumps(
            {"steps": steps, "rationale": "先读后写，政策校验先于落库"}, ensure_ascii=False
        )

    if role == "researcher":
        context = extra.get("context") or ""
        summary = (
            "根据检索结果：笔记本电脑采购需符合 POL-PROC-004，"
            "单笔超过 ¥100,000 必须经财务审批；ThinkPad T14 在 IT-ASSET-STD-02 白名单中。"
            "ACME 为合格供应商客户，信用等级 A。"
        )
        if "sla" in lowered or "工单" in user:
            summary = "P1 工单 SLA 为 15 分钟响应 / 4 小时解决（TICKET-SLA-01）。"
        return json.dumps(
            {
                "notes": summary,
                "citations": extra.get("doc_ids") or [],
                "context_preview": str(context)[:400],
            },
            ensure_ascii=False,
        )

    if role == "executor":
        calls: list[dict[str, Any]] = []
        if any(k in lowered for k in ("acme", "账户", "account", "crm")):
            calls.append({"name": "crm.get_account", "arguments": {"account_name": "ACME"}})
        if any(k in lowered for k in ("po", "采购", "purchase", "thinkpad", "订单")):
            calls.append(
                {
                    "name": "erp.create_po",
                    "arguments": {
                        "vendor": "Lenovo",
                        "item": "ThinkPad T14",
                        "qty": 50,
                        "unit_price": 8500,
                        "currency": "CNY",
                        "requester": "it-ops",
                    },
                }
            )
        if any(k in lowered for k in ("ticket", "工单", "escalate")) and not any(
            k in lowered for k in ("po", "采购", "purchase", "thinkpad", "订单")
        ):
            calls.append(
                {
                    "name": "ticketing.escalate_ticket",
                    "arguments": {"ticket_id": "TCK-1001", "reason": "SLA risk"},
                }
            )
        if not calls:
            calls.append({"name": "crm.get_account", "arguments": {"account_name": "ACME"}})
        return json.dumps({"tool_calls": calls}, ensure_ascii=False)

    if role == "reviewer":
        rejected = bool(extra.get("rejected"))
        verdict = "reject" if rejected else "pass"
        summary = (
            "人工拒绝了高风险写操作，任务以只读调研结束。"
            if rejected
            else "计划、检索与工具调用一致；高风险写入已通过人工审批并落库。"
        )
        return json.dumps(
            {
                "verdict": verdict,
                "summary": summary,
                "risks": [] if not rejected else ["write_rejected"],
            },
            ensure_ascii=False,
        )

    return json.dumps({"text": f"acknowledged: {user[:200]}"}, ensure_ascii=False)


class OpenAICompatibleProvider:
    """OpenAI / vLLM / any /v1/chat/completions endpoint."""

    def __init__(
        self, name: str, base_url: str, api_key: str | None = None, timeout: float = 60.0
    ) -> None:
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.0,
        extra: dict[str, Any] | None = None,
    ) -> Completion:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        body: dict[str, Any] = {
            "model": model.split("/", 1)[-1] if "/" in model else model,
            "messages": messages,
            "temperature": temperature,
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(
                    f"{self.base_url}/chat/completions", headers=headers, json=body
                )
                response.raise_for_status()
                data = response.json()
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"{self.name} completion failed: {exc}") from exc
        choice = (data.get("choices") or [{}])[0]
        text = ((choice.get("message") or {}).get("content")) or ""
        usage = data.get("usage") or {}
        return Completion(
            text=text,
            model=data.get("model") or model,
            prompt_tokens=int(usage.get("prompt_tokens") or _estimate_tokens(json.dumps(messages))),
            completion_tokens=int(usage.get("completion_tokens") or _estimate_tokens(text)),
            provider=self.name,
            raw=data,
        )


class AnthropicProvider:
    def __init__(self, api_key: str | None, timeout: float = 60.0) -> None:
        self.name = "anthropic"
        self.api_key = api_key
        self.timeout = timeout

    def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.0,
        extra: dict[str, Any] | None = None,
    ) -> Completion:
        if not self.api_key:
            raise ProviderError("ANTHROPIC API key missing")
        system = "\n".join(m["content"] for m in messages if m.get("role") == "system")
        converted = [
            {"role": m["role"], "content": m["content"]}
            for m in messages
            if m.get("role") in {"user", "assistant"}
        ]
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        model_id = model.split("/", 1)[-1]
        body = {
            "model": model_id,
            "max_tokens": 1024,
            "temperature": temperature,
            "messages": converted or [{"role": "user", "content": "hello"}],
        }
        if system:
            body["system"] = system
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers=headers,
                    json=body,
                )
                response.raise_for_status()
                data = response.json()
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"anthropic completion failed: {exc}") from exc
        blocks = data.get("content") or []
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        usage = data.get("usage") or {}
        return Completion(
            text=text,
            model=data.get("model") or model,
            prompt_tokens=int(usage.get("input_tokens") or 0),
            completion_tokens=int(usage.get("output_tokens") or 0),
            provider=self.name,
            raw=data,
        )


class LiteLLMProvider:
    """Optional adapter; imported lazily so the core stays offline-friendly."""

    name = "litellm"

    def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.0,
        extra: dict[str, Any] | None = None,
    ) -> Completion:
        try:
            import litellm  # type: ignore
        except ImportError as exc:  # pragma: no cover
            raise ProviderError("litellm is not installed; `pip install .[llm]`") from exc
        try:
            response = litellm.completion(
                model=model,
                messages=messages,
                temperature=temperature,
            )
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"litellm completion failed: {exc}") from exc
        choice = response.choices[0]
        text = choice.message.content or ""
        usage = getattr(response, "usage", None)
        prompt_tokens = int(
            getattr(usage, "prompt_tokens", 0) or _estimate_tokens(json.dumps(messages))
        )
        completion_tokens = int(getattr(usage, "completion_tokens", 0) or _estimate_tokens(text))
        return Completion(
            text=text,
            model=getattr(response, "model", model) or model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            provider=self.name,
            raw=response.model_dump() if hasattr(response, "model_dump") else {},
        )
