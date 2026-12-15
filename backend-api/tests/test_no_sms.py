"""Fidelia sends no SMS and has no sign-in codes: nothing in the API or the imports says otherwise."""

import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent


def test_the_api_has_no_code_recovery_or_sms_route():
    from app.main import app

    paths = [path.lower() for path in app.openapi()["paths"]]
    assert [p for p in paths if "otp" in p or "recovery" in p or "orange" in p or p.startswith("/api/token")] == []


def test_the_api_has_no_sign_in_or_session_route_except_me():
    from app.main import app

    assert [p for p in app.openapi()["paths"] if p.startswith("/api/auth/")] == ["/api/auth/me"]


def test_importing_the_app_does_not_import_the_sms_sender():
    code = "import sys; import app.main; bad = [m for m in sys.modules if 'otp_sender' in m or 'orange_sms' in m or m == 'app.core.otp']; print(bad)"
    env = {"FIDELIA_SECRET_KEY": "x", "MOBILE_MONEY_SECRETS": "x", "DATABASE_URL": "sqlite+aiosqlite://", "PATH": "/usr/bin:/bin"}
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert out.stdout.strip() == "[]", out.stderr
