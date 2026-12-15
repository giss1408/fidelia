"""People Fidelia enrols (shop owners, cashiers, agents) are created in `auth`, never in Fidelia."""

from datetime import datetime

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app import models
from app.core import auth_client
from app.db import AsyncSessionLocal, Base, engine
from app.main import app
from app.rate_limiter import limiter
from app.seed import seed_sample_data
from tests import platform_auth

pytestmark = pytest.mark.asyncio

OWNER = "+2250700000002"  # seeded: runs "Chez Tantie Awa (exemple)"
CASHIER = "+2250711223344"
NEW_SHOP_OWNER = "+2250722334455"
AGENT = "+2250733445566"
SHOP = {"category": "maquis", "name": "Chez Koffi", "commune": "Treichville", "merchant_phone": NEW_SHOP_OWNER}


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


def owner():
    return platform_auth.headers("merchant", OWNER)


def admin():
    return platform_auth.headers("admin")


async def count(model) -> int:
    async with AsyncSessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(model))).scalar_one()


def auth_is_down(monkeypatch):
    """Only the enrolment call fails, so the step-up check (which also asks `auth`) is not what is being tested."""

    async def down(*args, **kwargs):
        raise auth_client.AuthUnavailable("down")

    monkeypatch.setattr(auth_client, "enrol_staff", down)


async def add_cashier(client, phone=CASHIER):
    return await client.post("/api/merchant/staff", json={"phone": phone, "name": "Awa"}, headers=owner())


async def test_adding_a_cashier_enrols_her_in_auth_once_and_keeps_the_auth_id(client, platform):
    r = await add_cashier(client)
    assert r.status_code == 201, r.text
    assert [(p, role) for p, _, role in platform.enrolled] == [(CASHIER, "cashier")]
    assert platform.enrolled[0][1] == "Awa"
    async with AsyncSessionLocal() as db:
        row = (await db.execute(select(models.VenueStaff).where(models.VenueStaff.user_key == f"tel:{CASHIER}"))).scalars().one_or_none()
    assert row is not None and row.auth_user_id
    assert "last_login_at" not in r.json()


async def test_auth_refusing_the_number_leaves_no_cashier(client, platform):
    platform.refuse("phone_taken")
    before = await count(models.VenueStaff)
    r = await add_cashier(client)
    assert r.status_code == 409
    assert "numero" in r.json()["detail"].lower()
    assert await count(models.VenueStaff) == before


async def test_auth_down_leaves_no_cashier(client, monkeypatch):
    auth_is_down(monkeypatch)
    before = await count(models.VenueStaff)
    r = await add_cashier(client)
    assert r.status_code == 503 and r.json()["detail"] == "auth_unavailable"
    assert await count(models.VenueStaff) == before


async def test_removing_a_cashier_takes_her_role_away_in_auth_once(client, platform):
    staff_id = (await add_cashier(client)).json()["id"]
    async with AsyncSessionLocal() as db:
        auth_id = (await db.get(models.VenueStaff, staff_id)).auth_user_id
    r = await client.delete(f"/api/merchant/staff/{staff_id}", headers=owner())
    assert r.status_code == 204
    assert platform.removed == [auth_id]
    assert platform.removed_roles == ["cashier"], "only the cashier role goes: she may also run a shop"


async def test_a_removed_cashier_can_be_hired_again(client, platform):
    first = (await add_cashier(client)).json()
    assert (await client.delete(f"/api/merchant/staff/{first['id']}", headers=owner())).status_code == 204
    again = await add_cashier(client)
    assert again.status_code == 201, again.text


async def test_a_failed_commit_takes_the_new_cashier_back_out_of_auth(client, platform, monkeypatch):
    from sqlalchemy.ext.asyncio import AsyncSession

    async def boom(self):
        raise RuntimeError("disk full")

    monkeypatch.setattr(AsyncSession, "commit", boom)
    with pytest.raises(RuntimeError):
        await add_cashier(client)
    assert len(platform.enrolled) == 1 and len(platform.removed) == 1


@pytest.mark.parametrize("who", ["admin", "agent"])
async def test_enrolling_a_shop_with_its_owner_enrols_the_owner_as_merchant(client, platform, who):
    h = admin() if who == "admin" else platform_auth.headers("agent")
    r = await client.post("/api/admin/venues", json=SHOP, headers=h)
    assert r.status_code == 201, r.text
    assert [(p, rl) for p, _, rl in platform.enrolled] == [(NEW_SHOP_OWNER, "merchant")]


@pytest.mark.parametrize("failure", ["refuse", "down"])
async def test_auth_failing_creates_no_shop(client, platform, monkeypatch, failure):
    platform.refuse("phone_taken") if failure == "refuse" else auth_is_down(monkeypatch)
    before = await count(models.Venue)
    r = await client.post("/api/admin/venues", json=SHOP, headers=admin())
    assert r.status_code == (409 if failure == "refuse" else 503)
    assert await count(models.Venue) == before


async def test_approving_a_partner_request_enrols_the_applicant_as_merchant(client, platform):
    async with AsyncSessionLocal() as db:
        db.add(models.PartnerRequest(
            category="maquis", shop_name="Chez Ya", commune="Cocody", phone_e164=NEW_SHOP_OWNER, country_code="CI",
            contact_name="Ya", status="pending", created_at=datetime(2026, 1, 1),
        ))
        await db.commit()
        request_id = (await db.execute(select(models.PartnerRequest.id))).scalars().first()
    r = await client.post(f"/api/admin/partner-requests/{request_id}/approve", json={"checks": ["called", "shop_seen"]}, headers=admin())
    assert r.status_code == 200, r.text
    assert [(p, rl) for p, _, rl in platform.enrolled] == [(NEW_SHOP_OWNER, "merchant")]


async def test_granting_agent_enrols_her_in_auth(client, platform):
    r = await client.post("/api/admin/users/roles", json={"phone": AGENT, "role": "agent"}, headers=admin())
    assert r.status_code == 200, r.text
    assert [(p, rl) for p, _, rl in platform.enrolled] == [(AGENT, "agent")]


async def test_granting_admin_is_refused_because_admins_are_made_in_auth(client, platform):
    r = await client.post("/api/admin/users/roles", json={"phone": AGENT, "role": "admin"}, headers=admin())
    assert r.status_code == 422 and r.json()["detail"] == "granted_in_auth"
    assert platform.enrolled == []


async def test_no_courtesy_sms_exists_any_more():
    from app.api import onboarding

    assert not hasattr(onboarding, "_notify")
