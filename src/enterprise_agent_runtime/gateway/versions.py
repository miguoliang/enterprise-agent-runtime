"""Prompt and model version registry with rollback."""

from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass

from enterprise_agent_runtime.exceptions import ConfigurationError
from enterprise_agent_runtime.types import iso


@dataclass
class PromptVersion:
    name: str
    version: str
    template: str
    model: str
    created_at: str
    active: bool


class PromptRegistry:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._lock = threading.Lock()
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS prompt_versions (
                    name TEXT NOT NULL,
                    version TEXT NOT NULL,
                    template TEXT NOT NULL,
                    model TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (name, version)
                )
                """
            )

    def register(
        self, name: str, version: str, template: str, model: str, activate: bool = True
    ) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO prompt_versions(name, version, template, model, created_at, active)
                VALUES (?, ?, ?, ?, ?, 0)
                ON CONFLICT(name, version) DO UPDATE SET
                    template = excluded.template,
                    model = excluded.model
                """,
                (name, version, template, model, iso()),
            )
            if activate:
                self._activate(name, version)

    def get(self, name: str, version: str | None = None) -> PromptVersion:
        if version:
            row = self._conn.execute(
                "SELECT name, version, template, model, created_at, active "
                "FROM prompt_versions WHERE name = ? AND version = ?",
                (name, version),
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT name, version, template, model, created_at, active "
                "FROM prompt_versions WHERE name = ? AND active = 1",
                (name,),
            ).fetchone()
        if row is None:
            raise ConfigurationError(f"prompt {name!r} version {version!r} not found")
        return PromptVersion(
            name=row[0],
            version=row[1],
            template=row[2],
            model=row[3],
            created_at=row[4],
            active=bool(row[5]),
        )

    def rollback(self, name: str, to_version: str) -> PromptVersion:
        with self._lock, self._conn:
            exists = self._conn.execute(
                "SELECT 1 FROM prompt_versions WHERE name = ? AND version = ?",
                (name, to_version),
            ).fetchone()
            if exists is None:
                raise ConfigurationError(f"cannot rollback {name} to unknown version {to_version}")
            self._activate(name, to_version)
        return self.get(name, to_version)

    def history(self, name: str) -> list[PromptVersion]:
        rows = self._conn.execute(
            "SELECT name, version, template, model, created_at, active "
            "FROM prompt_versions WHERE name = ? ORDER BY created_at",
            (name,),
        ).fetchall()
        return [
            PromptVersion(
                name=r[0],
                version=r[1],
                template=r[2],
                model=r[3],
                created_at=r[4],
                active=bool(r[5]),
            )
            for r in rows
        ]

    def _activate(self, name: str, version: str) -> None:
        self._conn.execute("UPDATE prompt_versions SET active = 0 WHERE name = ?", (name,))
        self._conn.execute(
            "UPDATE prompt_versions SET active = 1 WHERE name = ? AND version = ?",
            (name, version),
        )
