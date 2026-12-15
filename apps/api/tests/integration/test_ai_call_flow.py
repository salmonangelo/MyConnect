import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.seed import SEED_PASSWORD, seed_demo_data
from app.models.crm import Lead, LeadActivity
from app.models.operations import AuditLog
from app.models.telephony import Call, CallDisposition, CallRecording


async def _login_user(client: AsyncClient, email: str) -> tuple[str, dict]:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": SEED_PASSWORD},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    return body["access_token"], body["user"]


async def _login(client: AsyncClient, email: str) -> str:
    token, _ = await _login_user(client, email)
    return token


@pytest.mark.asyncio
async def test_ai_call_end_to_end_recording_rbac_and_manual_flow(
    client: AsyncClient, db_session: AsyncSession
):
    await seed_demo_data(db_session)

    sa_token = await _login(client, "headoffice@slamfit.example")
    klp_admin_token = await _login(client, "kilpauk.manager@slamfit.example")
    anr_admin_token = await _login(client, "annanagar.manager@slamfit.example")
    emp_token, emp_user = await _login_user(client, "aravind.klp@slamfit.example")

    # 1. Create a fresh lead assigned to aravind in Kilpauk
    emp_user_id = emp_user["id"]
    klp_branch_id = emp_user["branch_id"]

    create_resp = await client.post(
        "/api/v1/leads",
        headers={"Authorization": f"Bearer {klp_admin_token}"},
        json={
            "full_name": "Meena Sundaram",
            "phone": "+919840112233",
            "branch_id": klp_branch_id,
            "assigned_to_user_id": emp_user_id,
            "priority": "high",
            "notes": "Weight Loss enquiry",
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    lead_id = create_resp.json()["id"]

    # 2. Cross-branch isolation: Anna Nagar admin cannot trigger AI call for Kilpauk lead
    cross_resp = await client.post(
        f"/api/v1/leads/{lead_id}/ai-call",
        headers={"Authorization": f"Bearer {anr_admin_token}"},
    )
    assert cross_resp.status_code == 404

    # 3. Employee triggers AI call -> auto-completes via simulator, creates disposition + 440Hz recording
    ai_resp = await client.post(
        f"/api/v1/leads/{lead_id}/ai-call",
        headers={"Authorization": f"Bearer {emp_token}"},
    )
    assert ai_resp.status_code == 200, ai_resp.text
    ai_data = ai_resp.json()
    assert ai_data["status"] == "initiated"
    call_id = ai_data["call_id"]
    assert ai_data["call_status"] == "completed"
    assert ai_data["disposition_status"] == "completed"
    assert ai_data["recording_saved"] is True
    assert ai_data["extracted"]["interest_level"] == 4

    # 4. Verify Call, Disposition, Recording, Lead update, Timeline & Audit Log in DB
    call_row = (await db_session.execute(select(Call).where(Call.id == call_id))).scalar_one()
    assert call_row.is_ai_call is True
    assert call_row.recording_url
    assert "Satisfaction: 4" in (call_row.ai_transcript or "")
    assert call_row.disposition_required is False
    assert call_row.disposition_status == "completed"

    disp_row = (
        await db_session.execute(select(CallDisposition).where(CallDisposition.call_id == call_id))
    ).scalar_one()
    assert disp_row.is_ai_auto_filled is True
    assert disp_row.satisfaction_score == 4
    assert disp_row.disposition == "Interested"
    assert disp_row.followup_at is not None

    rec_row = (
        await db_session.execute(select(CallRecording).where(CallRecording.call_id == call_id))
    ).scalar_one()
    assert rec_row.availability_status == "available"
    assert rec_row.file_size_bytes > 100

    lead_row = (await db_session.execute(select(Lead).where(Lead.id == lead_id))).scalar_one()
    assert lead_row.status == "Interested"

    act_rows = (
        await db_session.execute(
            select(LeadActivity).where(
                LeadActivity.lead_id == lead_id,
                LeadActivity.activity_type == "ai_call_completed",
            )
        )
    ).scalars().all()
    assert len(act_rows) == 1
    assert "AI call completed — disposition auto-filled" in act_rows[0].summary

    audit_rows = (
        await db_session.execute(
            select(AuditLog).where(
                AuditLog.resource_id == call_id,
                AuditLog.action == "call.ai_completed",
            )
        )
    ).scalars().all()
    assert len(audit_rows) == 1

    # 5. Recording RBAC + API serialization check
    emp_call_detail = await client.get(
        f"/api/v1/calls/{call_id}", headers={"Authorization": f"Bearer {emp_token}"}
    )
    assert emp_call_detail.status_code == 200
    assert emp_call_detail.json()["is_ai_call"] is True
    assert emp_call_detail.json()["recording_url"] is None  # Redacted for employees

    emp_rec_resp = await client.post(
        f"/api/v1/recordings/{call_id}/access-url",
        headers={"Authorization": f"Bearer {emp_token}"},
    )
    assert emp_rec_resp.status_code == 403

    klp_rec_resp = await client.post(
        f"/api/v1/recordings/{call_id}/access-url",
        headers={"Authorization": f"Bearer {klp_admin_token}"},
    )
    assert klp_rec_resp.status_code == 200
    stream_resp = await client.get(klp_rec_resp.json()["stream_url"])
    assert stream_resp.status_code == 200
    assert stream_resp.headers["content-type"].startswith("audio/")
    assert stream_resp.content[:4] == b"RIFF"

    # 6. Employee reviewing/editing auto-filled disposition via existing endpoint works
    review_resp = await client.post(
        f"/api/v1/calls/{call_id}/disposition",
        headers={"Authorization": f"Bearer {emp_token}"},
        json={
            "disposition": "Interested",
            "satisfaction_score": 5,
            "summary": "Confirmed Weight Loss morning batch",
            "notes": "Verified by consultant after AI call",
        },
    )
    assert review_resp.status_code == 200
    assert review_resp.json()["disposition"]["satisfaction_score"] == 5

    # 7. Manual call flow still works + 409 DISPOSITION_PENDING blocks subsequent AI call
    manual_init = await client.post(
        "/api/v1/calls/initiate",
        headers={"Authorization": f"Bearer {emp_token}"},
        json={"lead_id": lead_id},
    )
    assert manual_init.status_code == 201
    manual_call_id = manual_init.json()["id"]

    sim_done = await client.post(
        f"/api/v1/calls/{manual_call_id}/simulate-event",
        headers={"Authorization": f"Bearer {emp_token}"},
        json={"status": "completed", "duration_seconds": 45},
    )
    assert sim_done.status_code == 200
    assert sim_done.json()["disposition_status"] == "pending"

    blocked_ai = await client.post(
        f"/api/v1/leads/{lead_id}/ai-call",
        headers={"Authorization": f"Bearer {emp_token}"},
    )
    assert blocked_ai.status_code == 409
    assert blocked_ai.json()["code"] == "DISPOSITION_PENDING"

    manual_disp = await client.post(
        f"/api/v1/calls/{manual_call_id}/disposition",
        headers={"Authorization": f"Bearer {emp_token}"},
        json={"disposition": "Interested", "satisfaction_score": 4, "notes": "Manual follow-up"},
    )
    assert manual_disp.status_code == 200
    assert manual_disp.json()["disposition_status"] == "completed"

    # Duplicate manual disposition still rejected with 409
    dup_manual_disp = await client.post(
        f"/api/v1/calls/{manual_call_id}/disposition",
        headers={"Authorization": f"Bearer {emp_token}"},
        json={"disposition": "Interested", "notes": "Duplicate"},
    )
    assert dup_manual_disp.status_code == 409

    # 8. Analytics oversight (Super Admin + Branch Admin)
    sa_analytics = await client.get(
        "/api/v1/analytics/summary", headers={"Authorization": f"Bearer {sa_token}"}
    )
    assert sa_analytics.status_code == 200
    sa_json = sa_analytics.json()
    assert sa_json["ai_calls_total"] >= 1
    assert sa_json["ai_calls_today"] >= 1
    assert sa_json["ai_auto_fill_success_rate_pct"] >= 100.0


@pytest.mark.asyncio
async def test_exotel_voice_ai_disabled_error_and_dev_fallback(
    client: AsyncClient, db_session: AsyncSession, monkeypatch
):
    await seed_demo_data(db_session)
    klp_admin_token = await _login(client, "kilpauk.manager@slamfit.example")
    leads = await client.get("/api/v1/leads", headers={"Authorization": f"Bearer {klp_admin_token}"})
    lead_id = leads.json()["items"][0]["id"]

    monkeypatch.setenv("TELEPHONY_PROVIDER", "exotel")
    monkeypatch.setenv("EXOTEL_VOICE_AI_ENABLED", "false")
    monkeypatch.setenv("ALLOW_SIMULATED_TELEPHONY", "false")
    get_settings.cache_clear()
    try:
        err_resp = await client.post(
            f"/api/v1/leads/{lead_id}/ai-call",
            headers={"Authorization": f"Bearer {klp_admin_token}"},
        )
        assert err_resp.status_code == 422
        assert "Exotel Connect Voice AI is not enabled" in err_resp.json()["detail"]

        monkeypatch.setenv("ALLOW_SIMULATED_TELEPHONY", "true")
        get_settings.cache_clear()
        fb_resp = await client.post(
            f"/api/v1/leads/{lead_id}/ai-call",
            headers={"Authorization": f"Bearer {klp_admin_token}"},
        )
        assert fb_resp.status_code == 200
        assert fb_resp.json()["fallback_used"] is True
        assert fb_resp.json()["provider"] == "simulator"
    finally:
        monkeypatch.delenv("TELEPHONY_PROVIDER", raising=False)
        monkeypatch.delenv("EXOTEL_VOICE_AI_ENABLED", raising=False)
        monkeypatch.delenv("ALLOW_SIMULATED_TELEPHONY", raising=False)
        get_settings.cache_clear()
