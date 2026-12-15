"""Fidelia's client for the sign-in service: enrols and removes its staff with the service key, and says clearly why it could not."""

import httpx
import pytest

from app.core import auth_client
from app.core.auth_client import AuthRefused, AuthUnavailable, enrol_staff, remove_staff

PHONE = "+2250701020304"

pytestmark = pytest.mark.asyncio


@pytest.fixture
def sent(monkeypatch):
    """Requests the client made; the test sets `answer` to the response the fake service gives."""
    class Sent(list):
        box: dict

    log = Sent()
    box = {"answer": lambda request: httpx.Response(201, json={"user_id": "7d2f6a1e-0000-4000-8000-000000000001"})}

    def handle(request: httpx.Request) -> httpx.Response:
        log.append(request)
        return box["answer"](request)

    monkeypatch.setenv("FIDELIA_SSO_AUTH_URL", "http://auth.test")
    monkeypatch.setenv("FIDELIA_SSO_SERVICE_KEY", "test-service-key-0123456789")
    monkeypatch.setattr(auth_client, "_transport", httpx.MockTransport(handle))
    log.box = box
    return log


async def test_enrolling_returns_the_auth_user_id_and_sends_the_service_key(sent):
    uid = await enrol_staff(PHONE, "Awa Boutique", "cashier")
    assert uid == "7d2f6a1e-0000-4000-8000-000000000001"
    request = sent[0]
    assert request.method == "POST" and request.url.path == "/v1/service/staff"
    assert request.headers["x-service-key"] == "test-service-key-0123456789"
    assert request.read() == b'{"phone":"+2250701020304","display_name":"Awa Boutique","role":"cashier","allow_existing":true}'


async def test_a_refusal_carries_the_code_auth_gave(sent):
    sent.box["answer"] = lambda r: httpx.Response(409, json={"detail": "phone_taken"})
    with pytest.raises(AuthRefused) as refused:
        await enrol_staff(PHONE, "Awa", "merchant")
    assert refused.value.code == "phone_taken"


async def test_a_server_error_or_no_connection_means_unavailable(sent):
    sent.box["answer"] = lambda r: httpx.Response(500, text="boom")
    with pytest.raises(AuthUnavailable):
        await enrol_staff(PHONE, "Awa", "agent")

    def down(request):
        raise httpx.ConnectError("no route", request=request)

    sent.box["answer"] = down
    with pytest.raises(AuthUnavailable):
        await enrol_staff(PHONE, "Awa", "agent")


async def test_unset_url_or_key_means_unavailable(sent, monkeypatch):
    monkeypatch.delenv("FIDELIA_SSO_AUTH_URL")
    with pytest.raises(AuthUnavailable):
        await enrol_staff(PHONE, "Awa", "agent")
    assert sent == []


async def test_removing_sends_one_delete_and_a_missing_person_is_fine(sent):
    sent.box["answer"] = lambda r: httpx.Response(200, json={"result": "role_removed"})
    await remove_staff("7d2f6a1e-0000-4000-8000-000000000001", "cashier")
    # Only the cashier role goes: the same person may also run a shop.
    assert [(r.method, r.url.path, r.url.query) for r in sent] == [("DELETE", "/v1/service/staff/7d2f6a1e-0000-4000-8000-000000000001", b"role=cashier")]
    sent.box["answer"] = lambda r: httpx.Response(404, json={"detail": "user_not_found"})
    await remove_staff("7d2f6a1e-0000-4000-8000-000000000001", "cashier")  # already gone: nothing to do
