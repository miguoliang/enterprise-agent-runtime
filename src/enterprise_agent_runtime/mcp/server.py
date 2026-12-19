"""stdio MCP server for the sample enterprise tools (ERP / CRM / ticketing).

Run: `python -m enterprise_agent_runtime.mcp.server`
Speaks a JSON-RPC 2.0 subset compatible with MCP `initialize`, `tools/list`, `tools/call`.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from enterprise_agent_runtime.mcp.protocol import (
    initialize_result,
    jsonrpc_error,
    jsonrpc_result,
    tool_call_result,
    tools_list_result,
)
from enterprise_agent_runtime.mcp.registry import ToolRegistry
from enterprise_agent_runtime.mcp.tools import EnterpriseSystems, build_tool_specs
from enterprise_agent_runtime.types import Principal


def build_default_registry() -> ToolRegistry:
    return ToolRegistry(build_tool_specs(EnterpriseSystems()))


def handle_request(registry: ToolRegistry, message: dict[str, Any]) -> dict[str, Any] | None:
    req_id = message.get("id")
    method = message.get("method")
    params = message.get("params") or {}
    if method is None:
        return None  # notification
    if method == "initialize":
        return jsonrpc_result(req_id, initialize_result())
    if method == "notifications/initialized":
        return None
    if method in {"tools/list", "tools/listChanged"}:
        return jsonrpc_result(req_id, tools_list_result(registry.list_tools()))
    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        principal = Principal(
            actor_id=str(params.get("actor_id") or "mcp-client"),
            role=str(params.get("role") or "admin"),
            tenant_id=str(params.get("tenant_id") or "default"),
        )
        try:
            result = registry.invoke(name, arguments, principal, bypass_hitl=True)
        except Exception as exc:  # noqa: BLE001
            return jsonrpc_result(req_id, tool_call_result(str(exc), is_error=True))
        text = json.dumps(
            result.output if result.ok else {"error": result.error}, ensure_ascii=False
        )
        return jsonrpc_result(req_id, tool_call_result(text, is_error=not result.ok))
    return jsonrpc_error(req_id, -32601, f"method not found: {method}")


def serve_stdio() -> None:
    registry = build_default_registry()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            sys.stdout.write(json.dumps(jsonrpc_error(None, -32700, "parse error")) + "\n")
            sys.stdout.flush()
            continue
        response = handle_request(registry, message)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    serve_stdio()
