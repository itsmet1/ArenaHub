"""Live scoring: match events, the live/finished match statuses and the match clock.

- matchstatus gains "live" and "finished". On PostgreSQL that's a native ENUM, so the values are
  added to the type; other databases store the status as plain text, so nothing changes there.
- matches gains version (optimistic locking), period, clock_seconds / clock_started_at (the match
  clock), started_at and finished_at.
- match_events: one row per goal, card, map won or period change. Undo marks a row voided.

Downgrade drops the events, turns live/finished matches back into scheduled ones (their score is
cleared: it only existed as events) and rebuilds the PostgreSQL type without the new values
(PostgreSQL cannot drop a single enum value).

Revision ID: 0006_live_scoring
Revises: 0005_channel_match
Create Date: 2026-12-21
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0006_live_scoring'
down_revision: Union[str, None] = '0005_channel_match'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_STATUSES = ("scheduled", "completed")


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        # Allowed inside a transaction since PostgreSQL 12 (the values are only used after commit).
        op.execute("ALTER TYPE matchstatus ADD VALUE IF NOT EXISTS 'live'")
        op.execute("ALTER TYPE matchstatus ADD VALUE IF NOT EXISTS 'finished'")

    with op.batch_alter_table('matches') as batch:
        batch.add_column(sa.Column('version', sa.Integer(), server_default='0', nullable=False))
        batch.add_column(sa.Column('period', sa.String(length=20), nullable=True))
        batch.add_column(sa.Column('clock_seconds', sa.Integer(), server_default='0', nullable=False))
        batch.add_column(sa.Column('clock_started_at', sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column('started_at', sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        'match_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('match_id', sa.Integer(), nullable=False),
        sa.Column('seq', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=True),
        sa.Column('player_id', sa.Integer(), nullable=True),
        sa.Column('player_name', sa.String(length=100), nullable=True),
        sa.Column('value', sa.Integer(), server_default='1', nullable=False),
        sa.Column('minute', sa.Integer(), nullable=True),
        sa.Column('period', sa.String(length=20), nullable=True),
        sa.Column('client_id', sa.String(length=64), nullable=True),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('voided_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('voided_by_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['match_id'], ['matches.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id']),
        sa.ForeignKeyConstraint(['player_id'], ['players.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id']),
        sa.ForeignKeyConstraint(['voided_by_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('match_id', 'seq', name='uq_match_events_match_seq'),
        sa.UniqueConstraint('match_id', 'client_id', name='uq_match_events_match_client'),
    )
    op.create_index('ix_match_events_match_id', 'match_events', ['match_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_match_events_match_id', table_name='match_events')
    op.drop_table('match_events')
    op.execute(
        "UPDATE matches SET status = 'scheduled', home_score = NULL, away_score = NULL, "
        "winner_team_id = NULL WHERE status IN ('live', 'finished')"
    )
    with op.batch_alter_table('matches') as batch:
        for column in ('finished_at', 'started_at', 'clock_started_at', 'clock_seconds', 'period', 'version'):
            batch.drop_column(column)
    if op.get_bind().dialect.name == "postgresql":
        values = ", ".join(f"'{s}'" for s in OLD_STATUSES)
        op.execute("ALTER TYPE matchstatus RENAME TO matchstatus_with_live")
        op.execute(f"CREATE TYPE matchstatus AS ENUM ({values})")
        op.execute("ALTER TABLE matches ALTER COLUMN status TYPE matchstatus USING status::text::matchstatus")
        op.execute("DROP TYPE matchstatus_with_live")
