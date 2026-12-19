"""Token-bucket rate limiter (per tenant)."""

from __future__ import annotations

import threading
import time

from enterprise_agent_runtime.exceptions import RateLimitExceeded


class TokenBucket:
    def __init__(self, rate_per_sec: float, burst: float | None = None) -> None:
        self.rate = max(rate_per_sec, 0.01)
        self.burst = burst if burst is not None else max(1.0, rate_per_sec)
        self.tokens = self.burst
        self.updated = time.monotonic()
        self._lock = threading.Lock()

    def allow(self, cost: float = 1.0) -> bool:
        with self._lock:
            now = time.monotonic()
            elapsed = now - self.updated
            self.tokens = min(self.burst, self.tokens + elapsed * self.rate)
            self.updated = now
            if self.tokens >= cost:
                self.tokens -= cost
                return True
            return False


class RateLimiter:
    def __init__(self, qps: float) -> None:
        self.qps = qps
        self._buckets: dict[str, TokenBucket] = {}
        self._lock = threading.Lock()

    def check(self, tenant_id: str, cost: float = 1.0) -> None:
        bucket = self._bucket(tenant_id)
        if not bucket.allow(cost):
            raise RateLimitExceeded(f"rate limit exceeded for tenant {tenant_id} ({self.qps} qps)")

    def _bucket(self, tenant_id: str) -> TokenBucket:
        with self._lock:
            bucket = self._buckets.get(tenant_id)
            if bucket is None:
                bucket = TokenBucket(self.qps)
                self._buckets[tenant_id] = bucket
            return bucket
