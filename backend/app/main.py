"""ArenaHub API entry point.

Run:  uvicorn app.main:app --reload   (from backend/)
Docs: http://localhost:8000/docs
"""
import asyncio
import contextlib
import logging
from alembic.runtime.migration import MigrationContext
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.engine import Engine

from . import __version__
from .config import get_settings
from .database import SessionLocal, engine
from .middleware import ConcurrencyLimitMiddleware, RequestGuardMiddleware, SecurityHeadersMiddleware
from .migrations import migration_heads
from .models import Channel
from .realtime import hub
from .routers import admin, ai, auth, channels, matches, media_auth, notifications, teams, tournaments, users, ws
from .services.media import get_media

log = logging.getLogger("arenahub")
API_PREFIX = "/api/v1"
RESYNC_SECONDS = 10


async def sync_recording_config() -> None:
    """Push channels' record flags to MediaMTX, whose API-made config is lost on restart.

    One list call per tick; only missing or out-of-date paths are written.
    """
    media = get_media()
    current = await media.path_record_configs()
    if current is None:
        return  # media server down; try again next tick
    with SessionLocal() as db:
        rows = db.execute(select(Channel.slug, Channel.record)).all()
    for slug, record in rows:
        path = f"live/{slug}"
        if current.get(path) != record:
            await media.set_recording(path, record)


async def resync_loop() -> None:
    while True:
        try:
            await sync_recording_config()
        except Exception:  # never let the loop die
            log.exception("recording config sync failed")
        await asyncio.sleep(RESYNC_SECONDS)


def expected_migration_heads() -> tuple[str, ...]:
    return migration_heads()


def check_database_revision(database_engine: Engine | None = None) -> None:
    """Fail fast unless the database is at the migration head(s) in this application."""
    database_engine = engine if database_engine is None else database_engine
    expected = expected_migration_heads()
    with database_engine.connect() as connection:
        current = tuple(sorted(MigrationContext.configure(connection).get_current_heads()))

    if current != expected:
        current_label = ", ".join(current) if current else "none"
        expected_label = ", ".join(expected)
        raise RuntimeError(
            "Database Alembic revision mismatch: "
            f"current revision(s): {current_label}; expected: {expected_label}. "
            "From backend/: run `python -m alembic -c alembic.ini upgrade head` to migrate, "
            "or `python -m app.seed` to reset to demo data (destructive). Then restart the API."
        )


STATUS_POLL_SECONDS = 2


async def publish_status_changes(statuses: dict, last: dict[str, tuple[bool, int]]) -> dict[str, tuple[bool, int]]:
    """Publish a "status" event for every stream whose live flag or viewer count changed."""
    now = {path: (st.live, st.viewers) for path, st in statuses.items() if path.startswith("live/")}
    changed = {p for p in now.keys() | last.keys() if now.get(p, (False, 0)) != last.get(p, (False, 0))}
    for path in sorted(changed):
        await hub.publish(f"channel:{path[len('live/'):]}", "status")
    if changed:
        await hub.publish("channels", "status")
    return now


async def status_watch_loop() -> None:
    """Turn MediaMTX status changes (live/offline, viewer counts) into push events.

    One poll for the whole server replaces every viewer polling the API, and it only runs while
    someone is subscribed to a stream.
    """
    last: dict[str, tuple[bool, int]] = {}
    while True:
        await asyncio.sleep(STATUS_POLL_SECONDS)
        try:
            if not hub.has_channel_subscribers():
                last.clear()
                continue
            statuses = await get_media().all_statuses()
            if statuses is None:
                continue
            last = await publish_status_changes(statuses, last)
        except Exception:  # never let the loop die
            log.exception("stream status watch failed")


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if settings.env != "test" or engine.dialect.name != "sqlite":
        check_database_revision()
    hub.bind_loop()
    tasks = [asyncio.create_task(resync_loop()), asyncio.create_task(status_watch_loop())]
    yield
    for task in tasks:
        task.cancel()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title="ArenaHub API",
        description="One platform for sports & esports tournaments: teams, fixtures, brackets, "
        "results and live video.",
        version=__version__,
        lifespan=lifespan,
    )
    # Outermost last: headers wrap everything (even 429s and errors), CORS lets browsers read a 429.
    app.add_middleware(ConcurrencyLimitMiddleware)  # innermost: only requests that passed the guards wait
    app.add_middleware(RequestGuardMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origins,
        allow_credentials=True,  # the refresh-token cookie (explicit origins only, never "*")
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    for r in (auth, users, tournaments, teams, matches, notifications, channels, media_auth, ws, admin, ai):
        app.include_router(r.router, prefix=API_PREFIX)

    @app.get(f"{API_PREFIX}/health", tags=["health"])
    async def health():
        media_ok = (await get_media().all_statuses()) is not None
        return {"status": "ok", "version": __version__, "media_server": "ok" if media_ok else "unreachable"}

    return app


app = create_app()
