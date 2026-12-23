"""Sprint 6 step 3: the two deadlocks the load test (loadtest/live_match.py) found under 200 viewers.

Both came from the same shape: sync endpoints run on 40 worker threads and hold a database
connection until their clean-up and response serialization, which need a worker thread too.
"""
import asyncio
import inspect

import anyio
import anyio.to_thread

from app.config import get_settings
from app.database import POOL, get_db
from app.middleware import ConcurrencyLimitMiddleware


def test_the_session_is_closed_on_the_event_loop_not_on_a_worker_thread():
    # A sync generator's clean-up would wait for a free worker thread to give its connection back.
    assert inspect.isasyncgenfunction(get_db)


def test_requests_in_flight_stay_below_threads_and_connections():
    async def thread_tokens() -> int:
        return int(anyio.to_thread.current_default_thread_limiter().total_tokens)

    cap = get_settings().max_concurrent_requests
    assert cap < anyio.run(thread_tokens)
    assert cap < POOL["pool_size"] + POOL["max_overflow"]


def test_the_cap_queues_requests_and_lets_websockets_through():
    in_flight = peak = 0

    async def slow_app(scope, receive, send):
        nonlocal in_flight, peak
        in_flight += 1
        peak = max(peak, in_flight)
        await asyncio.sleep(0.01)
        in_flight -= 1

    guarded = ConcurrencyLimitMiddleware(slow_app, limit=3)

    async def noop(*_):
        return None

    async def run():
        await asyncio.gather(*(guarded({"type": "http"}, noop, noop) for _ in range(20)))
        assert peak == 3
        # WebSockets aren't counted: four long-lived sockets don't wait for each other.
        await asyncio.gather(*(guarded({"type": "websocket"}, noop, noop) for _ in range(4)))

    asyncio.run(run())
    assert peak == 4  # the four sockets ran together, past the limit of 3
