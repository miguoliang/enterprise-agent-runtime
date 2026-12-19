"""TTL response cache keyed by model + messages + sampling params."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from typing import Any

from enterprise_agent_runtime.types import Completion


def cache_key(
    model: str,
    messages: list[dict[str, Any]],
    temperature: float,
    extra: dict[str, Any] | None = None,
) -> str:
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "extra": extra or {},
    }
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class ResponseCache:
    def __init__(self, ttl_seconds: int = 300, max_entries: int = 1024) -> None:
        self.ttl = ttl_seconds
        self.max_entries = max_entries
        self._data: dict[str, tuple[float, Completion]] = {}
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> Completion | None:
        now = time.monotonic()
        with self._lock:
            item = self._data.get(key)
            if item is None:
                self.misses += 1
                return None
            expires_at, value = item
            if expires_at < now:
                self._data.pop(key, None)
                self.misses += 1
                return None
            self.hits += 1
            cached = Completion(
                text=value.text,
                model=value.model,
                prompt_tokens=value.prompt_tokens,
                completion_tokens=value.completion_tokens,
                cached=True,
                provider=value.provider,
                raw=value.raw,
            )
            return cached

    def put(self, key: str, value: Completion) -> None:
        with self._lock:
            if len(self._data) >= self.max_entries:
                oldest = min(self._data.items(), key=lambda kv: kv[1][0])[0]
                self._data.pop(oldest, None)
            self._data[key] = (time.monotonic() + self.ttl, value)

    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return (self.hits / total) if total else 0.0

    def stats(self) -> dict[str, float | int]:
        return {
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": round(self.hit_rate(), 4),
            "size": len(self._data),
        }
