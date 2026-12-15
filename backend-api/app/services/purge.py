"""Deletes monitoring rows that no longer serve any purpose.

* `client_events` older than `CLIENT_EVENTS_RETENTION_DAYS` (default 90).
* `usage_events` older than `USAGE_EVENTS_RETENTION_DAYS` (default 400: the
  pilot compares retention at 30/60/90 days and a full year of seasons).
"""

import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete

from .. import models
from ..db import AsyncSessionLocal


def client_events_retention() -> timedelta:
    return timedelta(days=int(os.getenv("CLIENT_EVENTS_RETENTION_DAYS", "90")))


def usage_events_retention() -> timedelta:
    return timedelta(days=int(os.getenv("USAGE_EVENTS_RETENTION_DAYS", "400")))


async def purge_expired(now: datetime | None = None) -> dict[str, int]:
    """Returns how many rows each table lost."""
    now = now or datetime.now(timezone.utc).replace(tzinfo=None)
    async with AsyncSessionLocal() as session:
        events = await session.execute(
            delete(models.ClientEvent).where(models.ClientEvent.received_at < now - client_events_retention())
        )
        usage = await session.execute(
            delete(models.UsageEvent).where(models.UsageEvent.received_at < now - usage_events_retention())
        )
        await session.commit()
        return {"client_events": events.rowcount, "usage_events": usage.rowcount}


def purge_expired_sync() -> dict[str, int]:
    import asyncio

    return asyncio.run(purge_expired())
