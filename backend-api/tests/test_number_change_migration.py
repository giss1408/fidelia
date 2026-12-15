"""Migration 0032: the number-change history is keyed by phone, not by a `users` row, and keeps every row it already holds."""

import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
PRIOR_REVISION = "0031_venue_staff_auth_user"
REVISION = "0032_number_changes_by_phone"


def _alembic(db_path: Path, *args: str):
    env = {
        **os.environ,
        "DATABASE_URL": f"sqlite+aiosqlite:///{db_path}",
        "FIDELIA_SECRET_KEY": "test-only-jwt-secret",
        "MOBILE_MONEY_SECRETS": "dev-secret",
        "FIDELIA_SEED_SAMPLE": "0",
    }
    return subprocess.run([sys.executable, "-m", "alembic", "-c", "alembic.ini", *args], cwd=BACKEND, env=env, capture_output=True, text=True)


def test_upgrading_keeps_both_history_rows_and_their_phones():
    db_path = Path(tempfile.mkdtemp(prefix="fidelia-migration-")) / "numbers.db"
    assert _alembic(db_path, "upgrade", PRIOR_REVISION).returncode == 0
    connection = sqlite3.connect(db_path)
    connection.executescript(
        """
        INSERT INTO users (id, phone_e164, roles, disabled, created_at) VALUES (1, '+2250700000001', 'customer', 0, '2026-09-01 10:00:00');
        INSERT INTO account_number_changes (id, user_id, old_phone_e164, new_phone_e164, method, created_at)
        VALUES (1, 1, '+2250700000009', '+2250700000001', 'self_service', '2026-09-02 10:00:00'),
               (2, 1, '+2250700000008', '+2250700000009', 'recovery', '2026-09-03 10:00:00');
        """
    )
    connection.commit()
    connection.close()

    upgraded = _alembic(db_path, "upgrade", REVISION)
    assert upgraded.returncode == 0, upgraded.stderr

    connection = sqlite3.connect(db_path)
    try:
        columns = [row[1] for row in connection.execute("PRAGMA table_info(account_number_changes)")]
        rows = connection.execute("SELECT old_phone_e164, new_phone_e164, method FROM account_number_changes ORDER BY id").fetchall()
    finally:
        connection.close()
    assert "user_id" not in columns
    assert rows == [("+2250700000009", "+2250700000001", "self_service"), ("+2250700000008", "+2250700000009", "recovery")]


def test_the_legacy_sign_in_tables_are_dropped_and_the_history_stays():
    db_path = Path(tempfile.mkdtemp(prefix="fidelia-migration-")) / "legacy.db"
    assert _alembic(db_path, "upgrade", REVISION).returncode == 0
    connection = sqlite3.connect(db_path)
    connection.executescript(
        """
        INSERT INTO users (id, phone_e164, roles, disabled, created_at) VALUES (1, '+2250700000001', 'customer', 0, '2026-09-01 10:00:00');
        INSERT INTO account_number_changes (id, old_phone_e164, new_phone_e164, method, created_at)
        VALUES (1, '+2250700000009', '+2250700000001', 'auth', '2026-09-02 10:00:00');
        """
    )
    connection.commit()
    connection.close()

    upgraded = _alembic(db_path, "upgrade", "head")
    assert upgraded.returncode == 0, upgraded.stderr

    connection = sqlite3.connect(db_path)
    try:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        columns = [row[1] for row in connection.execute("PRAGMA table_info(account_number_changes)")]
        kept = connection.execute("SELECT old_phone_e164, new_phone_e164 FROM account_number_changes").fetchall()
    finally:
        connection.close()
    assert not tables & {"users", "otp_challenges", "refresh_tokens", "recovery_requests"}
    assert "recovery_request_id" not in columns
    assert kept == [("+2250700000009", "+2250700000001")]


def test_an_empty_database_reaches_head():
    db_path = Path(tempfile.mkdtemp(prefix="fidelia-migration-")) / "empty.db"
    upgraded = _alembic(db_path, "upgrade", "head")
    assert upgraded.returncode == 0, upgraded.stderr
