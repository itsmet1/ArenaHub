"""Migrations are the only source of the schema: the seed must leave a database the API accepts.

PostgreSQL tests run when ARENAHUB_TEST_POSTGRES_URL points at a throwaway database, e.g.
ARENAHUB_TEST_POSTGRES_URL=postgresql+psycopg://postgres@127.0.0.1:5432/arenahub_test
(its ArenaHub tables are dropped and recreated).
"""
import os

import pytest
from alembic import command
from sqlalchemy import create_engine, func, select, text

from app import seed
from app.main import check_database_revision
from app.migrations import alembic_config, reset_schema
from app.models import Channel, Tournament, User

PG_URL = os.environ.get("ARENAHUB_TEST_POSTGRES_URL")


def sqlite_engine(tmp_path):
    return create_engine(f"sqlite:///{tmp_path / 'arenahub.db'}")


def pg_engine():
    if not PG_URL:
        pytest.skip("set ARENAHUB_TEST_POSTGRES_URL to run PostgreSQL migration tests")
    return create_engine(PG_URL)


def counts(engine):
    with engine.connect() as c:
        return tuple(c.scalar(select(func.count()).select_from(m)) for m in (User, Tournament, Channel))


@pytest.fixture(params=["sqlite", "postgresql"])
def engine(request, tmp_path):
    eng = sqlite_engine(tmp_path) if request.param == "sqlite" else pg_engine()
    yield eng
    eng.dispose()


def test_seed_on_empty_database_is_accepted_at_startup(engine):
    seed.run(engine)
    check_database_revision(engine)
    assert counts(engine) == (15, 3, 1)


def test_seed_repairs_database_built_without_migrations(engine):
    """Databases created by the old seed (create_all, no alembic_version) — like existing dev DBs."""
    reset_schema(engine)
    with engine.begin() as c:
        c.execute(text("DROP TABLE alembic_version"))
    with pytest.raises(RuntimeError, match="revision mismatch"):
        check_database_revision(engine)
    seed.run(engine)
    check_database_revision(engine)
    assert counts(engine) == (15, 3, 1)


def test_seed_is_repeatable(engine):
    seed.run(engine)
    seed.run(engine)
    check_database_revision(engine)
    assert counts(engine) == (15, 3, 1)


def test_downgrade_then_upgrade_round_trips(engine):
    reset_schema(engine)
    cfg = alembic_config()
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.downgrade(cfg, "base")
        if engine.dialect.name == "postgresql":  # enum types must not survive the downgrade
            assert c.scalar(text("select count(*) from pg_type where typtype = 'e'")) == 0
        command.upgrade(cfg, "head")
    check_database_revision(engine)
