"""Account deletion, and the hook `auth` calls when a person's number changes.

* **Deleting an account** (Google Play's requirement): a customer deletes her own at once; shop staff ask and an admin decides
      DELETE /api/account
      POST   /api/account/deletion-request
      GET    /api/admin/deletion-requests, POST /api/admin/deletion-requests/{id}/done | /reject
* **A number moves**: the person proves the new number at `auth`, which tells Fidelia first, and everything keyed by the old number
  follows (`app/services/account_move.py`).
      POST   /api/internal/phone-changed   (auth's shared key only)

Signing in, changing a number, recovering an account and disabling someone are done at `auth`, not here.
"""

import hmac
import os
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import models
from ..core import security
from ..core.phone import phone_key
from ..db import get_db
from ..services import account_delete, auth_erase
from ..services.account_move import move_phone_keys
from .auth import phone_or_422, utcnow

router = APIRouter()


# --- The auth service moved a number ------------------------------------------


class PhoneChangedIn(BaseModel):
    old_phone: str = Field(min_length=6, max_length=32)
    new_phone: str = Field(min_length=6, max_length=32)


@router.post("/internal/phone-changed")
async def auth_phone_changed(payload: PhoneChangedIn, request: Request, db: AsyncSession = Depends(get_db)):
    """Called by the platform auth service BEFORE it changes a person's number (the person proved the new one there): everything keyed
    by the old number moves to the new one, exactly as a self-service change here does. Idempotent: nothing to move, or already moved,
    answers ok. Only the auth service's shared key (FIDELIA_AUTH_HOOK_KEY) opens it; off when the key is not set."""
    key = os.getenv("FIDELIA_AUTH_HOOK_KEY", "")
    given = request.headers.get("x-service-key", "")
    if len(key) < 16 or not hmac.compare_digest(key.encode(), given.encode()):
        raise HTTPException(status_code=403, detail="forbidden")
    old_e164 = phone_or_422(payload.old_phone, "CI")
    new_e164 = phone_or_422(payload.new_phone, "CI")
    # Her points, consent, payments, shops and profile are keyed by her number whether or not she ever had a Fidelia account row, so they
    # all follow. Idempotent: a second call finds nothing under the old key.
    moved = await move_phone_keys(db, old_e164, new_e164)
    if moved:
        db.add(models.AccountNumberChange(old_phone_e164=old_e164, new_phone_e164=new_e164, method="auth", created_at=utcnow()))
    await db.commit()
    return {"ok": True, "moved": moved > 0}


class DecisionIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)


# --- Deleting an account (Google Play's account deletion requirement) --------

_DELETE_STAFF = (
    "Votre numero est lie a un commerce Fidelia. Demandez la suppression depuis Fidelia Pro : "
    "l'equipe Fidelia s'en occupe."
)
_DELETE_LAYAWAY = (
    "Un paiement en plusieurs fois est en cours. Terminez-le ou annulez-le avec le commercant, "
    "puis supprimez votre compte."
)


@router.delete("/account")
async def delete_my_account(db: AsyncSession = Depends(get_db), user=Depends(security.require_role("customer"))):
    """A customer deletes their own account, at once (services/account_delete.py)."""
    phone = user["username"][4:]
    try:
        await account_delete.delete_account(db, phone, frozenset({user["role"]}), utcnow())
    except account_delete.IsShopStaff:
        raise HTTPException(status_code=409, detail=_DELETE_STAFF)
    except account_delete.LayawayInProgress:
        raise HTTPException(status_code=409, detail=_DELETE_LAYAWAY)
    await db.commit()
    await auth_erase.tell_auth(phone)  # auth is the last step: fidelia's data is gone first (queued for retry if auth is down)
    return {"deleted": True}


class DeletionRequestIn(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class DeletionRequestOut(BaseModel):
    id: int
    phone: str
    role: str
    venue_id: int | None
    venue_name: str | None
    reason: str | None
    status: str
    decision_note: str | None
    created_at: datetime
    decided_at: datetime | None


async def _deletion_out(db: AsyncSession, r: models.AccountDeletionRequest) -> DeletionRequestOut:
    venue = await db.get(models.Venue, r.venue_id) if r.venue_id else None
    return DeletionRequestOut(
        id=r.id, phone=r.phone_e164, role=r.role, venue_id=r.venue_id, venue_name=venue.name if venue else None,
        reason=r.reason, status=r.status, decision_note=r.decision_note, created_at=r.created_at, decided_at=r.decided_at,
    )


@router.post("/account/deletion-request", status_code=202)
async def request_account_deletion(
    payload: DeletionRequestIn, db: AsyncSession = Depends(get_db), user=Depends(security.get_current_user)
):
    """Merchants, cashiers and field agents ask; an admin closes or hands over
    the shop, then deletes. One pending request per number: asking again
    returns the same one."""
    phone = user["username"][4:]
    existing = (
        await db.execute(
            select(models.AccountDeletionRequest).where(
                models.AccountDeletionRequest.phone_e164 == phone,
                models.AccountDeletionRequest.status == "pending",
            )
        )
    ).scalars().first()
    if existing is None:
        key = user["username"]
        venue = (await db.execute(select(models.Venue).where(models.Venue.owner_username == key))).scalars().first()
        if venue is None:
            venue = (
                await db.execute(
                    select(models.Venue)
                    .join(models.VenueStaff, models.VenueStaff.venue_id == models.Venue.id)
                    .where(models.VenueStaff.user_key == key, models.VenueStaff.removed_at.is_(None))
                )
            ).scalars().first()
        existing = models.AccountDeletionRequest(
            phone_e164=phone, role=user["role"], venue_id=venue.id if venue else None,
            reason=payload.reason, status="pending", created_at=utcnow(),
        )
        db.add(existing)
        await db.commit()
    return {"id": existing.id, "status": existing.status,
            "message": "Demande recue. L'equipe Fidelia vous contacte et supprime votre compte sous 30 jours."}


@router.get("/admin/deletion-requests", response_model=list[DeletionRequestOut])
async def list_deletion_requests(
    status: str = "pending", db: AsyncSession = Depends(get_db), admin=Depends(security.require_role("admin"))
):
    rows = (
        await db.execute(
            select(models.AccountDeletionRequest)
            .where(models.AccountDeletionRequest.status == status)
            .order_by(models.AccountDeletionRequest.created_at)
        )
    ).scalars().all()
    return [await _deletion_out(db, r) for r in rows]


async def _pending_deletion(db: AsyncSession, request_id: int) -> models.AccountDeletionRequest:
    r = await db.get(models.AccountDeletionRequest, request_id)
    if r is None:
        raise HTTPException(status_code=404, detail="Demande introuvable")
    if r.status != "pending":
        raise HTTPException(status_code=409, detail="Demande deja traitee")
    return r


@router.post("/admin/deletion-requests/{request_id}/done", response_model=DeletionRequestOut)
async def complete_deletion_request(
    request_id: int, payload: DecisionIn, db: AsyncSession = Depends(get_db), admin=Depends(security.require_role("admin"))
):
    """Deletes the account. Refused while it still owns a shop: close the shop
    or give it another owner first. A cashier's place in the shop ends."""
    r = await _pending_deletion(db, request_id)
    if admin["username"] == phone_key(r.phone_e164):
        raise HTTPException(status_code=422, detail="You cannot delete your own account")
    now = utcnow()
    try:
        await account_delete.delete_account(db, r.phone_e164, frozenset({r.role}), now, staff=True, decided_by=admin["username"])
    except account_delete.OwnsShop:
        raise HTTPException(
            status_code=409, detail="Ce numero possede encore un commerce : fermez-le ou changez son proprietaire d'abord."
        )
    except account_delete.LayawayInProgress:
        raise HTTPException(status_code=409, detail=_DELETE_LAYAWAY)
    r.status, r.decision_note, r.decided_by, r.decided_at = "done", payload.note, admin["username"], now
    await db.commit()
    await auth_erase.tell_auth(r.phone_e164)
    return await _deletion_out(db, r)


@router.post("/admin/deletion-requests/{request_id}/reject", response_model=DeletionRequestOut)
async def reject_deletion_request(
    request_id: int, payload: DecisionIn, db: AsyncSession = Depends(get_db), admin=Depends(security.require_role("admin"))
):
    r = await _pending_deletion(db, request_id)
    r.status, r.decision_note, r.decided_by, r.decided_at = "rejected", payload.note, admin["username"], utcnow()
    await db.commit()
    return await _deletion_out(db, r)
