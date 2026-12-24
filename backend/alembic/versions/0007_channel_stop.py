"""Stop a stream: channels.stopped_at.

While set, the media server's auth hook refuses publishers for the channel, so an encoder that
was disconnected by "Stop stream" can't reconnect with the same key.

Revision ID: 0007_channel_stop
Revises: 0006_live_scoring
Create Date: 2026-12-21
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0007_channel_stop'
down_revision: Union[str, None] = '0006_live_scoring'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('channels') as batch:
        batch.add_column(sa.Column('stopped_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('channels') as batch:
        batch.drop_column('stopped_at')
