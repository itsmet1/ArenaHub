"""Cricket results: overs per innings, wickets, balls faced, batting order and no result.

Runs stay in matches.home_score / away_score, so brackets and winners work as before. Balls are
legal deliveries (18.3 overs = 111 balls), which is what net run rate needs.

Revision ID: 0008_cricket
Revises: 0007_channel_stop
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0008_cricket'
down_revision: Union[str, None] = '0007_channel_stop'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

MATCH_COLUMNS = ('home_wickets', 'away_wickets', 'home_balls', 'away_balls')


def upgrade() -> None:
    with op.batch_alter_table('tournaments') as batch:
        batch.add_column(sa.Column('overs_per_innings', sa.Integer(), nullable=True))
    with op.batch_alter_table('matches') as batch:
        for column in MATCH_COLUMNS:
            batch.add_column(sa.Column(column, sa.Integer(), nullable=True))
        batch.add_column(sa.Column('batted_first_team_id', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('no_result', sa.Boolean(), server_default=sa.false(), nullable=False))
        batch.create_foreign_key('matches_batted_first_team_id_fkey', 'teams',
                                 ['batted_first_team_id'], ['id'])
    # Existing cricket tournaments get the default T20 quota.
    op.execute("UPDATE tournaments SET overs_per_innings = 20 WHERE lower(trim(sport)) = 'cricket'")


def downgrade() -> None:
    with op.batch_alter_table('matches') as batch:
        batch.drop_constraint('matches_batted_first_team_id_fkey', type_='foreignkey')
        for column in (*MATCH_COLUMNS, 'batted_first_team_id', 'no_result'):
            batch.drop_column(column)
    with op.batch_alter_table('tournaments') as batch:
        batch.drop_column('overs_per_innings')
