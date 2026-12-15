"""Fidelia signs nobody in itself any more: every protected route needs a token from `auth`, and without single sign-on it refuses everyone."""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.core import sso
from app.db import Base, engine
from app.main import app
from app.rate_limiter import limiter
from app.seed import seed_sample_data
from tests import platform_auth

pytestmark = pytest.mark.asyncio

ROUTE = "/api/merchant/staff"  # an owner-only route
SIGNED_IN = {"role": "merchant"}


@pytest_asyncio.fixture
async def client():
    limiter.enabled = False
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    await seed_sample_data()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    limiter.enabled = True


OWNER = "+2250700000002"


async def test_a_valid_token_opens_the_route(client):
    assert (await client.get(ROUTE, headers=platform_auth.headers("merchant", OWNER))).status_code == 200


async def test_with_single_sign_on_off_every_protected_route_answers_401(client, monkeypatch):
    monkeypatch.delenv("FIDELIA_SSO_ENABLED")
    assert (await client.get(ROUTE, headers=platform_auth.headers("merchant", OWNER))).status_code == 401
    assert (await client.get(ROUTE)).status_code == 401


async def test_the_app_refuses_to_start_without_single_sign_on_outside_tests(monkeypatch):
    monkeypatch.delenv("FIDELIA_SSO_ENABLED")
    monkeypatch.delenv("FIDELIA_ENV", raising=False)
    with pytest.raises(RuntimeError, match="FIDELIA_SSO_ENABLED"):
        sso.check_settings()
    monkeypatch.setenv("FIDELIA_ENV", "test")
    sso.check_settings()  # the suite itself may run with it off


async def test_the_app_starts_with_single_sign_on_on(monkeypatch):
    monkeypatch.delenv("FIDELIA_ENV", raising=False)
    sso.check_settings()


@pytest.mark.parametrize(
    "over",
    [
        {"aud": "flariane"},  # a token made for another product
        {"mcp": True},  # still on the temporary password: not a session yet
        {"exp": 1},  # expired
    ],
)
async def test_a_token_that_is_not_for_fidelia_people_is_refused(client, over):
    token = platform_auth.token("merchant", OWNER, **over)
    assert (await client.get(ROUTE, headers={"Authorization": f"Bearer {token}"})).status_code == 401


async def test_a_role_fidelia_does_not_know_is_refused(client):
    token = platform_auth.token("viewer", OWNER)
    assert (await client.get(ROUTE, headers={"Authorization": f"Bearer {token}"})).status_code == 401


async def test_a_token_signed_by_fidelia_itself_is_refused(client):
    import jwt

    forged = jwt.encode({"sub": "tel:" + OWNER, "role": "merchant"}, "test-only-jwt-secret", algorithm="HS256")
    assert (await client.get(ROUTE, headers={"Authorization": f"Bearer {forged}"})).status_code == 401
