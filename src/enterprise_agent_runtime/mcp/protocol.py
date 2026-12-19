"""Subset of the Model Context Protocol (JSON-RPC 2.0) used by the sample server."""

from __future__ import annotations

from typing import Any

PROTOCOL_VERSION = "2024-11-05"


def jsonrpc_result(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def jsonrpc_error(req_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def initialize_result() -> dict[str, Any]:
    return {
        "protocolVersion": PROTOCOL_VERSION,
        "capabilities": {"tools": {"listChanged": False}},
        "serverInfo": {"name": "enterprise-mcp", "version": "0.1.0"},
    }


def tools_list_result(tools: list[dict[str, Any]]) -> dict[str, Any]:
    return {"tools": tools}


def tool_call_result(text: str, is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": text}],
        "isError": is_error,
    }
