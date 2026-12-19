"""Structured prompt & operation audit logging (PII-redacted)."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from typing import Any

from enterprise_agent_runtime.safety.pii import PiiRedactor
from enterprise_agent_runtime.types import iso


class AuditLogger:
    def __init__(self, conn: sqlite3.Connection, redactor: PiiRedactor | None = None) -> None:
        self._conn = conn
        self.redactor = redactor or PiiRedactor()
        self._lock = threading.Lock()
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_events (
                    id TEXT PRIMARY KEY,
                    ts TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    task_id TEXT,
                    actor_id TEXT,
                    event_type TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_task ON audit_events(task_id)")
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_audit_tenant ON audit_events(tenant_id, ts)"
            )

    def log(
        self,
        event_type: str,
        *,
        tenant_id: str,
        task_id: str | None = None,
        actor_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> str:
        event_id = str(uuid.uuid4())
        raw = json.dumps(payload or {}, ensure_ascii=False, default=str)
        redacted = self.redactor.redact(raw).text
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO audit_events(id, ts, tenant_id, task_id, actor_id, event_type, payload)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (event_id, iso(), tenant_id, task_id, actor_id, event_type, redacted),
            )
        return event_id

    def query(
        self,
        *,
        tenant_id: str | None = None,
        task_id: str | None = None,
        event_type: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        args: list[Any] = []
        if tenant_id:
            clauses.append("tenant_id = ?")
            args.append(tenant_id)
        if task_id:
            clauses.append("task_id = ?")
            args.append(task_id)
        if event_type:
            clauses.append("event_type = ?")
            args.append(event_type)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._conn.execute(
            f"SELECT id, ts, tenant_id, task_id, actor_id, event_type, payload "
            f"FROM audit_events {where} ORDER BY ts DESC LIMIT ?",
            (*args, limit),
        ).fetchall()
        events = []
        for row in rows:
            try:
                payload = json.loads(row[6])
            except json.JSONDecodeError:
                payload = {"raw": row[6]}
            events.append(
                {
                    "id": row[0],
                    "ts": row[1],
                    "tenant_id": row[2],
                    "task_id": row[3],
                    "actor_id": row[4],
                    "event_type": row[5],
                    "payload": payload,
                }
            )
        return events
