"""Add the "player" role.

On PostgreSQL the role column is a native ENUM, so the new value must be added to the type.
Other databases store the role as plain text (no CHECK constraint), so nothing changes there.

Downgrade turns players back into viewers and rebuilds the PostgreSQL type without "player"
(PostgreSQL cannot drop a single enum value).

Revision ID: 0003_player_role
Revises: 0002_usernames_teams
Create Date: 2026-12-12
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0003_player_role"
down_revision: Union[str, None] = "0002_usernames_teams"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ROLES_WITHOUT_PLAYER = ("admin", "organizer", "captain", "scorer", "viewer")


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        # Allowed inside a transaction since PostgreSQL 12 (the value is only used after commit).
        op.execute("ALTER TYPE role ADD VALUE IF NOT EXISTS 'player'")


def downgrade() -> None:
    op.execute("UPDATE users SET role = 'viewer' WHERE role = 'player'")
    if op.get_bind().dialect.name == "postgresql":
        values = ", ".join(f"'{r}'" for r in ROLES_WITHOUT_PLAYER)
        op.execute("ALTER TYPE role RENAME TO role_with_player")
        op.execute(f"CREATE TYPE role AS ENUM ({values})")
        op.execute("ALTER TABLE users ALTER COLUMN role TYPE role USING role::text::role")
        op.execute("DROP TYPE role_with_player")
