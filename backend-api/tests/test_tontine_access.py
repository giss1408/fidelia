"""A tontine holds its members' phone numbers and payment references: only the organiser lets
people in, and a member reads nobody else's lines."""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests import platform_auth

ORGANISER, MEMBER, STRANGER = "0701000001", "0701000002", "0701000003"


def _as(number):
    return platform_auth.headers("customer", phone="+225" + number)


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


async def _group(ac, **extra):
    r = await ac.post("/api/tontines", json={"name": "Marché", "contribution_amount": 100, **extra}, headers=_as(ORGANISER))
    assert r.status_code == 200, r.text
    return r.json()["id"]


async def _add(ac, group, number, by=ORGANISER):
    return await ac.post(f"/api/tontines/{group}/join", json={"phone": number}, headers=_as(by))


async def _pay(ac, group, number, reference):
    r = await ac.post(f"/api/tontines/{group}/contribute", json={"amount": 100, "payment_reference": reference}, headers=_as(number))
    assert r.status_code == 200, r.text


@pytest.mark.asyncio
async def test_a_stranger_cannot_join_or_read_a_group(client):
    group = await _group(client)
    for body in ({}, {"phone": STRANGER}):
        r = await client.post(f"/api/tontines/{group}/join", json=body, headers=_as(STRANGER))
        assert r.status_code == 404, r.text
    assert (await client.get(f"/api/tontines/{group}/export", headers=_as(STRANGER))).status_code == 403


@pytest.mark.asyncio
async def test_only_the_organiser_adds_members(client):
    group = await _group(client)
    assert (await _add(client, group, MEMBER)).status_code == 200
    assert (await _add(client, group, STRANGER, by=MEMBER)).status_code == 403


@pytest.mark.asyncio
async def test_a_full_group_takes_nobody_else(client):
    group = await _group(client, max_members=2)
    assert (await _add(client, group, MEMBER)).status_code == 200
    assert (await _add(client, group, STRANGER)).status_code == 409


@pytest.mark.asyncio
async def test_a_member_exports_only_their_own_lines(client):
    group = await _group(client)
    await _add(client, group, MEMBER)
    await _pay(client, group, ORGANISER, "REF-ORG")
    await _pay(client, group, MEMBER, "REF-MEM")

    mine = (await client.get(f"/api/tontines/{group}/export", headers=_as(MEMBER))).text
    assert "REF-MEM" in mine and "REF-ORG" not in mine and ORGANISER not in mine

    everything = (await client.get(f"/api/tontines/{group}/export", headers=_as(ORGANISER))).text
    assert "REF-MEM" in everything and "REF-ORG" in everything


@pytest.mark.asyncio
async def test_a_wrong_number_is_refused(client):
    group = await _group(client)
    assert (await _add(client, group, "12345")).status_code == 422
