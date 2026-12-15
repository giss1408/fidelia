"""Old error reports and usage events are deleted; recent ones stay."""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app import models
from app.db import AsyncSessionLocal, Base, engine
from app.services.purge import purge_expired


@pytest.mark.asyncio
async def test_purge_keeps_what_is_still_useful():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    now = datetime(2026, 10, 2, 12, 0)

    async with AsyncSessionLocal() as db:
        def event(age):
            return models.ClientEvent(
                app="user", app_version="0.1.0+1", platform="android", kind="error",
                fingerprint="f", message="m", count=1, occurred_at=now - age, received_at=now - age,
            )

        def usage(age):
            return models.UsageEvent(
                app="user", app_version="0.1.0+1", platform="android", name="app_open", install_id="i" * 16,
                occurred_at=now - age, received_at=now - age,
            )

        db.add_all([event(timedelta(days=10)), event(timedelta(days=100)), usage(timedelta(days=10)), usage(timedelta(days=500))])
        await db.commit()

    assert await purge_expired(now) == {"client_events": 1, "usage_events": 1}

    async with AsyncSessionLocal() as db:
        events = (await db.execute(select(models.ClientEvent))).scalars().all()
        used = (await db.execute(select(models.UsageEvent))).scalars().all()
    assert len(events) == 1 and len(used) == 1


@pytest.mark.asyncio
async def test_retention_is_configurable(monkeypatch):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    now = datetime(2026, 10, 2, 12, 0)
    async with AsyncSessionLocal() as db:
        db.add(models.ClientEvent(
            app="web", app_version="0.0.0", platform="web", kind="error", fingerprint="f",
            message="m", count=1, occurred_at=now - timedelta(days=10), received_at=now - timedelta(days=10),
        ))
        await db.commit()
    monkeypatch.setenv("CLIENT_EVENTS_RETENTION_DAYS", "7")
    assert (await purge_expired(now))["client_events"] == 1
