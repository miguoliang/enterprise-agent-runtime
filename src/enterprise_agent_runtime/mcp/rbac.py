"""Role-based least-privilege access to MCP tools."""

from __future__ import annotations

from enum import StrEnum

from enterprise_agent_runtime.exceptions import RbacDenied
from enterprise_agent_runtime.types import Principal, RiskLevel


class Role(StrEnum):
    VIEWER = "viewer"
    ANALYST = "analyst"
    OPERATOR = "operator"
    APPROVER = "approver"
    ADMIN = "admin"


# Least privilege: who may *request* a tool. High-risk writes still HITL unless approver/admin.
_PERMISSIONS: dict[str, set[str]] = {
    Role.VIEWER.value: {
        "crm.get_account",
        "erp.get_po",
        "ticketing.get_ticket",
        "kb.search",
    },
    Role.ANALYST.value: {
        "crm.get_account",
        "erp.get_po",
        "ticketing.get_ticket",
        "kb.search",
    },
    Role.OPERATOR.value: {
        "crm.get_account",
        "crm.update_account",
        "erp.get_po",
        "erp.create_po",
        "ticketing.get_ticket",
        "ticketing.close_ticket",
        "ticketing.escalate_ticket",
        "kb.search",
    },
    Role.APPROVER.value: {
        "crm.get_account",
        "crm.update_account",
        "erp.get_po",
        "erp.create_po",
        "ticketing.get_ticket",
        "ticketing.close_ticket",
        "ticketing.escalate_ticket",
        "kb.search",
    },
    Role.ADMIN.value: {
        "*",
    },
}

_AUTO_APPROVE_ROLES = {Role.APPROVER.value, Role.ADMIN.value}


class AccessDecision:
    def __init__(self, allowed: bool, require_hitl: bool, reason: str) -> None:
        self.allowed = allowed
        self.require_hitl = require_hitl
        self.reason = reason


class AccessControl:
    def authorize(self, principal: Principal, tool: str, risk: RiskLevel) -> AccessDecision:
        allowed_tools = _PERMISSIONS.get(principal.role)
        if allowed_tools is None:
            raise RbacDenied(f"unknown role {principal.role}")
        if "*" not in allowed_tools and tool not in allowed_tools:
            raise RbacDenied(f"role {principal.role} cannot invoke {tool}")
        if risk == "high_risk_write" and principal.role not in _AUTO_APPROVE_ROLES:
            return AccessDecision(True, True, "high-risk write requires human approval")
        return AccessDecision(True, False, "allowed")
