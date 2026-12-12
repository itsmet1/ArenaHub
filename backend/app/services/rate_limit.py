"""Simple sliding-window limiter for login failures and sign-ups.

State lives in this process's memory: fine for the single API server ArenaHub runs today. With
several API servers behind a load balancer, move the counters to a shared store such as Redis.
Behind a reverse proxy, make sure the proxy passes the real client address (uvicorn
--proxy-headers / --forwarded-allow-ips), or every request will appear to come from the proxy.
"""
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import HTTPException, Request, status


class SlidingWindowLimiter:
    def __init__(self, limit: int, window_seconds: float, clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.window = window_seconds
        self.clock = clock
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        hits = self._hits[key]
        while hits and now - hits[0] >= self.window:
            hits.popleft()
        return hits

    def retry_after(self, key: str) -> int | None:
        """Seconds until `key` may try again, or None if it isn't blocked."""
        with self._lock:
            now = self.clock()
            hits = self._prune(key, now)
            if len(hits) < self.limit:
                return None
            return max(1, int(self.window - (now - hits[0])) + 1)

    def hit(self, key: str) -> None:
        with self._lock:
            now = self.clock()
            self._prune(key, now).append(now)

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)


# Wrong passwords: per account (stops guessing one password) and per client (stops spraying).
login_failures_per_account = SlidingWindowLimiter(limit=5, window_seconds=15 * 60)
login_failures_per_client = SlidingWindowLimiter(limit=50, window_seconds=15 * 60)
signups_per_client = SlidingWindowLimiter(limit=20, window_seconds=60 * 60)
# Password-reset emails: stop flooding one inbox and hammering from one client.
reset_requests_per_email = SlidingWindowLimiter(limit=3, window_seconds=60 * 60)
reset_requests_per_client = SlidingWindowLimiter(limit=10, window_seconds=15 * 60)
ALL_LIMITERS = (
    login_failures_per_account,
    login_failures_per_client,
    signups_per_client,
    reset_requests_per_email,
    reset_requests_per_client,
)


def client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def raise_if_blocked(limiter: SlidingWindowLimiter, key: str, what: str) -> None:
    wait = limiter.retry_after(key)
    if wait is not None:
        minutes = max(1, round(wait / 60))
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Too many {what}. Try again in about {minutes} minute{'s' if minutes != 1 else ''}.",
            headers={"Retry-After": str(wait)},
        )
