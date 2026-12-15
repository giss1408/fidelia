"""POST /api/customer/loyalty-consent: a customer who signed up in `auth` has no Fidelia row, and must still be able to agree to loyalty."""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app import models
from app.db import AsyncSessionLocal, Base, engine
from app.main import app
from app.rate_limiter import limiter
from app.seed import seed_sample_data
from tests import platform_auth

pytestmark = pytest.mark.asyncio

NEWCOMER = "+2250799887766"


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


async def rows():
    async with AsyncSessionLocal() as db:
        return (await db.execute(select(models.LoyaltyConsent).where(models.LoyaltyConsent.customer_id == f"tel:{NEWCOMER}"))).scalars().all()


async def test_a_new_customer_records_consent_and_a_second_call_changes_nothing(client):
    h = platform_auth.headers("customer", NEWCOMER)
    first = await client.post("/api/customer/loyalty-consent", json={"version": "2026-01"}, headers=h)
    assert first.status_code == 204
    again = await client.post("/api/customer/loyalty-consent", json={"version": "2026-02"}, headers=h)
    assert again.status_code == 204
    found = await rows()
    assert len(found) == 1 and found[0].source == "app" and found[0].consent_version == "2026-01"


async def test_the_recorded_consent_is_visible_to_the_customer(client):
    h = platform_auth.headers("customer", NEWCOMER)
    await client.post("/api/customer/loyalty-consent", json={"version": "2026-01"}, headers=h)
    assert (await client.get("/api/customer/loyalty-consent", headers=h)).json()["active"] is True


async def test_a_merchant_cannot_record_customer_consent(client):
    r = await client.post("/api/customer/loyalty-consent", json={"version": "2026-01"}, headers=platform_auth.headers("merchant"))
    assert r.status_code == 403
    assert await rows() == []
