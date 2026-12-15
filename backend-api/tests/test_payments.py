import pytest
from httpx import ASGITransport, AsyncClient
from app.main import app
from tests import platform_auth


@pytest.mark.asyncio
async def test_create_payment():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # get token
        token_resp = platform_auth.demo_login("demo")
        assert token_resp.status_code == 200
        token = token_resp.json()["access_token"]

        r = await ac.post(
            "/api/payments",
            json={"amount": 10.5, "currency": "XOF", "recipient_id": "user-1"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 201
        data = r.json()
        assert data["id"] >= 1
        assert data["amount"] == "10.5000000000"
        assert data["provider"] == "sandbox"
        assert data["status"] == "pending"

        retry = await ac.post(
            "/api/payments",
            json={"amount": 10.5, "currency": "XOF", "recipient_id": "user-1", "idempotency_key": "payment-retry-001"},
            headers={"Authorization": f"Bearer {token}"},
        )
        retry_again = await ac.post(
            "/api/payments",
            json={"amount": 10.5, "currency": "XOF", "recipient_id": "user-1", "idempotency_key": "payment-retry-001"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert retry.status_code == 201
        assert retry_again.status_code == 201
        assert retry.json()["id"] == retry_again.json()["id"]

        mismatch = await ac.post(
            "/api/payments",
            json={"amount": 10.5, "currency": "GHS", "recipient_id": "user-1"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert mismatch.status_code == 422
