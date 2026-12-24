from sqlalchemy import create_engine, make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import get_settings

DATABASE_URL = get_settings().database_url

# FastAPI runs sync endpoints on 40 worker threads; give them as many connections. The API also
# caps requests in flight below both (settings.max_concurrent_requests, app/middleware.py), so a
# burst queues instead of deadlocking. PostgreSQL allows 100 connections by default.
POOL = {"pool_size": 20, "max_overflow": 20}

url = make_url(DATABASE_URL)
if url.get_backend_name() != "sqlite":
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, **POOL)
elif url.database in (None, "", ":memory:"):  # in-memory: one shared connection, no pool to size
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
else:
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False}, pool_pre_ping=True, **POOL)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db():
    """One session per request.

    Async on purpose: FastAPI runs a sync dependency's clean-up on the same worker threads as the
    endpoints. Under load every thread could be waiting for a connection while the connections sit
    in finished requests whose clean-up can't get a thread to hand them back: a deadlock (found by
    loadtest/live_match.py with 200 viewers). Here the clean-up runs on the event loop instead.
    Creating the session touches no database; the endpoint's thread opens the connection.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
