"""Request guards that apply to the whole API: security headers, a body-size cap, write limits and
a cap on how many requests run at once.

Written as plain ASGI middleware, so WebSocket connections pass straight through untouched.
"""
import asyncio
import re

import jwt
from fastapi import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .config import get_settings
from .services.rate_limit import live_writes_per_user, writes_per_guest, writes_per_user

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
API_PREFIX = "/api/v1"
# Sign-in, sign-up, refresh and password reset have their own limits (services/rate_limit.py), and
# MediaMTX asks /media/auth about every viewer, so neither counts towards the general write budget.
EXEMPT_PREFIXES = (f"{API_PREFIX}/auth/", f"{API_PREFIX}/media/auth")
# Live scoring: a scorer may log many events a minute during a busy match.
LIVE_PATH = re.compile(rf"^{API_PREFIX}/matches/\d+/(events|clock)(/|$)")
# Swagger UI and ReDoc load scripts and styles, so they can't use the API's no-content policy.
DOCS_PATHS = ("/docs", "/redoc")

API_CSP = "default-src 'none'; frame-ancestors 'none'"
BASE_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
    "permissions-policy": "camera=(), microphone=(), geolocation=()",
    "cross-origin-opener-policy": "same-origin",
}
HSTS = "max-age=31536000; includeSubDomains"


class SecurityHeadersMiddleware:
    """Adds browser-hardening headers to every HTTP response (HSTS only in production)."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path: str = scope["path"]
        extra = dict(BASE_HEADERS)
        if not path.startswith(DOCS_PATHS):
            extra["content-security-policy"] = API_CSP
        if path.startswith(API_PREFIX):
            extra["cache-control"] = "no-store"  # responses carry tokens and private data
        if get_settings().env == "production":
            extra["strict-transport-security"] = HSTS

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {k.decode().lower() for k, _ in headers}
                headers += [(k.encode(), v.encode()) for k, v in extra.items() if k not in present]
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)


def _header(scope: Scope, name: bytes) -> str | None:
    for k, v in scope.get("headers", []):
        if k.lower() == name:
            return v.decode("latin-1")
    return None


def _user_id(scope: Scope) -> int | None:
    """The signed-in user's id from a valid access token, without touching the database."""
    auth = _header(scope, b"authorization")
    if not auth or not auth.lower().startswith("bearer "):
        return None
    s = get_settings()
    try:
        return int(jwt.decode(auth[7:].strip(), s.secret_key, algorithms=[s.algorithm])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        return None


def _too_many(wait: int) -> JSONResponse:
    return JSONResponse(
        {"detail": f"Too many requests. Try again in {wait} second{'s' if wait != 1 else ''}."},
        status_code=429,
        headers={"Retry-After": str(wait)},
    )


class RequestGuardMiddleware:
    """Caps request bodies and counts writes per user (or per client address for visitors)."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        s = get_settings()
        method: str = scope["method"]
        path: str = scope["path"]

        length = _header(scope, b"content-length")
        if length is not None and length.isdigit() and int(length) > s.max_body_bytes:
            await JSONResponse({"detail": "Request body is too large."}, status_code=413)(scope, receive, send)
            return

        if method in WRITE_METHODS and path.startswith(API_PREFIX) and not path.startswith(EXEMPT_PREFIXES):
            user_id = _user_id(scope)
            if user_id is None:
                client = scope.get("client")
                limiter, limit, key = writes_per_guest, s.guest_write_limit_per_minute, (
                    client[0] if client else "unknown")
            elif LIVE_PATH.match(path):
                limiter, limit, key = live_writes_per_user, s.live_write_limit_per_minute, str(user_id)
            else:
                limiter, limit, key = writes_per_user, s.write_limit_per_minute, str(user_id)
            limiter.limit = limit  # settings may differ per deployment (and in tests)
            wait = limiter.retry_after(key)
            if wait is not None:
                await _too_many(wait)(scope, receive, send)
                return
            limiter.hit(key)

        # A body sent without Content-Length (chunked) is counted as it arrives.
        received = 0

        async def capped_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > s.max_body_bytes:
                    raise HTTPException(413, "Request body is too large.")
            return message

        await self.app(scope, capped_receive, send)


class ConcurrencyLimitMiddleware:
    """Lets at most `limit` API requests run at once; the rest wait their turn on the event loop.

    Sync endpoints run on 40 worker threads and each holds a database connection until its
    response is serialized, which needs a worker thread again. Without a cap, a burst (a goal
    pushed to 200 viewers who all re-fetch) fills every thread with new requests waiting for a
    connection while the connections sit in finished requests waiting for a thread: a deadlock.
    With fewer requests in flight than threads and connections, each one always gets both.
    WebSockets are long-lived and not counted.
    """

    def __init__(self, app: ASGIApp, limit: int | None = None):
        self.app = app
        self.limit = limit
        self._sem: asyncio.Semaphore | None = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if self._sem is None:
            self._sem = asyncio.Semaphore(self.limit or get_settings().max_concurrent_requests)
        async with self._sem:
            await self.app(scope, receive, send)
