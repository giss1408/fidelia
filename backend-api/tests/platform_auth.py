"""Sign-in for tests: tokens signed locally the way the platform `auth` service signs them, and a stand-in for the service itself.

`headers("merchant")` is a bearer header for a merchant. The suite turns single sign-on on for every test (`install`, used by the autouse
`platform` fixture in conftest.py), so no test needs a password, a code or a real service."""

import base64
import time
import uuid

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from regisse_kit.sso import SsoVerifier

from app.core import auth_client, sso
from app.seed import DEV_ADMIN_PHONE, DEV_AGENT_PHONE, DEV_CASHIER_PHONE, DEV_CLIENT_PHONE, DEV_DEMO_PHONE, DEV_MERCHANT_PHONE

ISS = "http://auth.test"
KEY = Ed25519PrivateKey.generate()

# The phone each role signs in with when a test does not choose one.
DEFAULT_PHONE = {
    "customer": DEV_CLIENT_PHONE,
    "merchant": DEV_DEMO_PHONE,
    "cashier": DEV_CASHIER_PHONE,
    "agent": DEV_AGENT_PHONE,
    "admin": DEV_ADMIN_PHONE,
}
# Who they are in the data: the token subject (`owner_username`, `customer_id`, `created_by`...).
IDENTITY = {name: f"tel:{phone}" for name, (_, phone) in {"demo": ("merchant", DEV_DEMO_PHONE), "client": ("customer", DEV_CLIENT_PHONE), "admin": ("admin", DEV_ADMIN_PHONE)}.items()}
# What the old demo accounts were called, and who they are now.
DEMO = {"demo": ("merchant", DEV_DEMO_PHONE), "client": ("customer", DEV_CLIENT_PHONE), "admin": ("admin", DEV_ADMIN_PHONE)}
_APP = {"customer": "customer", "merchant": "merchant", "cashier": "merchant", "agent": "agent", "admin": "admin"}


def _jwks() -> dict:
    raw = KEY.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return {"keys": [{"kty": "OKP", "crv": "Ed25519", "alg": "EdDSA", "kid": "k1", "x": base64.urlsafe_b64encode(raw).rstrip(b"=").decode()}]}


def token(role: str = "customer", phone: str | None = None, **over) -> str:
    now = int(time.time())
    claims = {
        "iss": ISS, "aud": "fidelia", "sub": str(uuid.uuid5(uuid.NAMESPACE_URL, phone or DEFAULT_PHONE[role])), "ph": f"tel:{phone or DEFAULT_PHONE[role]}",
        "role": role, "roles": [role], "app": _APP.get(role, role), "amr": ["pwd", "totp"] if role == "admin" else ["pwd"], "auth_time": now, "iat": now,
        "exp": now + 3600, "sid": "s-" + (phone or DEFAULT_PHONE[role]), **over,
    }
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, KEY, algorithm="EdDSA", headers={"kid": "k1"})


def headers(role: str = "customer", phone: str | None = None, **over) -> dict:
    return {"Authorization": f"Bearer {token(role, phone, **over)}"}


def demo_headers(username: str) -> dict:
    """The bearer for what used to be the `demo`, `client` or `admin` account."""
    role, phone = DEMO[username]
    return headers(role, phone)


class _Login:
    """What signing in used to answer: a status and an access token."""

    status_code = 200

    def __init__(self, access_token: str, role: str):
        self._body = {"access_token": access_token, "token_type": "bearer", "role": role}

    def json(self) -> dict:
        return self._body


def demo_login(username: str) -> _Login:
    """Replaces the old `POST /api/token` of the demo accounts (`demo`, `client`, `admin`): same answer shape, a platform token inside."""
    role, phone = DEMO[username]
    return _Login(token(role, phone), role)


def login(role: str, phone: str) -> _Login:
    """The answer of a sign-in at `auth` for `phone` with `role`, as the apps receive it (any local or international number format)."""
    from app.core.phone import normalize_phone

    return _Login(token(role, normalize_phone(phone, "CI")), role)


class FakeAuth:
    """Stands in for the `auth` service: records who Fidelia enrolled, removed or erased, and can refuse or be down."""

    def __init__(self) -> None:
        self.enrolled: list[tuple[str, str, str]] = []  # (phone, name, role)
        self.removed: list[str] = []
        self.erased: list[str] = []
        self.session_alive = True
        self._refuse: str | None = None
        self._down = False

    def refuse(self, code: str) -> None:
        self._refuse = code

    def down(self) -> None:
        self._down = True

    def handle(self, request: httpx.Request) -> httpx.Response:
        if self._down:
            raise httpx.ConnectError("auth is down", request=request)
        if request.method == "POST" and request.url.path == "/v1/service/staff":
            if self._refuse:
                return httpx.Response(409, json={"detail": self._refuse})
            import json

            body = json.loads(request.read())
            self.enrolled.append((body["phone"], body["display_name"], body["role"]))
            return httpx.Response(201, json={"user_id": str(uuid.uuid4()), "existing": False, "activation": "relay"})
        if request.method == "DELETE" and request.url.path.startswith("/v1/service/staff/"):
            self.removed.append(request.url.path.rsplit("/", 1)[1])
            return httpx.Response(200, json={"result": "role_removed"})
        if request.method == "POST" and request.url.path == "/v1/service/erase":
            import json

            self.erased.append(json.loads(request.read())["phone"])
            return httpx.Response(200, json={"result": "erased"})
        if request.method == "POST" and request.url.path == "/v1/introspect":
            return httpx.Response(200, json={"active": self.session_alive})
        return httpx.Response(404, json={"detail": "not_found"})


def install(monkeypatch) -> FakeAuth:
    """Single sign-on on, with local keys and a fake `auth`; undone by monkeypatch after the test."""
    fake = FakeAuth()
    for name, value in {
        "FIDELIA_SSO_ENABLED": "1", "FIDELIA_SSO_ISSUER": ISS, "FIDELIA_SSO_JWKS_URL": "http://auth.test/.well-known/jwks.json",
        "FIDELIA_SSO_AUTH_URL": "http://auth.test", "FIDELIA_SSO_SERVICE_KEY": "test-service-key-0123456789",
    }.items():
        monkeypatch.setenv(name, value)
    verifier = SsoVerifier(issuer=ISS, audience="fidelia", jwks_fetch=_jwks)
    monkeypatch.setattr(sso, "_verifier", lambda: verifier)
    monkeypatch.setattr(auth_client, "_transport", httpx.MockTransport(fake.handle))

    # sso.py makes its own calls (online session check, erase): they reach the fake too, unless a test passes its own transport
    real_client = httpx.AsyncClient
    mock = httpx.MockTransport(fake.handle)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real_client(**{**kw, "transport": kw.get("transport") or mock}))
    return fake
