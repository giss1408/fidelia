"""Liveness and readiness, the way the platform's other backends answer them (`regisse_kit.health`): /healthz never touches a dependency,
/readyz says 503 when one is down, and neither needs the Cloudflare origin secret (monitors and Render call them directly)."""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.main import app

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest.mark.parametrize("path", ["/health", "/healthz"])
async def test_liveness_needs_nothing(client, path):
    r = await client.get(path)
    assert r.status_code == 200 and r.json() == {"status": "ok"}


@pytest.mark.parametrize("path", ["/ready", "/readyz"])
async def test_readiness_is_ok_when_the_database_answers(client, path):
    r = await client.get(path)
    assert r.status_code == 200
    assert r.json()["status"] == "ok" and r.json()["checks"] == {"db": "ok"}


@pytest.mark.parametrize("path", ["/ready", "/readyz"])
async def test_readiness_is_503_when_the_database_is_down_and_says_no_detail(client, monkeypatch, path):
    class Broken:
        def connect(self):
            raise RuntimeError("password=hunter2 host=10.0.0.5")

    monkeypatch.setattr("app.main.engine", Broken())
    r = await client.get(path)
    assert r.status_code == 503
    assert r.json() == {"status": "degraded", "checks": {"db": "down"}}
    assert "hunter2" not in r.text


async def test_liveness_survives_a_database_outage(client, monkeypatch):
    class Broken:
        def connect(self):
            raise RuntimeError("down")

    monkeypatch.setattr("app.main.engine", Broken())
    assert (await client.get("/healthz")).status_code == 200


@pytest.mark.parametrize("path", ["/healthz", "/ready", "/readyz"])
async def test_health_routes_do_not_need_the_origin_secret(client, monkeypatch, path):
    monkeypatch.setenv("CLOUDFLARE_ORIGIN_SECRET", "s3cret-current-0123456789abcdef0123456789")
    assert (await client.get(path)).status_code == 200
