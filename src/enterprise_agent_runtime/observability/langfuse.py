"""Optional Langfuse exporter hook (no-op unless keys are configured)."""

from __future__ import annotations

from typing import Any


class LangfuseHook:
    def __init__(
        self,
        public_key: str | None = None,
        secret_key: str | None = None,
        host: str = "http://localhost:3000",
    ) -> None:
        self.enabled = bool(public_key and secret_key)
        self.public_key = public_key
        self.secret_key = secret_key
        self.host = host
        self._client: Any = None
        if self.enabled:
            try:  # pragma: no cover - optional dependency
                from langfuse import Langfuse

                self._client = Langfuse(
                    public_key=public_key,
                    secret_key=secret_key,
                    host=host,
                )
            except Exception:  # noqa: BLE001
                self.enabled = False
                self._client = None

    def trace_generation(
        self,
        *,
        name: str,
        model: str,
        input_text: str,
        output_text: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        if not self.enabled or self._client is None:
            return
        try:  # pragma: no cover
            trace = self._client.trace(name=name, metadata=metadata or {})
            trace.generation(name=name, model=model, input=input_text, output=output_text)
        except Exception:  # noqa: BLE001
            return

    def flush(self) -> None:
        if self._client is not None:
            try:  # pragma: no cover
                self._client.flush()
            except Exception:  # noqa: BLE001
                return
