"""Fidelia no longer signs anyone in: the sign-in codes, sessions, recovery requests and users go

Revision ID: 0033_drop_legacy_sign_in
Revises: 0032_number_changes_by_phone
Create Date: 2026-12-15 13:00:00.000000

No data is carried over: there is no production, and people sign up and sign in at the platform auth service. The number-change history
keeps its rows (keyed by phone since 0032); only its link to a recovery request goes.
"""
from alembic import op

revision = '0033_drop_legacy_sign_in'
down_revision = '0032_number_changes_by_phone'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('account_number_changes') as batch:
        batch.drop_column('recovery_request_id')
    # Dropping a table drops its indexes with it. Children first: refresh_tokens and recovery_requests point at users.
    for table in ('recovery_requests', 'refresh_tokens', 'otp_challenges', 'users'):
        op.drop_table(table)


def downgrade():
    raise NotImplementedError("the legacy sign-in tables are gone for good; restore a backup instead")
