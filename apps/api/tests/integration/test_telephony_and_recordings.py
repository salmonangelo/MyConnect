import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed import DEMO_PASSWORD, seed_demo_data
from app.models.telephony import CallEvent


async def _login(client: AsyncClient, email: str) -> str:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert resp.status_code == 200
    return resp.json()["access_token"]


@pytest.mark.asyncio
async def test_two_number_invariant_and_branch_telephony_denial(
    client: AsyncClient, db_session: AsyncSession
):
    await seed_demo_data(db_session)
    sa_token = await _login(client, "superadmin@myconnect.demo")
    blr_token = await _login(client, "blr.admin@myconnect.demo")
    emp_token = await _login(client, "emp1.blr@myconnect.demo")

    # Branch admin & employee CANNOT read or write telephony config/numbers
    for tok in (blr_token, emp_token):
        assert (
            await client.get("/api/v1/telephony/config", headers={"Authorization": f"Bearer {tok}"})
        ).status_code == 403
        assert (
            await client.put(
                "/api/v1/telephony/numbers",
                headers={"Authorization": f"Bearer {tok}"},
                json={"incoming_phone": "+918040009991", "outgoing_phone": "+918040009992"},
            )
        ).status_code == 403

    # Super admin cannot use identical incoming & outgoing numbers
    same_resp = await client.put(
        "/api/v1/telephony/numbers",
        headers={"Authorization": f"Bearer {sa_token}"},
        json={"incoming_phone": "+918040009991", "outgoing_phone": "+918040009991"},
    )
    assert same_resp.status_code == 422

    # Valid update maintains exactly 2 active numbers
    ok_resp = await client.put(
        "/api/v1/telephony/numbers",
        headers={"Authorization": f"Bearer {sa_token}"},
        json={"incoming_phone": "+918040003000", "outgoing_phone": "+918040004000"},
    )
    assert ok_resp.status_code == 200
    assert len(ok_resp.json()["numbers"]) == 2


@pytest.mark.asyncio
async def test_outgoing_call_webhooks_idempotency_disposition_and_recording_security(
    client: AsyncClient, db_session: AsyncSession
):
    await seed_demo_data(db_session)
    sa_token = await _login(client, "superadmin@myconnect.demo")
    blr_token = await _login(client, "blr.admin@myconnect.demo")
    bom_token = await _login(client, "bom.admin@myconnect.demo")
    emp1_token = await _login(client, "emp1.blr@myconnect.demo")
    emp2_token = await _login(client, "emp2.blr@myconnect.demo")

    # Fetch an assigned lead for emp1.blr
    leads_resp = await client.get(
        "/api/v1/leads", headers={"Authorization": f"Bearer {emp1_token}"}
    )
    assert leads_resp.status_code == 200
    lead_id = leads_resp.json()["items"][0]["id"]

    # Initiate simulated outgoing call
    init_resp = await client.post(
        "/api/v1/calls/initiate",
        headers={"Authorization": f"Bearer {emp1_token}"},
        json={"lead_id": lead_id},
    )
    assert init_resp.status_code == 201, init_resp.text
    call = init_resp.json()
    call_id = call["id"]
    call_sid = call["provider_call_id"]
    assert call["status"] == "ringing"
    assert call["caller_id_e164"] == "+918040002000"

    # Webhook without token rejected
    bad_wh = await client.post(
        "/api/v1/telephony/webhooks/exotel/status",
        json={"CallSid": call_sid, "Status": "in-progress"},
    )
    assert bad_wh.status_code == 401

    # Valid answered webhook
    ts_ans = "2026-12-08T10:00:05Z"
    wh1 = await client.post(
        "/api/v1/telephony/webhooks/exotel/status?token=demo-webhook-token-apex-2026",
        json={"CallSid": call_sid, "Status": "in-progress", "DateUpdated": ts_ans},
    )
    assert wh1.status_code == 200
    assert wh1.json()["call_status"] == "connected"

    # Valid terminal completed webhook
    ts_comp = "2026-12-08T10:01:10Z"
    wh2 = await client.post(
        "/api/v1/telephony/webhooks/exotel/status?token=demo-webhook-token-apex-2026",
        json={
            "CallSid": call_sid,
            "Status": "completed",
            "ConversationDuration": 65,
            "DateUpdated": ts_comp,
        },
    )
    assert wh2.status_code == 200
    assert wh2.json()["call_status"] == "completed"

    # Duplicate webhook replay is idempotent (only 1 completed CallEvent)
    wh2_dup = await client.post(
        "/api/v1/telephony/webhooks/exotel/status?token=demo-webhook-token-apex-2026",
        json={
            "CallSid": call_sid,
            "Status": "completed",
            "ConversationDuration": 65,
            "DateUpdated": ts_comp,
        },
    )
    assert wh2_dup.status_code == 200
    assert wh2_dup.json()["status"] == "duplicate_ignored"

    # Out-of-order delayed ringing webhook does NOT regress completed state
    wh_stale = await client.post(
        "/api/v1/telephony/webhooks/exotel/status?token=demo-webhook-token-apex-2026",
        json={"CallSid": call_sid, "Status": "ringing", "DateUpdated": "2026-12-08T10:01:20Z"},
    )
    assert wh_stale.status_code == 200
    assert wh_stale.json()["status"] == "stale_event_ignored"

    ev_rows = (
        await db_session.execute(select(CallEvent).where(CallEvent.call_id == call_id))
    ).scalars().all()
    assert len(ev_rows) == 3  # in-progress + completed + stale ringing (dup ignored)

    # Another employee CANNOT save disposition on emp1's call
    other_disp = await client.post(
        f"/api/v1/calls/{call_id}/disposition",
        headers={"Authorization": f"Bearer {emp2_token}"},
        json={"disposition": "Interested", "notes": "Hijack attempt"},
    )
    assert other_disp.status_code == 403

    # emp1 saves disposition + inline follow-up
    disp_resp = await client.post(
        f"/api/v1/calls/{call_id}/disposition",
        headers={"Authorization": f"Bearer {emp1_token}"},
        json={
            "disposition": "Interested",
            "notes": "Customer requested pricing sheet",
            "follow_up": {
                "title": "Send pricing sheet",
                "due_at": "2026-12-09T10:00:00Z",
                "notes": "Enterprise tier",
            },
        },
    )
    assert disp_resp.status_code == 200
    assert disp_resp.json()["disposition_status"] == "completed"

    # RECORDING ACCESS SECURITY CHECKS:
    # 1. Employee NEVER accesses recordings (even own call)
    assert (
        await client.post(
            f"/api/v1/recordings/{call_id}/access-url",
            headers={"Authorization": f"Bearer {emp1_token}"},
        )
    ).status_code == 403

    # 2. Unauthorized Branch Admin (BOM) gets 403
    assert (
        await client.post(
            f"/api/v1/recordings/{call_id}/access-url",
            headers={"Authorization": f"Bearer {bom_token}"},
        )
    ).status_code == 403

    # 3. Authorized Branch Admin (BLR) gets short-lived signed stream URL and audio plays
    rec_url_resp = await client.post(
        f"/api/v1/recordings/{call_id}/access-url",
        headers={"Authorization": f"Bearer {blr_token}"},
    )
    assert rec_url_resp.status_code == 200
    stream_url = rec_url_resp.json()["stream_url"]
    stream_resp = await client.get(stream_url)
    assert stream_resp.status_code == 200
    assert stream_resp.headers["content-type"].startswith("audio/")
    assert len(stream_resp.content) > 100

    # 4. Super Admin can also access & view audit log
    sa_rec = await client.post(
        f"/api/v1/recordings/{call_id}/access-url",
        headers={"Authorization": f"Bearer {sa_token}"},
    )
    assert sa_rec.status_code == 200
    audits = await client.get(
        "/api/v1/audit-logs?action=recording.accessed",
        headers={"Authorization": f"Bearer {sa_token}"},
    )
    assert audits.status_code == 200
    assert len(audits.json()) >= 2


@pytest.mark.asyncio
async def test_exotel_incoming_connect_returns_plain_text(
    client: AsyncClient, db_session: AsyncSession
):
    await seed_demo_data(db_session)
    resp = await client.get(
        "/api/v1/telephony/webhooks/exotel/incoming-route",
        params={
            "CallSid": "exo_in_test_001",
            "From": "+919845099887",
            "To": "+918040001000",
            "token": "demo-webhook-token-apex-2026",
        },
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/plain")
    assert resp.text.startswith("+91")
