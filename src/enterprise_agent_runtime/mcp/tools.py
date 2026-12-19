"""In-memory ERP / CRM / ticketing systems exposed as MCP tools."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from enterprise_agent_runtime.types import RiskLevel, iso


@dataclass
class ToolSpec:
    name: str
    description: str
    risk: RiskLevel
    input_schema: dict[str, Any]
    handler: Callable[..., Any]
    annotations: dict[str, Any] = field(default_factory=dict)

    def mcp_descriptor(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
            "annotations": {"risk": self.risk, **self.annotations},
        }


class EnterpriseSystems:
    """Simulated systems of record. Deterministic seed data for demos/tests."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.accounts: dict[str, dict[str, Any]] = {
            "ACME": {
                "account_id": "ACC-2001",
                "name": "ACME",
                "status": "active",
                "credit_tier": "A",
                "owner": "sales-east",
                "billing_email": "ap@acme.example",
            }
        }
        self.pos: dict[str, dict[str, Any]] = {
            "PO-1000": {
                "po_id": "PO-1000",
                "vendor": "Lenovo",
                "item": "ThinkPad T14",
                "qty": 10,
                "unit_price": 8500,
                "status": "received",
            }
        }
        self.tickets: dict[str, dict[str, Any]] = {
            "TCK-1001": {
                "ticket_id": "TCK-1001",
                "title": "VPN concentrator packet loss",
                "priority": "P1",
                "status": "open",
                "assignee": "netops",
            }
        }
        self._po_seq = 2000

    def get_account(self, account_name: str) -> dict[str, Any]:
        key = account_name.strip().upper()
        account = self.accounts.get(key)
        if account is None:
            raise KeyError(f"account {account_name} not found")
        return dict(account)

    def update_account(self, account_name: str, fields: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            account = self.get_account(account_name)
            forbidden = {"account_id", "name"}
            for key, value in fields.items():
                if key not in forbidden:
                    account[key] = value
            account["updated_at"] = iso()
            self.accounts[account["name"].upper()] = account
            return dict(account)

    def get_po(self, po_id: str) -> dict[str, Any]:
        po = self.pos.get(po_id)
        if po is None:
            raise KeyError(f"PO {po_id} not found")
        return dict(po)

    def create_po(
        self,
        vendor: str,
        item: str,
        qty: int,
        unit_price: float,
        currency: str = "CNY",
        requester: str = "system",
    ) -> dict[str, Any]:
        with self._lock:
            self._po_seq += 1
            po_id = f"PO-{self._po_seq}"
            total = float(qty) * float(unit_price)
            record = {
                "po_id": po_id,
                "vendor": vendor,
                "item": item,
                "qty": int(qty),
                "unit_price": float(unit_price),
                "currency": currency,
                "total": total,
                "requester": requester,
                "status": "created",
                "created_at": iso(),
            }
            self.pos[po_id] = record
            return dict(record)

    def get_ticket(self, ticket_id: str) -> dict[str, Any]:
        ticket = self.tickets.get(ticket_id)
        if ticket is None:
            raise KeyError(f"ticket {ticket_id} not found")
        return dict(ticket)

    def close_ticket(self, ticket_id: str, resolution: str) -> dict[str, Any]:
        with self._lock:
            ticket = self.get_ticket(ticket_id)
            ticket["status"] = "closed"
            ticket["resolution"] = resolution
            ticket["closed_at"] = iso()
            self.tickets[ticket_id] = ticket
            return dict(ticket)

    def escalate_ticket(self, ticket_id: str, reason: str) -> dict[str, Any]:
        with self._lock:
            ticket = self.get_ticket(ticket_id)
            ticket["status"] = "escalated"
            ticket["escalation_reason"] = reason
            ticket["escalated_at"] = iso()
            self.tickets[ticket_id] = ticket
            return dict(ticket)


def build_tool_specs(
    systems: EnterpriseSystems, kb_search: Callable[..., Any] | None = None
) -> list[ToolSpec]:
    specs = [
        ToolSpec(
            name="crm.get_account",
            description="Read a CRM account by name.",
            risk="read",
            input_schema={
                "type": "object",
                "properties": {"account_name": {"type": "string"}},
                "required": ["account_name"],
            },
            handler=lambda account_name: systems.get_account(account_name),
        ),
        ToolSpec(
            name="crm.update_account",
            description="Update mutable CRM account fields.",
            risk="write",
            input_schema={
                "type": "object",
                "properties": {
                    "account_name": {"type": "string"},
                    "fields": {"type": "object"},
                },
                "required": ["account_name", "fields"],
            },
            handler=lambda account_name, fields: systems.update_account(account_name, fields),
        ),
        ToolSpec(
            name="erp.get_po",
            description="Read a purchase order by id.",
            risk="read",
            input_schema={
                "type": "object",
                "properties": {"po_id": {"type": "string"}},
                "required": ["po_id"],
            },
            handler=lambda po_id: systems.get_po(po_id),
        ),
        ToolSpec(
            name="erp.create_po",
            description="Create a purchase order. High-risk financial write.",
            risk="high_risk_write",
            input_schema={
                "type": "object",
                "properties": {
                    "vendor": {"type": "string"},
                    "item": {"type": "string"},
                    "qty": {"type": "integer"},
                    "unit_price": {"type": "number"},
                    "currency": {"type": "string"},
                    "requester": {"type": "string"},
                },
                "required": ["vendor", "item", "qty", "unit_price"],
            },
            handler=lambda **kwargs: systems.create_po(**kwargs),
        ),
        ToolSpec(
            name="ticketing.get_ticket",
            description="Read a support ticket.",
            risk="read",
            input_schema={
                "type": "object",
                "properties": {"ticket_id": {"type": "string"}},
                "required": ["ticket_id"],
            },
            handler=lambda ticket_id: systems.get_ticket(ticket_id),
        ),
        ToolSpec(
            name="ticketing.close_ticket",
            description="Close a support ticket with a resolution.",
            risk="write",
            input_schema={
                "type": "object",
                "properties": {
                    "ticket_id": {"type": "string"},
                    "resolution": {"type": "string"},
                },
                "required": ["ticket_id", "resolution"],
            },
            handler=lambda ticket_id, resolution: systems.close_ticket(ticket_id, resolution),
        ),
        ToolSpec(
            name="ticketing.escalate_ticket",
            description="Escalate a ticket (high-risk operational write).",
            risk="high_risk_write",
            input_schema={
                "type": "object",
                "properties": {
                    "ticket_id": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["ticket_id", "reason"],
            },
            handler=lambda ticket_id, reason: systems.escalate_ticket(ticket_id, reason),
        ),
    ]
    if kb_search is not None:
        specs.append(
            ToolSpec(
                name="kb.search",
                description="Search the enterprise knowledge base.",
                risk="read",
                input_schema={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "top_k": {"type": "integer"},
                    },
                    "required": ["query"],
                },
                handler=kb_search,
            )
        )
    return specs
