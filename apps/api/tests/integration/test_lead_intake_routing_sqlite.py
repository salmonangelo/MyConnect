import asyncio
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.models  # noqa: F401
from app.core.database import get_db
from app.core.errors import ConflictError, ForbiddenError, ValidationDomainError
from app.db.seed import seed_demo_data
from app.main import app
from app.models.auth import EmployeeProfile, Role, User
from app.models.base import Base
from app.models.crm import Lead, LeadActivity
from app.models.operations import Notification
from app.models.organization import Branch, Organization
from app.models.telephony import Call
from app.schemas.crm import LeadAssignRequest, LeadUpdate
from app.schemas.organization import BranchLoadCapUpdate, UserLoadCapUpdate
from app.schemas.telephony import CallInitiateRequest, DispositionCreateRequest
from app.services import crm_service, org_service, routing_service, telephony_service
from app.api.deps import ActorContext


@pytest.fixture
async def sqlite_session_factory(tmp_path: Path):
    db_file = tmp_path / "routing_test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", connect_args={"check_same_thread": False})
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)
    async with factory() as s:
        await seed_demo_data(s)
    routing_service.clear_public_rate_limits()
    try:
        yield factory
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_public_enquiry_validation_safeguards_and_duplicate(sqlite_session_factory):
    async def _override_db():
        async with sqlite_session_factory() as s:
            yield s

    app.dependency_overrides[get_db] = _override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. Under-age (<18) -> 422
            r_age = await client.post(
                "/api/v1/public/enquiries",
                json={
                    "organization_slug": "slam-fitness",
                    "name": "Young Person",
                    "phone": "+919000999001",
                    "age": 16,
                    "goal": "Weight Loss",
                    "location": "600010",
                    "consent": True,
                },
            )
            assert r_age.status_code == 422

            # 2. No consent -> 422
            r_consent = await client.post(
                "/api/v1/public/enquiries",
                json={
                    "organization_slug": "slam-fitness",
                    "name": "No Consent",
                    "phone": "+919000999002",
                    "age": 24,
                    "goal": "Weight Loss",
                    "location": "600010",
                    "consent": False,
                },
            )
            assert r_consent.status_code == 422

            # 3. Honeypot triggered -> 422
            r_hp = await client.post(
                "/api/v1/public/enquiries",
                json={
                    "organization_slug": "slam-fitness",
                    "name": "Bot User",
                    "phone": "+919000999003",
                    "age": 24,
                    "goal": "Weight Loss",
                    "location": "600010",
                    "consent": True,
                    "website_hp": "http://spam.invalid",
                },
            )
            assert r_hp.status_code == 422

            # 4. Valid enquiry -> 201 generic response (nearest branch Kilpauk)
            r_ok = await client.post(
                "/api/v1/public/enquiries",
                json={
                    "organization_slug": "slam-fitness",
                    "name": "Meera Test",
                    "phone": "+919000999004",
                    "age": 27,
                    "goal": "Functional Training",
                    "location": "600010",
                    "consent": True,
                },
            )
            assert r_ok.status_code == 201
            body = r_ok.json()
            assert body["status"] == "received"
            assert "assigned_to" not in body

            # 5. Duplicate open lead phone -> generic 201, attaches activity, no duplicate lead
            r_dup = await client.post(
                "/api/v1/public/enquiries",
                json={
                    "organization_slug": "slam-fitness",
                    "name": "Meera Test",
                    "phone": "+919000999004",
                    "age": 27,
                    "goal": "Fitness Bootcamp",
                    "location": "600010",
                    "consent": True,
                },
            )
            assert r_dup.status_code == 201
            assert r_dup.json()["reference_id"] == body["reference_id"]

            # 6. Unknown location -> routes to default queue branch (KLP) as queued_unmatched
            r_unk = await client.post(
                "/api/v1/public/enquiries",
                json={
                    "organization_slug": "slam-fitness",
                    "name": "Unknown Loc",
                    "phone": "+919000999005",
                    "age": 29,
                    "goal": "Weight Gain",
                    "location": "Mars Colony",
                    "consent": True,
                },
            )
            assert r_unk.status_code == 201
            unk_id = r_unk.json()["reference_id"]

            # 7. Rate limit / spam flood (>10 from same IP) -> 429
            got_429 = False
            for i in range(12):
                r_flood = await client.post(
                    "/api/v1/public/enquiries",
                    json={
                        "organization_slug": "slam-fitness",
                        "name": f"Flood {i}",
                        "phone": f"+9190009991{i:02d}",
                        "age": 25,
                        "goal": "Weight Loss",
                        "location": "600010",
                        "consent": True,
                    },
                )
                if r_flood.status_code == 429:
                    got_429 = True
                    break
            assert got_429

        async with sqlite_session_factory() as s:
            unk_lead = (await s.execute(select(Lead).where(Lead.id == unk_id))).scalar_one()
            assert unk_lead.assignment_status == "queued_unmatched"
            assert unk_lead.assigned_to_user_id is None
            dup_acts = (
                await s.execute(
                    select(LeadActivity).where(
                        LeadActivity.lead_id == body["reference_id"],
                        LeadActivity.activity_type == "returning_enquiry",
                    )
                )
            ).scalars().all()
            assert len(dup_acts) == 1
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_equidistant_tiebreak_cap_simultaneous_and_auto_drain(sqlite_session_factory):
    async with sqlite_session_factory() as s:
        org = (await s.execute(select(Organization).where(Organization.slug == "slam-fitness"))).scalar_one()
        klp = (await s.execute(select(Branch).where(Branch.code == "KLP"))).scalar_one()
        anr = (await s.execute(select(Branch).where(Branch.code == "ANR"))).scalar_one()
        # Make ANR and KLP equidistant from 600010 (13.0827, 80.2425) -> ANR sorts before KLP alphabetically
        anr.latitude = klp.latitude
        anr.longitude = klp.longitude
        await s.commit()

        chosen, _, _, unmatched = await routing_service.select_nearest_branch(s, org.id, "600010")
        assert not unmatched
        assert chosen.code == "ANR"

        # Set ANR default cap to 1 and clear existing ANR open leads & pending follow-ups
        anr.default_caller_load_cap = 1
        anr_leads = (await s.execute(select(Lead).where(Lead.branch_id == anr.id))).scalars().all()
        for l in anr_leads:
            l.status = "Joined"
        from app.models.operations import FollowUp

        anr_fus = (await s.execute(select(FollowUp).where(FollowUp.branch_id == anr.id))).scalars().all()
        for fu in anr_fus:
            fu.status = "Completed"
        anr_emps = (
            await s.execute(
                select(EmployeeProfile)
                .join(User, EmployeeProfile.user_id == User.id)
                .join(Role, User.role_id == Role.id)
                .where(EmployeeProfile.branch_id == anr.id, Role.name == "employee")
            )
        ).scalars().all()
        for idx_emp, emp in enumerate(anr_emps):
            if idx_emp > 0:
                emp.is_on_leave = True
        await s.commit()

    # Fire 2 enquiries simultaneously -> 1 assigned, 1 queued_at_cap (never exceeds cap of 1)
    async def _submit(idx: int):
        async with sqlite_session_factory() as s:
            from app.schemas.crm import PublicEnquiryRequest

            req = PublicEnquiryRequest(
                organization_slug="slam-fitness",
                name=f"Concurrent {idx}",
                phone=f"+91900088800{idx}",
                age=25,
                goal="Body Transformation",
                location="600010",
                consent=True,
            )
            return await routing_service.intake_public_enquiry(s, req, client_ip=f"10.0.0.{idx+1}")

    res1, res2 = await asyncio.gather(_submit(1), _submit(2))
    async with sqlite_session_factory() as s:
        l1 = (await s.execute(select(Lead).where(Lead.id == res1.reference_id))).scalar_one()
        l2 = (await s.execute(select(Lead).where(Lead.id == res2.reference_id))).scalar_one()
        statuses = sorted([l1.assignment_status, l2.assignment_status])
        assert statuses == ["assigned", "queued_at_cap"]

        # Manager increases ANR cap -> queued_at_cap lead automatically drains!
        super_admin = (
            await s.execute(select(User).where(User.email == "headoffice@slamfit.example"))
        ).scalar_one()
        actor = ActorContext(
            user_id=super_admin.id,
            organization_id=org.id,
            branch_id=None,
            role="super_admin",
            permissions=frozenset({"users:manage"}),
            team_ids=(),
            recording_access_authorized=True,
            session_id="",
            ip_address="127.0.0.1",
        )
        await org_service.update_branch_load_cap(
            s, actor, anr.id, BranchLoadCapUpdate(default_caller_load_cap=5, reason="Increase capacity")
        )
        await s.refresh(l1)
        await s.refresh(l2)
        assert l1.assignment_status == "assigned"
        assert l2.assignment_status == "assigned"


@pytest.mark.asyncio
async def test_cross_branch_override_and_pending_disposition_block(sqlite_session_factory):
    async with sqlite_session_factory() as s:
        org = (await s.execute(select(Organization).where(Organization.slug == "slam-fitness"))).scalar_one()
        anr = (await s.execute(select(Branch).where(Branch.code == "ANR"))).scalar_one()
        klp = (await s.execute(select(Branch).where(Branch.code == "KLP"))).scalar_one()

        klp_mgr = (await s.execute(select(User).where(User.email == "kilpauk.manager@slamfit.example"))).scalar_one()
        klp_emp = (await s.execute(select(User).where(User.email == "nithya.klp@slamfit.example"))).scalar_one()
        klp_emp2 = (await s.execute(select(User).where(User.email == "aravind.klp@slamfit.example"))).scalar_one()
        anr_emp = (await s.execute(select(User).where(User.email == "vignesh.anr@slamfit.example"))).scalar_one()

        klp_lead = (
            await s.execute(
                select(Lead).where(Lead.branch_id == klp.id, Lead.assigned_to_user_id == klp_emp.id).limit(1)
            )
        ).scalar_one()
        anr_lead = (
            await s.execute(select(Lead).where(Lead.branch_id == anr.id).limit(1))
        ).scalar_one()

        mgr_actor = ActorContext(
            user_id=klp_mgr.id,
            organization_id=org.id,
            branch_id=klp.id,
            role="branch_admin",
            permissions=frozenset({"leads:assign", "leads:read"}),
            team_ids=(),
            recording_access_authorized=True,
            session_id="",
            ip_address="127.0.0.1",
        )

        # Cross-branch override blocked
        with pytest.raises(Exception):
            await crm_service.assign_leads(
                s,
                mgr_actor,
                LeadAssignRequest(lead_ids=[anr_lead.id], assigned_to_user_id=klp_emp.id, reason="Cross branch"),
            )

        # Override without reason blocked
        with pytest.raises(ValidationDomainError):
            await crm_service.assign_leads(
                s,
                mgr_actor,
                LeadAssignRequest(lead_ids=[klp_lead.id], assigned_to_user_id=klp_emp2.id),
            )

        # Pending disposition blocks starting a new outgoing call
        pending_call = Call(
            organization_id=org.id,
            branch_id=klp.id,
            lead_id=klp_lead.id,
            customer_id=klp_lead.customer_id,
            employee_user_id=klp_emp.id,
            telephony_number_id=(
                await s.execute(select(Call.telephony_number_id).limit(1))
            ).scalar_one(),
            direction="outgoing",
            provider="simulator",
            from_e164="+919000000101",
            to_e164="+919000110000",
            caller_id_e164="+914400002000",
            status="completed",
            duration_seconds=45,
            disposition_required=True,
            disposition_status="pending",
        )
        s.add(pending_call)
        await s.commit()

        emp_actor = ActorContext(
            user_id=klp_emp.id,
            organization_id=org.id,
            branch_id=klp.id,
            role="employee",
            permissions=frozenset({"calls:initiate", "leads:read", "dispositions:write"}),
            team_ids=(),
            recording_access_authorized=False,
            session_id="",
            ip_address="127.0.0.1",
        )
        with pytest.raises(ConflictError):
            await telephony_service.initiate_outgoing_call(s, emp_actor, CallInitiateRequest(lead_id=klp_lead.id))

        # Submit disposition with CSAT 5 + summary -> unblocks calling
        await telephony_service.submit_disposition(
            s,
            emp_actor,
            pending_call.id,
            DispositionCreateRequest(
                disposition="Interested",
                satisfaction_score=5,
                summary="Booked functional training trial for Saturday morning.",
            ),
        )
        res_call = await telephony_service.initiate_outgoing_call(
            s, emp_actor, CallInitiateRequest(lead_id=klp_lead.id)
        )
        assert res_call.status in ("queued", "ringing")
