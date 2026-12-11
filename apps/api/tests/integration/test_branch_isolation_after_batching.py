from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.models  # noqa: F401
from app.core.database import get_db
from app.db.seed import SEED_PASSWORD, seed_demo_data
from app.main import app
from app.models.auth import User
from app.models.base import Base
from app.models.crm import Customer, Lead
from app.models.operations import FollowUp
from app.models.organization import Branch, Organization
from app.models.telephony import Call, TelephonyNumber


@pytest.fixture
async def seeded_client(tmp_path: Path):
    db_file = tmp_path / "isolation_test.db"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_file}", connect_args={"check_same_thread": False}
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)
    async with factory() as s:
        await seed_demo_data(s)

    async def _override_db():
        async with factory() as s:
            yield s

    app.dependency_overrides[get_db] = _override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            yield ac, factory
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.asyncio
async def test_branch_a_manager_cannot_see_branch_b_records_after_n_plus_1_rewrite(seeded_client):
    client, factory = seeded_client

    # Verify Branch B (ANR) has seeded leads, calls, follow-ups, and users, while we sign in as Branch A (KLP)
    async with factory() as s:
        klp = (await s.execute(select(Branch).where(Branch.code == "KLP"))).scalar_one()
        anr = (await s.execute(select(Branch).where(Branch.code == "ANR"))).scalar_one()
        anr_leads = (await s.execute(select(Lead.id).where(Lead.branch_id == anr.id))).scalars().all()
        anr_calls = (await s.execute(select(Call.id).where(Call.branch_id == anr.id))).scalars().all()
        anr_followups = (await s.execute(select(FollowUp.id).where(FollowUp.branch_id == anr.id))).scalars().all()
        anr_users = (await s.execute(select(User.id).where(User.branch_id == anr.id))).scalars().all()
        assert anr_leads and anr_calls and anr_followups and anr_users

    login_resp = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "kilpauk.manager@slamfit.example",
            "password": SEED_PASSWORD,
            "organization_slug": "slam-fitness",
        },
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Leads (even if requesting branch_id=ANR explicitly)
    leads_resp = await client.get(f"/api/v1/leads?page_size=200&branch_id={anr.id}", headers=headers)
    assert leads_resp.status_code == 200
    lead_items = leads_resp.json()["items"]
    assert lead_items
    assert all(item["branch_id"] == klp.id for item in lead_items)
    assert not ({item["id"] for item in lead_items} & set(anr_leads))

    # 2. Calls
    calls_resp = await client.get(f"/api/v1/calls?page_size=100&branch_id={anr.id}", headers=headers)
    assert calls_resp.status_code == 200
    call_items = calls_resp.json()["items"]
    assert call_items
    assert all(item["branch_id"] == klp.id for item in call_items)
    assert not ({item["id"] for item in call_items} & set(anr_calls))

    # 3. Follow-ups
    fu_resp = await client.get(f"/api/v1/follow-ups?branch_id={anr.id}", headers=headers)
    assert fu_resp.status_code == 200
    fu_items = fu_resp.json()
    assert fu_items
    assert all(item["branch_id"] == klp.id for item in fu_items)
    assert not ({item["id"] for item in fu_items} & set(anr_followups))

    # 4. Users
    users_resp = await client.get(f"/api/v1/users?branch_id={anr.id}", headers=headers)
    assert users_resp.status_code == 200
    user_items = users_resp.json()
    assert user_items
    assert all(item["branch_id"] == klp.id for item in user_items)
    assert not ({item["id"] for item in user_items} & set(anr_users))
