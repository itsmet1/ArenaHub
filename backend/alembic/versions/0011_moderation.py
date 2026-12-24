"""Moderation and audit log.

- audit_log: who changed what (actor, action, entity, tournament, summary, before/after as JSON).
  Append-only. Entries outlive their actor or tournament (the reference becomes NULL).
- tournaments.hidden_at / hidden_by_id / hidden_reason: set while an admin has hidden the tournament.

Revision ID: 0011_moderation
Revises: 0010_follows
Create Date: 2026-12-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '0011_moderation'
down_revision: Union[str, None] = '0010_follows'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        'audit_log',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('actor_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(length=40), nullable=False),
        sa.Column('entity', sa.String(length=20), nullable=False),
        sa.Column('entity_id', sa.Integer(), nullable=True),
        sa.Column('tournament_id', sa.Integer(), nullable=True),
        sa.Column('summary', sa.Text(), nullable=False),
        sa.Column('before', JSON, nullable=True),
        sa.Column('after', JSON, nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['tournament_id'], ['tournaments.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_audit_log_action'), 'audit_log', ['action'], unique=False)
    op.create_index(op.f('ix_audit_log_actor_id'), 'audit_log', ['actor_id'], unique=False)
    op.create_index(op.f('ix_audit_log_tournament_id'), 'audit_log', ['tournament_id'], unique=False)
    with op.batch_alter_table('tournaments') as batch:
        batch.add_column(sa.Column('hidden_at', sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column('hidden_by_id', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('hidden_reason', sa.String(length=300), nullable=True))
        batch.create_foreign_key('tournaments_hidden_by_id_fkey', 'users', ['hidden_by_id'], ['id'])


def downgrade() -> None:
    with op.batch_alter_table('tournaments') as batch:
        batch.drop_constraint('tournaments_hidden_by_id_fkey', type_='foreignkey')
        batch.drop_column('hidden_reason')
        batch.drop_column('hidden_by_id')
        batch.drop_column('hidden_at')
    op.drop_index(op.f('ix_audit_log_tournament_id'), table_name='audit_log')
    op.drop_index(op.f('ix_audit_log_actor_id'), table_name='audit_log')
    op.drop_index(op.f('ix_audit_log_action'), table_name='audit_log')
    op.drop_table('audit_log')
