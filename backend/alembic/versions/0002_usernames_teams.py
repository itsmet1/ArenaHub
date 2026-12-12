"""Usernames and reusable teams with invitations.

- users.username: required and unique. Existing users get one derived from their email
  (local part, cleaned up, made unique with a numeric suffix if needed).
- teams.tournament_id becomes optional: a team without a tournament is a captain's reusable team.
- teams.source_team_id: the reusable team a tournament registration was copied from.
- players.user_id / member_status: squad members invited by username, pending until they accept.
  Existing players were entered by name only, so they are "accepted".

Revision ID: 0002_usernames_teams
Revises: 0001_baseline
Create Date: 2026-12-12
"""
import re
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_usernames_teams"
down_revision: Union[str, None] = "0001_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

USERNAME_MAX = 30
USERNAME_MIN = 3


def username_from_email(email: str, taken: set[str]) -> str:
    """Same character rules as sign-up: letters, digits, dots, underscores, hyphens; 3–30 chars."""
    base = re.sub(r"[^A-Za-z0-9._-]", "", email.split("@", 1)[0])[:USERNAME_MAX] or "user"
    if len(base) < USERNAME_MIN:
        base = (base + "_user")[:USERNAME_MAX]
    candidate, n = base, 1
    while candidate.lower() in taken:
        n += 1
        suffix = str(n)
        candidate = base[: USERNAME_MAX - len(suffix)] + suffix
    taken.add(candidate.lower())
    return candidate


def upgrade() -> None:
    bind = op.get_bind()

    # --- users.username: add nullable, backfill, then require + index as unique
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("username", sa.String(length=USERNAME_MAX), nullable=True))

    users = sa.table("users", sa.column("id", sa.Integer), sa.column("email", sa.String),
                     sa.column("username", sa.String))
    taken: set[str] = set()
    for user_id, email in bind.execute(sa.select(users.c.id, users.c.email).order_by(users.c.id)).all():
        bind.execute(users.update().where(users.c.id == user_id)
                     .values(username=username_from_email(email, taken)))

    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column("username", existing_type=sa.String(length=USERNAME_MAX), nullable=False)
        batch_op.create_index("ix_users_username", ["username"], unique=True)

    # --- teams: reusable teams have no tournament; registrations remember their source team
    with op.batch_alter_table("teams") as batch_op:
        batch_op.alter_column("tournament_id", existing_type=sa.Integer(), nullable=True)
        batch_op.add_column(sa.Column("source_team_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key("fk_teams_source_team_id_teams", "teams", ["source_team_id"], ["id"])

    # --- players: invited members are linked to their account and accept/decline
    with op.batch_alter_table("players") as batch_op:
        batch_op.add_column(sa.Column("user_id", sa.Integer(), nullable=True))
        batch_op.add_column(
            sa.Column("member_status", sa.String(length=20), nullable=False, server_default="accepted")
        )
        batch_op.create_foreign_key("fk_players_user_id_users", "users", ["user_id"], ["id"])
    # The server default only existed to fill existing rows; the app sets the value itself.
    with op.batch_alter_table("players") as batch_op:
        batch_op.alter_column("member_status", existing_type=sa.String(length=20), server_default=None)


def downgrade() -> None:
    bind = op.get_bind()

    with op.batch_alter_table("players") as batch_op:
        batch_op.drop_constraint("fk_players_user_id_users", type_="foreignkey")
        batch_op.drop_column("member_status")
        batch_op.drop_column("user_id")

    # Reusable teams (no tournament) can't exist in the old schema. Tournament registrations copied
    # from them stay; only the link back is dropped.
    teams = sa.table("teams", sa.column("id", sa.Integer), sa.column("tournament_id", sa.Integer),
                     sa.column("source_team_id", sa.Integer))
    players = sa.table("players", sa.column("team_id", sa.Integer))
    bind.execute(teams.update().values(source_team_id=None))
    reusable = sa.select(teams.c.id).where(teams.c.tournament_id.is_(None))
    bind.execute(players.delete().where(players.c.team_id.in_(reusable)))
    bind.execute(teams.delete().where(teams.c.tournament_id.is_(None)))

    with op.batch_alter_table("teams") as batch_op:
        batch_op.drop_constraint("fk_teams_source_team_id_teams", type_="foreignkey")
        batch_op.drop_column("source_team_id")
        batch_op.alter_column("tournament_id", existing_type=sa.Integer(), nullable=False)

    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_index("ix_users_username")
        batch_op.drop_column("username")
