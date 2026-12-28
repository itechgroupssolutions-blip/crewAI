"""In-memory sliding-window rate limiter.

Per-process, per-key. On a single-instance deployment this is a real control.
On a serverless / horizontally scaled deployment it is best-effort only —
each instance keeps its own buckets — so distributed limiting (Redis/Upstash)
is a documented follow-up, not a hidden assumption.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, deque] = defaultdict(deque)
        self._hits_eviction_time: dict[str, float] = {}

    def reset_for_tests(self) -> None:
        with self._lock:
            self._hits.clear()
            self._hits_eviction_time.clear()

    def allow(self, scope: str, key: str, limit: int, window_seconds: float) -> bool:
        now = time.time()
        ident = f"{scope}:{key}"
        with self._lock:
            bucket = self._hits[ident]
            cutoff = now - window_seconds
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                return False
            bucket.append(now)
            # Periodic whole-bucket eviction (prevents unbounded growth from keys we
            # never use again). Done inline with a low-frequency date check.
            last = self._hits_eviction_time.get("_global", 0.0)
            if now - last > 300:
                self._hits_eviction_time["_global"] = now
                for old in [k for k, v in self._hits.items() if not v or v[-1] < cutoff]:
                    del self._hits[old]
            return True


_limiter = RateLimiter()


def reset_rate_limiter_for_tests() -> None:
    _limiter.reset_for_tests()


def check_limit(scope: str, key: str, limit: int, window_seconds: float) -> None:
    """Raise HTTP 429 if the caller is over the limit. Raises FastAPI HTTPException."""
    if not _limiter.allow(scope, key, limit, window_seconds):
        from fastapi import HTTPException, status

        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests — slow down and try again later",
        )
