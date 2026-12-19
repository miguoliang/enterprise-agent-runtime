"""Circuit breaker with closed / open / half-open states and fallback routing."""

from __future__ import annotations

import threading
import time
from enum import StrEnum


class CircuitState(StrEnum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    def __init__(self, failure_threshold: int = 3, reset_seconds: float = 30.0) -> None:
        self.failure_threshold = failure_threshold
        self.reset_seconds = reset_seconds
        self.failures = 0
        self.successes = 0
        self.state = CircuitState.CLOSED
        self.opened_at: float | None = None
        self._lock = threading.Lock()

    def allow(self) -> bool:
        with self._lock:
            if self.state is CircuitState.CLOSED:
                return True
            if self.state is CircuitState.OPEN:
                if self.opened_at is None:
                    return False
                if time.monotonic() - self.opened_at >= self.reset_seconds:
                    self.state = CircuitState.HALF_OPEN
                    return True
                return False
            return True  # half-open: permit a probe

    def record_success(self) -> None:
        with self._lock:
            self.successes += 1
            self.failures = 0
            self.state = CircuitState.CLOSED
            self.opened_at = None

    def record_failure(self) -> None:
        with self._lock:
            self.failures += 1
            if self.state is CircuitState.HALF_OPEN or self.failures >= self.failure_threshold:
                self.state = CircuitState.OPEN
                self.opened_at = time.monotonic()

    def snapshot(self) -> dict[str, str | int | float | None]:
        return {
            "state": self.state.value,
            "failures": self.failures,
            "successes": self.successes,
            "opened_at": self.opened_at,
        }

    def force_open(self) -> None:
        with self._lock:
            self.state = CircuitState.OPEN
            self.opened_at = time.monotonic()
            self.failures = self.failure_threshold
