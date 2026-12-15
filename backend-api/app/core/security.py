"""Who is calling: only people signed in at the platform `auth` service (`core/sso.py`) get in."""

import os

from fastapi import Depends, HTTPException, Request, status

from . import sso

# Fidelia's own secret for what it signs itself (the investor-brief cookie, wallet-change codes, statements, sealed secrets). It signs
# no sign-in token any more.
SECRET_KEY = os.getenv("FIDELIA_SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("FIDELIA_SECRET_KEY must be set before starting the application")


def _bearer(request: Request) -> str | None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None


def oauth2_scheme(request: Request) -> str:
    token = _bearer(request)
    if token is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    return token


def oauth2_optional(request: Request) -> str | None:
    """Same, but a missing token is not an error: for the public catalogue."""
    return _bearer(request)


def identity_from_token(token: str) -> dict | None:
    """{"username", "role", ...} for a token from `auth`, or None. Never raises on a bad token."""
    return sso.user_from_token(token)


async def get_current_user(token: str = Depends(oauth2_scheme)):
    user = identity_from_token(token)
    if user is None:
        # Single sign-on off, a token for another product, a role Fidelia does not know, the temporary-password mark, an expired
        # token: all the same answer, and never an open route.
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication credentials")
    return user


async def get_optional_user(token: str | None = Depends(oauth2_optional)):
    """The caller, or None for someone browsing without an account.

    The customer app shows offers, shops and on-duty pharmacies before any
    sign-in; only paying and points need one. A token that is present but
    invalid is still a 401, so the app renews it instead of silently
    showing the anonymous view to a signed-in customer."""
    if not token:
        return None
    return await get_current_user(token)


# Fidelia Pro sessions: the shop owner, and the cashiers the owner added.
# Routes a cashier may use take `require_role(*SHOP_STAFF)`; owner-only routes
# (money settings, deals, photos, location, statements, staff) keep "merchant".
SHOP_STAFF = ("merchant", "cashier")


def require_role(*roles: str):
    """Dependency factory: 403 unless the caller's token carries one of `roles`."""

    async def checker(user=Depends(get_current_user)):
        if user["role"] not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed for this account")
        return user

    return checker


def require_step_up(max_age_seconds: int = 300):
    """Route dependency for sensitive actions (wallet, staff, exports, role changes). The user must have
    re-proved a factor within `max_age_seconds` (password for shop staff, authenticator code for admins: `POST /v1/step-up` at
    auth gives a fresh token) AND the session must still be alive at auth."""

    async def checker(user=Depends(get_current_user)):
        from regisse_kit.sso import SsoError

        try:
            user["principal"].require_step_up(max_age_seconds, amr="totp" if user["role"] == "admin" else "pwd")
        except SsoError:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="step_up_required") from None
        alive = await sso.session_alive(user["token"])
        if alive is None and os.getenv("FIDELIA_SSO_MONEY_FAIL_CLOSED", "1") != "0":
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="sso_unavailable")
        if alive is False:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="sso_session_ended")
        return user

    return checker


# The default (5 minutes), shared by the routes that ask for a fresh proof.
step_up = require_step_up()
