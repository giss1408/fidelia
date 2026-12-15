"""account_number_changes is keyed by phone: the user_id column goes, the rows stay

Revision ID: 0032_number_changes_by_phone
Revises: 0031_venue_staff_auth_user
Create Date: 2026-12-15 12:30:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = '0032_number_changes_by_phone'
down_revision = '0031_venue_staff_auth_user'
branch_labels = None
depends_on = None


def upgrade():
    # batch mode: SQLite cannot drop a column that carries an index and a foreign key in place.
    op.drop_index('ix_account_number_changes_user_id', table_name='account_number_changes')
    with op.batch_alter_table('account_number_changes') as batch:
        batch.drop_column('user_id')


def downgrade():
    with op.batch_alter_table('account_number_changes') as batch:
        batch.add_column(sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True))
    op.create_index('ix_account_number_changes_user_id', 'account_number_changes', ['user_id'])
