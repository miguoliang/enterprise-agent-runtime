"""SQLite default checkpointer, Postgres adapter, in-memory for tests."""

from __future__ import annotations

import sqlite3
from contextlib import suppress
from typing import Any

from enterprise_agent_runtime.config import Settings
from enterprise_agent_runtime.exceptions import CheckpointError, ConfigurationError


class CheckpointFactory:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._conn: sqlite3.Connection | None = None
        self._saver: Any = None
        self._cm: Any = None

    def get(self) -> Any:
        if self._saver is not None:
            return self._saver
        backend = self.settings.checkpoint_backend
        if backend == "memory":
            self._saver = _memory_saver()
            return self._saver
        if backend == "sqlite":
            self.settings.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(
                str(self.settings.sqlite_path),
                check_same_thread=False,
            )
            from langgraph.checkpoint.sqlite import SqliteSaver

            self._saver = SqliteSaver(self._conn)
            if hasattr(self._saver, "setup"):
                self._saver.setup()
            return self._saver
        if backend == "postgres":
            if not self.settings.postgres_dsn:
                raise ConfigurationError("EAR_POSTGRES_DSN is required for postgres checkpoints")
            try:
                from langgraph.checkpoint.postgres import PostgresSaver
            except ImportError as exc:  # pragma: no cover
                raise CheckpointError(
                    "langgraph-checkpoint-postgres is not installed; pip install .[postgres]"
                ) from exc
            self._cm = PostgresSaver.from_conn_string(self.settings.postgres_dsn)
            self._saver = self._cm.__enter__()
            if hasattr(self._saver, "setup"):
                self._saver.setup()
            return self._saver
        raise ConfigurationError(f"unknown checkpoint backend {backend}")

    def close(self) -> None:
        if self._cm is not None:
            with suppress(Exception):
                self._cm.__exit__(None, None, None)
            self._cm = None
        if self._conn is not None:
            self._conn.close()
            self._conn = None
        self._saver = None


def _memory_saver() -> Any:
    try:
        from langgraph.checkpoint.memory import InMemorySaver

        return InMemorySaver()
    except ImportError:  # pragma: no cover
        from langgraph.checkpoint.memory import MemorySaver

        return MemorySaver()
