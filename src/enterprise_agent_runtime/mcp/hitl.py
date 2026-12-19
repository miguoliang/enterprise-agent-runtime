"""Persistent store for human-in-the-loop approvals."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from typing import Any

from enterprise_agent_runtime.exceptions import TaskNotFound
from enterprise_agent_runtime.types import iso


class ApprovalStore:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._lock = threading.Lock()
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS approvals (
                    id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    tool TEXT NOT NULL,
                    arguments TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reason TEXT,
                    created_at TEXT NOT NULL,
                    decided_at TEXT,
                    decided_by TEXT
                )
                """
            )

    def create(
        self,
        *,
        task_id: str,
        tenant_id: str,
        tool: str,
        arguments: dict[str, Any],
        reason: str,
    ) -> dict[str, Any]:
        approval_id = str(uuid.uuid4())
        record = {
            "id": approval_id,
            "task_id": task_id,
            "tenant_id": tenant_id,
            "tool": tool,
            "arguments": arguments,
            "status": "pending",
            "reason": reason,
            "created_at": iso(),
            "decided_at": None,
            "decided_by": None,
        }
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO approvals(
                    id, task_id, tenant_id, tool, arguments, status, reason, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    approval_id,
                    task_id,
                    tenant_id,
                    tool,
                    json.dumps(arguments, ensure_ascii=False),
                    "pending",
                    reason,
                    record["created_at"],
                ),
            )
        return record

    def get(self, approval_id: str) -> dict[str, Any]:
        row = self._conn.execute(
            "SELECT id, task_id, tenant_id, tool, arguments, status, reason, "
            "created_at, decided_at, decided_by FROM approvals WHERE id = ?",
            (approval_id,),
        ).fetchone()
        if row is None:
            raise TaskNotFound(f"approval {approval_id} not found")
        return _row_to_approval(row)

    def pending_for_task(self, task_id: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT id, task_id, tenant_id, tool, arguments, status, reason, "
            "created_at, decided_at, decided_by FROM approvals "
            "WHERE task_id = ? AND status = 'pending'",
            (task_id,),
        ).fetchall()
        return [_row_to_approval(r) for r in rows]

    def decide(self, approval_id: str, *, approved: bool, actor_id: str) -> dict[str, Any]:
        status = "approved" if approved else "rejected"
        with self._lock, self._conn:
            cur = self._conn.execute(
                """
                UPDATE approvals
                SET status = ?, decided_at = ?, decided_by = ?
                WHERE id = ? AND status = 'pending'
                """,
                (status, iso(), actor_id, approval_id),
            )
            if cur.rowcount == 0:
                existing = self._conn.execute(
                    "SELECT status FROM approvals WHERE id = ?", (approval_id,)
                ).fetchone()
                if existing is None:
                    raise TaskNotFound(f"approval {approval_id} not found")
                raise TaskNotFound(f"approval {approval_id} already {existing[0]}")
        return self.get(approval_id)


def _row_to_approval(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "id": row[0],
        "task_id": row[1],
        "tenant_id": row[2],
        "tool": row[3],
        "arguments": json.loads(row[4]),
        "status": row[5],
        "reason": row[6],
        "created_at": row[7],
        "decided_at": row[8],
        "decided_by": row[9],
    }
