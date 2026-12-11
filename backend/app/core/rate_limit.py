"""Tiny in-memory sliding-window rate limiter (single-process local app)."""

import time
from collections import defaultdict, deque

from fastapi import HTTPException, status

_hits: dict[str, deque[float]] = defaultdict(deque)


def check_rate_limit(key: str, limit: int, window_seconds: float = 60.0,
                     message: str = "Too many AI requests. Please wait a minute and try again.",
                     ) -> None:
    now = time.monotonic()
    q = _hits[key]
    while q and q[0] <= now - window_seconds:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, message)
    q.append(now)


def reset_rate_limits() -> None:
    _hits.clear()
