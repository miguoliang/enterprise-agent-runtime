"""Per-task and per-tenant token budget enforcement."""

from __future__ import annotations

import sqlite3
import threading

from enterprise_agent_runtime.exceptions import BudgetExceeded


class TokenBudget:
    def __init__(
        self,
        conn: sqlite3.Connection,
        *,
        task_limit: int,
        tenant_limit: int,
    ) -> None:
        self._conn = conn
        self._lock = threading.Lock()
        self.task_limit = task_limit
        self.tenant_limit = tenant_limit
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS token_usage (
                    tenant_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    tokens INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (tenant_id, task_id)
                )
                """
            )

    def remaining(self, tenant_id: str, task_id: str) -> dict[str, int]:
        task_used = self._sum("task_id = ?", (task_id,))
        tenant_used = self._sum("tenant_id = ?", (tenant_id,))
        return {
            "task_used": task_used,
            "task_limit": self.task_limit,
            "task_remaining": max(0, self.task_limit - task_used),
            "tenant_used": tenant_used,
            "tenant_limit": self.tenant_limit,
            "tenant_remaining": max(0, self.tenant_limit - tenant_used),
        }

    def consume(self, tenant_id: str, task_id: str, tokens: int) -> dict[str, int]:
        if tokens < 0:
            raise ValueError("tokens must be >= 0")
        with self._lock:
            snapshot = self.remaining(tenant_id, task_id)
            if snapshot["task_used"] + tokens > self.task_limit:
                raise BudgetExceeded(
                    f"task {task_id} budget exceeded: "
                    f"{snapshot['task_used'] + tokens} > {self.task_limit}"
                )
            if snapshot["tenant_used"] + tokens > self.tenant_limit:
                raise BudgetExceeded(
                    f"tenant {tenant_id} budget exceeded: "
                    f"{snapshot['tenant_used'] + tokens} > {self.tenant_limit}"
                )
            with self._conn:
                self._conn.execute(
                    """
                    INSERT INTO token_usage(tenant_id, task_id, tokens)
                    VALUES (?, ?, ?)
                    ON CONFLICT(tenant_id, task_id)
                    DO UPDATE SET tokens = tokens + excluded.tokens
                    """,
                    (tenant_id, task_id, tokens),
                )
        return self.remaining(tenant_id, task_id)

    def totals(self) -> dict[str, int]:
        row = self._conn.execute("SELECT COALESCE(SUM(tokens), 0) FROM token_usage").fetchone()
        return {"tokens": int(row[0]) if row else 0}

    def by_tenant(self) -> dict[str, int]:
        rows = self._conn.execute(
            "SELECT tenant_id, SUM(tokens) FROM token_usage GROUP BY tenant_id"
        ).fetchall()
        return {str(r[0]): int(r[1]) for r in rows}

    def _sum(self, where: str, args: tuple[str, ...]) -> int:
        row = self._conn.execute(
            f"SELECT COALESCE(SUM(tokens), 0) FROM token_usage WHERE {where}",
            args,
        ).fetchone()
        return int(row[0]) if row else 0
