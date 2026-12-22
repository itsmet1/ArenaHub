"""Follow tournaments: tournament_follows (one row per user following a tournament).

The pair (user_id, tournament_id) is the key; follows go with their tournament or user.

Revision ID: 0010_follows
Revises: 0009_group_stage
Create Date: 2026-12-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0010_follows'
down_revision: Union[str, None] = '0009_group_stage'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'tournament_follows',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('tournament_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['tournament_id'], ['tournaments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'tournament_id'),
    )
    op.create_index(op.f('ix_tournament_follows_tournament_id'), 'tournament_follows',
                    ['tournament_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_tournament_follows_tournament_id'), table_name='tournament_follows')
    op.drop_table('tournament_follows')
