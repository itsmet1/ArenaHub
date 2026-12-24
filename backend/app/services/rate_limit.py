"""Simple sliding-window limiter for login failures, sign-ups and API writes.

State lives in this process's memory: fine for the single API server ArenaHub runs today. With
several API servers behind a load balancer, move the counters to a shared store such as Redis.
Behind a reverse proxy, make sure the proxy passes the real client address (uvicorn
--proxy-headers / --forwarded-allow-ips), or every request will appear to come from the proxy.
"""
import threading
import time
from collections import deque
from collections.abc import Callable

from fastapi import HTTPException, Request, status


class SlidingWindowLimiter:
    def __init__(self, limit: int, window_seconds: float, clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.window = window_seconds
        self.clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._last_sweep = clock()

    def _prune(self, key: str, now: float) -> deque[float] | None:
        """Drop expired hits for `key`; forget the key entirely once none are left."""
        hits = self._hits.get(key)
        if hits is None:
            return None
        while hits and now - hits[0] >= self.window:
            hits.popleft()
        if not hits:
            del self._hits[key]
            return None
        return hits

    def _sweep(self, now: float) -> None:
        """Once per window, forget every key whose hits have all expired.

        Without this, each distinct key (e.g. every made-up email tried at the login form) would
        stay in memory forever.
        """
        if now - self._last_sweep < self.window:
            return
        self._last_sweep = now
        for key in [k for k, hits in self._hits.items() if not hits or now - hits[-1] >= self.window]:
            del self._hits[key]

    def retry_after(self, key: str) -> int | None:
        """Seconds until `key` may try again, or None if it isn't blocked. Never stores anything."""
        with self._lock:
            now = self.clock()
            hits = self._prune(key, now)
            if hits is None or len(hits) < self.limit:
                return None
            return max(1, int(self.window - (now - hits[0])) + 1)

    def hit(self, key: str) -> None:
        with self._lock:
            now = self.clock()
            self._sweep(now)
            self._hits.setdefault(key, deque()).append(now)

    def tracked_keys(self) -> int:
        """How many keys are held in memory (for tests and diagnostics)."""
        with self._lock:
            return len(self._hits)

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
# Every other write (app/middleware.py): per signed-in user, a bigger budget for live scoring, and
# per client address for visitors. Limits come from settings (write_limit_per_minute etc.).
writes_per_user = SlidingWindowLimiter(limit=120, window_seconds=60)
live_writes_per_user = SlidingWindowLimiter(limit=600, window_seconds=60)
writes_per_guest = SlidingWindowLimiter(limit=30, window_seconds=60)
# Questions to the AI assistant, per signed-in user: each one keeps the model busy for seconds.
ai_questions_per_user = SlidingWindowLimiter(limit=10, window_seconds=60)
ALL_LIMITERS = (
    ai_questions_per_user,
    writes_per_user,
    live_writes_per_user,
    writes_per_guest,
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
