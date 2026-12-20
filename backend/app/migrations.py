"""Alembic helpers used by the app itself (startup check, demo-data seed).

The schema is defined only by the migrations in backend/alembic/versions; nothing in the app
creates tables directly.
"""
import warnings
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, MetaData, text
from sqlalchemy.exc import SAWarning

from .database import Base

BACKEND_DIR = Path(__file__).resolve().parents[1]


def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["configure_logger"] = False  # keep the app's logging setup
    return cfg


def migration_heads() -> tuple[str, ...]:
    heads = tuple(sorted(ScriptDirectory.from_config(alembic_config()).get_heads()))
    if not heads:
        raise RuntimeError(f"No Alembic migration heads found under {BACKEND_DIR / 'alembic'}.")
    return heads


def upgrade_to_head(engine: Engine) -> None:
    """Apply every pending migration to the database behind `engine`."""
    cfg = alembic_config()
    with engine.begin() as connection:
        cfg.attributes["connection"] = connection
        command.upgrade(cfg, "head")


# ENUM types the migrations create on PostgreSQL (other databases store enums inline).
POSTGRES_ENUMS = (
    "matchstatus",
    "teamstatus",
    "tournamentstatus",
    "tournamentformat",
    "role",
    "organizationmemberstatus",
    "organizationmemberrole",
    "organizationstatus",
)


def _drop_sqlite_tables(engine: Engine, ours: set[str]) -> None:
    """Drop ArenaHub tables on SQLite with FK enforcement disabled only for teardown."""
    with engine.connect() as connection:
        connection.commit()
        prior_fk = connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
        connection.commit()
        if prior_fk:
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            connection.commit()
            if connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() != 0:
                connection.commit()
                raise RuntimeError("Could not disable SQLite foreign keys for schema reset")
            connection.commit()
        try:
            with connection.begin():
                existing = MetaData()
                existing.reflect(bind=connection, only=lambda name, _: name in ours)
                with warnings.catch_warnings():
                    # SQLite can't ALTER away the tournaments <-> teams cycle; it doesn't enforce it either.
                    warnings.filterwarnings("ignore", "Can't sort tables for DROP", SAWarning)
                    existing.drop_all(bind=connection)
        finally:
            if connection.in_transaction():
                connection.rollback()
            if prior_fk:
                connection.exec_driver_sql("PRAGMA foreign_keys=ON")
                connection.commit()
                if connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() != 1:
                    connection.commit()
                    raise RuntimeError("Could not restore SQLite foreign keys after schema reset")
                connection.commit()


def reset_schema(engine: Engine) -> None:
    """DESTRUCTIVE: drop every ArenaHub table (and Alembic's record), then rebuild via migrations.

    Works on a fresh database, one created by older versions, and one already at head. Tables
    are reflected from the database itself so the real constraint names are used: PostgreSQL
    can only drop the tournaments <-> teams cycle with named constraints.
    """
    ours = set(Base.metadata.tables) | {"alembic_version"}
    if engine.dialect.name == "sqlite":
        _drop_sqlite_tables(engine, ours)
    else:
        with engine.begin() as connection:
            existing = MetaData()
            existing.reflect(bind=connection, only=lambda name, _: name in ours)
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", "Can't sort tables for DROP", SAWarning)
                existing.drop_all(bind=connection)
            if connection.dialect.name == "postgresql":
                for enum_name in POSTGRES_ENUMS:
                    connection.execute(text(f'DROP TYPE IF EXISTS "{enum_name}"'))
    upgrade_to_head(engine)
    # Pooled PostgreSQL connections cache type OIDs; the enum types were just recreated with new
    # ones, so start over with fresh connections ("cache lookup failed for type …" otherwise).
    engine.dispose()
    if engine.dialect.name == "sqlite":
        with engine.connect() as connection:
            violations = connection.exec_driver_sql("PRAGMA foreign_key_check").all()
            if violations:
                raise RuntimeError(f"Foreign-key violations after schema reset: {violations}")
