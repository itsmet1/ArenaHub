"""Link a broadcast channel to the fixture it shows.

channels.match_id (nullable, SET NULL when the match is deleted). Batch mode so SQLite can add the
foreign key (it rebuilds the table).

Revision ID: 0005_channel_match
Revises: 0004_auth_tokens
Create Date: 2026-12-12
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0005_channel_match'
down_revision: Union[str, None] = '0004_auth_tokens'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('channels') as batch:
        batch.add_column(sa.Column('match_id', sa.Integer(), nullable=True))
        batch.create_index('ix_channels_match_id', ['match_id'], unique=False)
        batch.create_foreign_key('fk_channels_match_id_matches', 'matches', ['match_id'], ['id'],
                                 ondelete='SET NULL')


def downgrade() -> None:
    with op.batch_alter_table('channels') as batch:
        batch.drop_constraint('fk_channels_match_id_matches', type_='foreignkey')
        batch.drop_index('ix_channels_match_id')
        batch.drop_column('match_id')
