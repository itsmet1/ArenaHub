"""Add individual and organization ownership to tournaments.

Revision ID: 0005_tournament_ownership
Revises: 0004_organizations
Create Date: 2026-12-13
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_tournament_ownership"
down_revision: Union[str, None] = "0004_organizations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CHECK_NAME = "ck_tournaments_exactly_one_owner"
OWNER_USER_FK = "fk_tournaments_owner_user_id_users"
OWNER_ORGANIZATION_FK = "fk_tournaments_owner_organization_id_organizations"
OWNER_USER_INDEX = "ix_tournaments_owner_user_id"
OWNER_ORGANIZATION_INDEX = "ix_tournaments_owner_organization_id"


def _run_sqlite_rebuild(operation, error_context: str) -> None:
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        operation()
        return

    dbapi_connection = bind.connection.driver_connection
    dbapi_connection.commit()
    foreign_keys_enabled = bind.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
    if foreign_keys_enabled:
        bind.exec_driver_sql("PRAGMA foreign_keys=OFF")
        if bind.exec_driver_sql("PRAGMA foreign_keys").scalar_one() != 0:
            raise RuntimeError("Could not disable SQLite foreign keys for tournament table rebuild")

    try:
        dbapi_connection.execute("BEGIN")
        operation()
        dbapi_connection.commit()
    except Exception:
        dbapi_connection.rollback()
        raise
    finally:
        if foreign_keys_enabled:
            bind.exec_driver_sql("PRAGMA foreign_keys=ON")

    if foreign_keys_enabled:
        violations = bind.exec_driver_sql("PRAGMA foreign_key_check").all()
        if violations:
            raise RuntimeError(f"{error_context}: {violations}")


def upgrade() -> None:
    _run_sqlite_rebuild(
        _upgrade_tournament_table,
        "Foreign-key violations after tournament migration",
    )


def _upgrade_tournament_table() -> None:
    with op.batch_alter_table("tournaments") as batch_op:
        batch_op.add_column(sa.Column("owner_user_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("owner_organization_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            OWNER_USER_FK,
            "users",
            ["owner_user_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_foreign_key(
            OWNER_ORGANIZATION_FK,
            "organizations",
            ["owner_organization_id"],
            ["id"],
            ondelete="RESTRICT",
        )

    tournaments = sa.table(
        "tournaments",
        sa.column("organizer_id", sa.Integer()),
        sa.column("owner_user_id", sa.Integer()),
        sa.column("owner_organization_id", sa.Integer()),
    )
    op.get_bind().execute(
        tournaments.update().values(
            owner_user_id=tournaments.c.organizer_id,
            owner_organization_id=None,
        )
    )

    with op.batch_alter_table("tournaments") as batch_op:
        batch_op.create_check_constraint(
            CHECK_NAME,
            "(owner_user_id IS NOT NULL AND owner_organization_id IS NULL) OR "
            "(owner_user_id IS NULL AND owner_organization_id IS NOT NULL)",
        )
        batch_op.create_index(OWNER_USER_INDEX, ["owner_user_id"], unique=False)
        batch_op.create_index(OWNER_ORGANIZATION_INDEX, ["owner_organization_id"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    tournaments = sa.table(
        "tournaments",
        sa.column("organizer_id", sa.Integer()),
        sa.column("owner_user_id", sa.Integer()),
        sa.column("owner_organization_id", sa.Integer()),
    )
    organization_owned = bind.execute(
        sa.select(tournaments.c.owner_organization_id)
        .where(tournaments.c.owner_organization_id.is_not(None))
        .limit(1)
    ).first()
    if organization_owned is not None:
        raise RuntimeError(
            "Cannot downgrade tournament ownership while organization-owned tournaments exist"
        )
    individual_owner_mismatch = bind.execute(
        sa.select(tournaments.c.owner_user_id)
        .where(
            tournaments.c.owner_organization_id.is_(None),
            tournaments.c.owner_user_id != tournaments.c.organizer_id,
        )
        .limit(1)
    ).first()
    if individual_owner_mismatch is not None:
        raise RuntimeError(
            "Cannot downgrade tournament ownership while an individual owner differs from its creator"
        )

    _run_sqlite_rebuild(
        _downgrade_tournament_table,
        "Foreign-key violations after tournament ownership downgrade",
    )


def _downgrade_tournament_table() -> None:
    with op.batch_alter_table("tournaments") as batch_op:
        batch_op.drop_index(OWNER_ORGANIZATION_INDEX)
        batch_op.drop_index(OWNER_USER_INDEX)
        batch_op.drop_constraint(CHECK_NAME, type_="check")
        batch_op.drop_constraint(OWNER_ORGANIZATION_FK, type_="foreignkey")
        batch_op.drop_constraint(OWNER_USER_FK, type_="foreignkey")
        batch_op.drop_column("owner_organization_id")
        batch_op.drop_column("owner_user_id")
