"""Group stage: the "groups" format (groups, then a knockout).

- tournamentformat gains "groups". On PostgreSQL that's a native ENUM, so the value is added with
  ALTER TYPE (downgrade rebuilds the type; groups tournaments become leagues).
- tournaments.group_count / advance_per_group: how many groups, how many teams go through from each.
- teams.group_label: the group a registration was drawn into ("A", "B", ...).
- matches.group_label: the group of a group-stage match (NULL for knockout matches).
- matches.home_from / away_from: where an empty knockout slot is filled from ("A1" = Group A winner).

Revision ID: 0009_group_stage
Revises: 0008_cricket
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0009_group_stage'
down_revision: Union[str, None] = '0008_cricket'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_FORMATS = ("knockout", "league")


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        # Allowed inside a transaction since PostgreSQL 12 (the value is only used after commit).
        op.execute("ALTER TYPE tournamentformat ADD VALUE IF NOT EXISTS 'groups'")
    with op.batch_alter_table('tournaments') as batch:
        batch.add_column(sa.Column('group_count', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('advance_per_group', sa.Integer(), nullable=True))
    with op.batch_alter_table('teams') as batch:
        batch.add_column(sa.Column('group_label', sa.String(length=2), nullable=True))
    with op.batch_alter_table('matches') as batch:
        batch.add_column(sa.Column('group_label', sa.String(length=2), nullable=True))
        batch.add_column(sa.Column('home_from', sa.String(length=3), nullable=True))
        batch.add_column(sa.Column('away_from', sa.String(length=3), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('matches') as batch:
        for column in ('away_from', 'home_from', 'group_label'):
            batch.drop_column(column)
    with op.batch_alter_table('teams') as batch:
        batch.drop_column('group_label')
    with op.batch_alter_table('tournaments') as batch:
        batch.drop_column('advance_per_group')
        batch.drop_column('group_count')
    # The old formats can't express groups; such tournaments keep their matches as a league.
    op.execute("UPDATE tournaments SET format = 'league' WHERE format = 'groups'")
    if op.get_bind().dialect.name == "postgresql":
        values = ", ".join(f"'{s}'" for s in OLD_FORMATS)
        op.execute("ALTER TYPE tournamentformat RENAME TO tournamentformat_with_groups")
        op.execute(f"CREATE TYPE tournamentformat AS ENUM ({values})")
        op.execute("ALTER TABLE tournaments ALTER COLUMN format TYPE tournamentformat "
                   "USING format::text::tournamentformat")
        op.execute("DROP TYPE tournamentformat_with_groups")
