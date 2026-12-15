"""Every column that holds a person's `tel:` key is classified, so a move or a deletion cannot miss a table."""

from sqlalchemy import String

from app.db import Base
from app.services.account_move import AUDIT, OWNED


def test_every_account_key_column_is_classified():
    """A new column holding a `tel:` key must say whether it follows the
    person to a new number (OWNED) or records history (AUDIT)."""
    known = {(m.__tablename__, c) for m, c in OWNED + AUDIT}
    not_accounts = {
        ("payments", "recipient_id"), ("payments", "idempotency_key"), ("payment_refunds", "idempotency_key"),
        ("transactions", "idempotency_key"), ("identity_profiles", "verification_provider"),
    }
    unclassified = [
        (table.name, column.name)
        for table in Base.metadata.sorted_tables
        for column in table.columns
        if isinstance(column.type, String) and column.type.length == 128
        and (table.name, column.name) not in known | not_accounts
    ]
    assert unclassified == []
