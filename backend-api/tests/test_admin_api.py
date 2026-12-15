"""What the fidelia-installer screen relies on: shops and their wallets, as an admin signed in at `auth`."""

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


@pytest_asyncio.fixture
async def client(monkeypatch):
    monkeypatch.delenv("FIDELIA_ENV", raising=False)
    limiter.enabled = False
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    await seed_sample_data()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    limiter.enabled = True


async def _admin(ac):
    return platform_auth.headers("admin")


@pytest.mark.asyncio
async def test_list_search_and_edit_a_shop(client):
    admin = await _admin(client)
    shops = (await client.get("/api/admin/venues", headers=admin)).json()
    assert len(shops) > 5
    assert {"images", "videos", "has_merchant"} <= set(shops[0])

    found = (await client.get("/api/admin/venues", params={"q": "tantie"}, headers=admin)).json()
    assert [s["name"] for s in found] == ["Chez Tantie Awa (exemple)"]
    assert found[0]["has_merchant"] is True

    venue_id = found[0]["id"]
    detail = (await client.get(f"/api/admin/venues/{venue_id}", headers=admin)).json()
    assert detail["merchant_phone"] == "+2250700000002"

    r = await client.patch(f"/api/admin/venues/{venue_id}", json={"opening_hours": "10h - 23h", "points_per_100": 3}, headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["opening_hours"] == "10h - 23h"
    assert r.json()["points_per_100"] == 3
    assert r.json()["name"] == "Chez Tantie Awa (exemple)"  # untouched


@pytest.mark.asyncio
async def test_adding_a_wallet_issues_the_payment_qr(client):
    admin = await _admin(client)
    venue = (await client.post("/api/admin/venues", json={"category": "mode", "name": "Boutique Ama", "commune": "Adjame"}, headers=admin)).json()
    assert venue["pay_code"] is None
    r = await client.patch(f"/api/admin/venues/{venue['id']}", json={"payout_provider": "orange", "payout_account": "07 01 01 01 01"}, headers=admin)
    assert r.json()["pay_code"]
    assert r.json()["payout_account"] == "+2250701010101"
