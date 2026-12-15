"""Fidelia asks the platform `auth` service to create and remove the people it enrols (merchants, cashiers, agents).

`POST /v1/service/staff` makes a pending account and an activation request for the team to send on WhatsApp; the person then chooses a
password of her own. A person who already has a Fidelia customer account keeps her password and gains the role. Admins are never enrolled
from here: a super admin creates them in `auth`.

URL and key: FIDELIA_SSO_AUTH_URL and FIDELIA_SSO_SERVICE_KEY (the same pair `core/sso.py` uses). Nothing here logs a phone number.
"""

import os
from typing import Literal

import httpx

StaffRole = Literal["merchant", "cashier", "agent"]

# Tests install a mock transport here.
_transport: httpx.AsyncBaseTransport | None = None


class AuthRefused(Exception):
    """`auth` said no; `code` is the `detail` it gave (for example `phone_taken`)."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class AuthUnavailable(Exception):
    """`auth` could not be asked: not configured, not reachable, or failing."""


async def _call(method: str, path: str, json: dict | None = None) -> httpx.Response:
    url, key = os.getenv("FIDELIA_SSO_AUTH_URL"), os.getenv("FIDELIA_SSO_SERVICE_KEY")
    if not url or not key:
        raise AuthUnavailable("not_configured")
    try:
        async with httpx.AsyncClient(base_url=url.rstrip("/"), timeout=10, transport=_transport) as client:
            response = await client.request(method, path, json=json, headers={"X-Service-Key": key})
    except httpx.HTTPError as error:
        raise AuthUnavailable(type(error).__name__) from None
    if response.status_code >= 500:
        raise AuthUnavailable(f"status_{response.status_code}")
    return response


def _detail(response: httpx.Response) -> str:
    try:
        detail = response.json().get("detail")
    except ValueError:
        detail = None
    return detail if isinstance(detail, str) else "refused"


async def enrol_staff(phone_e164: str, display_name: str, role: StaffRole) -> str:
    """Creates (or upgrades) the person at `auth` and returns her auth user id."""
    response = await _call("POST", "/v1/service/staff", {"phone": phone_e164, "display_name": display_name, "role": role, "allow_existing": True})
    if response.status_code != 201:
        raise AuthRefused(_detail(response))
    try:
        return str(response.json()["user_id"])
    except (ValueError, KeyError):
        raise AuthUnavailable("bad_answer") from None


async def remove_staff(auth_user_id: str, role: StaffRole) -> None:
    """Takes that one role away at `auth` (the person may hold others). A person who is already gone is fine."""
    response = await _call("DELETE", f"/v1/service/staff/{auth_user_id}?role={role}")
    if response.status_code not in (200, 404):
        raise AuthRefused(_detail(response))
