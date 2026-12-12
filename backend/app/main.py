"""ArenaHub API entry point.

Run:  uvicorn app.main:app --reload   (from backend/)
Docs: http://localhost:8000/docs
"""
import asyncio
import contextlib
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, select

from .config import get_settings
from .database import Base, SessionLocal, engine
from .models import Channel
from .routers import auth, channels, matches, media_auth, notifications, teams, tournaments, users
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


def check_schema() -> None:
    """Fail fast on a database created by an older version (there are no migrations yet)."""
    insp = inspect(engine)
    if "channels" in insp.get_table_names():
        columns = {c["name"] for c in insp.get_columns("channels")}
        if "owner_id" not in columns:
            raise RuntimeError(
                "The database was created by an older ArenaHub version (channels have no owner). "
                "Reset it with `python -m app.seed` (demo data) or delete backend/arenahub.db."
            )
    if "users" in insp.get_table_names():
        columns = {c["name"] for c in insp.get_columns("users")}
        if "username" not in columns:
            raise RuntimeError(
                "The database was created by an older ArenaHub version (users have no username). "
                "Reset it with `python -m app.seed` (demo data) or delete backend/arenahub.db."
            )
    if "players" in insp.get_table_names():
        columns = {c["name"] for c in insp.get_columns("players")}
        if "member_status" not in columns:
            raise RuntimeError(
                "The database was created by an older ArenaHub version (team memberships are not invitational). "
                "Reset it with `python -m app.seed` (demo data) or delete backend/arenahub.db."
            )


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    check_schema()
    Base.metadata.create_all(bind=engine)  # TODO: replace with Alembic migrations (plan §2.1)
    task = asyncio.create_task(resync_loop())
    yield
    task.cancel()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title="ArenaHub API",
        description="One platform for sports & esports tournaments: teams, fixtures, brackets, "
        "results and live video.",
        version="0.2.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for r in (auth, users, tournaments, teams, matches, notifications, channels, media_auth):
        app.include_router(r.router, prefix=API_PREFIX)

    @app.get(f"{API_PREFIX}/health", tags=["health"])
    async def health():
        media_ok = (await get_media().all_statuses()) is not None
        return {"status": "ok", "media_server": "ok" if media_ok else "unreachable"}

    return app


app = create_app()
