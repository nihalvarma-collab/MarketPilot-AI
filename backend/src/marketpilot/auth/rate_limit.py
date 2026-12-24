"""Bounded in-memory sliding-window rate limiter for auth endpoints (MVP)."""

import time
from collections import OrderedDict, deque

from marketpilot.core.errors import RateLimitError


class SlidingWindowRateLimiter:
    """Thread-safe/single-loop bounded sliding-window rate limiter.

    Suitable for single-worker Phase 7 MVP. Production multi-worker deployments
    should back this interface with Redis or an edge gateway limiter.
    """

    def __init__(
        self,
        *,
        max_attempts: int = 10,
        window_seconds: float = 60.0,
        max_keys: int = 4096,
    ) -> None:
        self._max_attempts = max_attempts
        self._window_seconds = window_seconds
        self._max_keys = max_keys
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()

    def check_and_record(self, key: str, *, now: float | None = None) -> None:
        """Raise RateLimitError if ``key`` exceeds the configured window limit."""
        current = now if now is not None else time.monotonic()
        cutoff = current - self._window_seconds

        bucket = self._buckets.get(key)
        if bucket is None:
            if len(self._buckets) >= self._max_keys:
                self._buckets.popitem(last=False)
            bucket = deque()
            self._buckets[key] = bucket
        else:
            self._buckets.move_to_end(key)

        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= self._max_attempts:
            raise RateLimitError(
                "Too many authentication attempts. Please try again shortly.",
                details={"retry_after_seconds": int(self._window_seconds)},
            )
        bucket.append(current)

    def reset(self, key: str | None = None) -> None:
        if key is None:
            self._buckets.clear()
        else:
            self._buckets.pop(key, None)
