import asyncio
import contextlib
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from .api import channels, media_auth
from .config import get_settings
from .db import Base, SessionLocal, engine
from .media import get_media
from .models import Channel

log = logging.getLogger("arenahub")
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


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)  # TODO: replace with Alembic migrations (plan §2.1)
    task = asyncio.create_task(resync_loop())
    yield
    task.cancel()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="ArenaHub API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(channels.router, prefix="/api/v1")
    app.include_router(media_auth.router, prefix="/api/v1")

    @app.get("/api/v1/health", tags=["meta"])
    async def health():
        media_ok = (await get_media().all_statuses()) is not None
        return {"status": "ok", "media_server": "ok" if media_ok else "unreachable"}

    return app


app = create_app()
