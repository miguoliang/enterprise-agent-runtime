"""MCP tool registry: list, authorize, invoke, and emit audit events."""

from __future__ import annotations

import json
from typing import Any

from enterprise_agent_runtime.exceptions import ConfigurationError, RbacDenied
from enterprise_agent_runtime.mcp.rbac import AccessControl
from enterprise_agent_runtime.mcp.tools import ToolSpec
from enterprise_agent_runtime.observability.tracing import traced
from enterprise_agent_runtime.safety.audit import AuditLogger
from enterprise_agent_runtime.safety.filters import ContentFilter
from enterprise_agent_runtime.types import Principal, ToolResult


class ToolRegistry:
    def __init__(
        self,
        tools: list[ToolSpec],
        *,
        rbac: AccessControl | None = None,
        audit: AuditLogger | None = None,
        content_filter: ContentFilter | None = None,
    ) -> None:
        self._tools = {t.name: t for t in tools}
        self.rbac = rbac or AccessControl()
        self.audit = audit
        self.content_filter = content_filter or ContentFilter()

    def list_tools(self) -> list[dict[str, Any]]:
        return [t.mcp_descriptor() for t in self._tools.values()]

    def get(self, name: str) -> ToolSpec:
        tool = self._tools.get(name)
        if tool is None:
            raise ConfigurationError(f"unknown tool {name}")
        return tool

    def authorize(self, principal: Principal, name: str):
        tool = self.get(name)
        return self.rbac.authorize(principal, tool.name, tool.risk)

    def invoke(
        self,
        name: str,
        arguments: dict[str, Any],
        principal: Principal,
        *,
        task_id: str | None = None,
        bypass_hitl: bool = False,
    ) -> ToolResult:
        tool = self.get(name)
        try:
            decision = self.rbac.authorize(principal, tool.name, tool.risk)
        except RbacDenied as exc:
            if self.audit:
                self.audit.log(
                    "tool.rbac_denied",
                    tenant_id=principal.tenant_id,
                    task_id=task_id,
                    actor_id=principal.actor_id,
                    payload={"tool": name, "error": str(exc)},
                )
            raise
        if decision.require_hitl and not bypass_hitl:
            return ToolResult(
                name=name,
                ok=False,
                output={"pending": True, "reason": decision.reason, "arguments": arguments},
                error="hitl_required",
                risk=tool.risk,
            )
        payload = json.dumps(arguments, ensure_ascii=False)
        self.content_filter.check_input(payload)
        with traced(
            "tool.call",
            {
                "tool.name": name,
                "tool.risk": tool.risk,
                "ear.tenant_id": principal.tenant_id,
                "ear.task_id": task_id or "",
            },
        ):
            try:
                output = tool.handler(**arguments)
                ok = True
                error = None
            except Exception as exc:  # noqa: BLE001
                output = None
                ok = False
                error = str(exc)
        redacted_out = self.content_filter.redactor.redact(
            json.dumps(output, ensure_ascii=False, default=str) if output is not None else ""
        )
        result = ToolResult(
            name=name,
            ok=ok,
            output=output,
            error=error,
            risk=tool.risk,
            redacted=redacted_out.redacted,
        )
        if self.audit:
            self.audit.log(
                "tool.invoke",
                tenant_id=principal.tenant_id,
                task_id=task_id,
                actor_id=principal.actor_id,
                payload={
                    "tool": name,
                    "risk": tool.risk,
                    "ok": ok,
                    "arguments": arguments,
                    "output": json.loads(redacted_out.text) if redacted_out.text else None,
                    "error": error,
                },
            )
        return result
