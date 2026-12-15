"""venue_staff.auth_user_id: the cashier's id at the platform auth service

Revision ID: 0031_venue_staff_auth_user
Revises: 0030_auth_erase_outbox
Create Date: 2026-12-15 12:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = '0031_venue_staff_auth_user'
down_revision = '0030_auth_erase_outbox'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('venue_staff', sa.Column('auth_user_id', sa.String(length=64), nullable=True))


def downgrade():
    op.drop_column('venue_staff', 'auth_user_id')
