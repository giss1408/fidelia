"""Who is signed in, and who may run a shop.

Fidelia does not sign anyone in: people sign up and sign in at the platform `auth` service, and Fidelia accepts the tokens it issues
(`core/sso.py`). What stays here:

    GET  /api/auth/me
    POST /api/admin/users/roles  (admin) enrol a merchant (optionally linked to a venue) or an agent in `auth`

The token subject is `phone_key(e164)`, the key counter loyalty already uses, so a customer's counter points follow them into the app the
moment they sign up with the number.
"""

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import models
from ..core import auth_client, security
from ..core.phone import InvalidPhone, mask_phone, normalize_phone, phone_key
from ..db import get_db

router = APIRouter()


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class MeOut(BaseModel):
    sub: str
    role: str
    phone_masked: str | None


def phone_or_422(raw: str, country_code: str) -> str:
    try:
        return normalize_phone(raw, country_code)
    except InvalidPhone as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/auth/me", response_model=MeOut)
async def me(user=Depends(security.get_current_user)):
    sub = user["username"]
    masked = mask_phone(sub[4:]) if sub.startswith("tel:") else None
    return MeOut(sub=sub, role=user["role"], phone_masked=masked)


# --- Admin: who may run a shop, enroll shops, administer --------------------


class GrantRoleIn(BaseModel):
    phone: str = Field(min_length=6, max_length=32)
    country_code: str = Field(default="CI", min_length=2, max_length=2)
    role: Literal["merchant", "agent", "admin"]
    # With role=merchant: the venue this number will run from the merchant app.
    venue_id: int | None = None


class GrantRoleOut(BaseModel):
    phone_masked: str
    roles: list[str]
    venue_id: int | None


@router.post("/admin/users/roles", response_model=GrantRoleOut, dependencies=[Depends(security.require_step_up())])
async def grant_role(payload: GrantRoleIn, db: AsyncSession = Depends(get_db), admin=Depends(security.require_role("admin"))):
    if payload.role == "admin":
        # Admins are made in `auth` by a super admin, with the authenticator code; Fidelia never creates one.
        raise HTTPException(status_code=422, detail="granted_in_auth")
    e164 = phone_or_422(payload.phone, payload.country_code)
    venue = None
    if payload.venue_id is not None:
        if payload.role != "merchant":
            raise HTTPException(status_code=422, detail="venue_id only applies to role=merchant")
        venue = await db.get(models.Venue, payload.venue_id)
        if venue is None:
            raise HTTPException(status_code=404, detail="Venue not found")

    if venue is not None:
        await link_merchant(db, e164, venue)
    else:
        await enrol_in_auth(e164, "Gerant Fidelia" if payload.role == "merchant" else "Agent Fidelia", payload.role)
    await db.commit()
    return GrantRoleOut(phone_masked=mask_phone(e164), roles=[payload.role], venue_id=payload.venue_id)


async def enrol_in_auth(e164: str, display_name: str, role: Literal["merchant", "cashier", "agent"]) -> str:
    """Has `auth` create the person (or give an existing one the role) and returns her auth id. Refusal and outage become clean HTTP errors."""
    try:
        return await auth_client.enrol_staff(e164, display_name, role)
    except auth_client.AuthRefused as refused:
        if refused.code == "phone_taken":
            raise HTTPException(status_code=409, detail="Ce numero est deja utilise par un autre service de la plateforme et ne peut pas etre inscrit ici.") from None
        raise HTTPException(status_code=409, detail=f"Inscription refusee : {refused.code}") from None
    except auth_client.AuthUnavailable:
        raise HTTPException(status_code=503, detail="auth_unavailable") from None


async def link_merchant(db: AsyncSession, e164: str, venue: models.Venue) -> None:
    """Makes `e164` the merchant who runs `venue` from Fidelia Pro.

    One number runs one shop: the merchant app finds "my shop" from the
    token alone, so a second one would be picked at random.
    """
    key = phone_key(e164)
    other = (
        await db.execute(select(models.Venue.name).where(models.Venue.owner_username == key, models.Venue.id != venue.id))
    ).scalars().first()
    if other is not None:
        raise HTTPException(status_code=409, detail=f"Ce numero gere deja un commerce : {other}")
    # Fidelia Pro opens the owner's session first, so a cashier made owner
    # would silently lose their cashier shop. The owner there removes them first.
    employer = (
        await db.execute(
            select(models.Venue.name)
            .join(models.VenueStaff, models.VenueStaff.venue_id == models.Venue.id)
            .where(models.VenueStaff.user_key == key, models.VenueStaff.removed_at.is_(None))
        )
    ).scalars().first()
    if employer is not None:
        raise HTTPException(status_code=409, detail=f"Ce numero est caissier chez {employer}. Le gerant doit d'abord le retirer de son equipe.")
    await enrol_in_auth(e164, venue.name, "merchant")
    venue.owner_username = key
