"""Points are spent once, even when several "redeem" requests arrive at the same moment.

The guard is a row lock, which SQLite does not have, so this only means something on PostgreSQL:

    FIDELIA_TEST_DATABASE_URL=postgresql+asyncpg://user:pass@127.0.0.1:5432/db pytest tests/test_redeem_concurrency.py
"""

import asyncio

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text

from app import models
from app.api.customer import utcnow
from app.db import AsyncSessionLocal, Base, engine
from app.main import app
from app.seed import seed_sample_data
from tests import platform_auth

pytestmark = pytest.mark.skipif(
    engine.dialect.name != "postgresql", reason="row locks need PostgreSQL"
)


@pytest_asyncio.fixture
async def client():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    await seed_sample_data()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    # Each test has its own event loop: do not hand its connections to the next one.
    await engine.dispose()


@pytest.mark.asyncio
async def test_parallel_redeems_cannot_spend_the_same_points_twice(client):
    customer = platform_auth.IDENTITY["client"]
    async with AsyncSessionLocal() as db:
        reward = (
            await db.execute(select(models.LoyaltyReward).where(models.LoyaltyReward.active))
        ).scalars().first()
        # Enough for exactly one reward.
        db.add(
            models.LoyaltyEntry(
                customer_id=customer, venue_id=reward.venue_id, points=reward.cost_points,
                reason="payment", created_at=utcnow(),
            )
        )
        await db.commit()
    headers = {"Authorization": f"Bearer {platform_auth.demo_login('client').json()['access_token']}"}

    # Open the pooled connections first: connecting is slow enough to let the first request
    # finish before the others start, and the race would never happen.
    async def warm():
        async with AsyncSessionLocal() as db:
            await db.execute(text("select pg_sleep(0.2)"))

    await asyncio.gather(*(warm() for _ in range(5)))

    responses = await asyncio.gather(
        *(
            client.post("/api/customer/loyalty/redeem", json={"reward_id": reward.id}, headers=headers)
            for _ in range(5)
        )
    )

    assert sorted(r.status_code for r in responses) == [201] + [409] * 4
    async with AsyncSessionLocal() as db:
        balance = (
            await db.execute(
                select(func.sum(models.LoyaltyEntry.points)).where(
                    models.LoyaltyEntry.customer_id == customer,
                    models.LoyaltyEntry.venue_id == reward.venue_id,
                )
            )
        ).scalar_one()
    assert balance == 0
