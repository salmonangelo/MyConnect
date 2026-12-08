from datetime import timedelta
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext
from app.db.seed import DEMO_PASSWORD, seed_demo_data
from app.models.base import utc_now
from app.services.followup_service import process_due_and_overdue_followups
from app.services.realtime_service import compute_authorized_channels, org_channel, branch_channel, user_channel


async def _login(client: AsyncClient, email: str) -> str:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert resp.status_code == 200
    return resp.json()["access_token"]


@pytest.mark.asyncio
async def test_followup_reminders_analytics_reconciliation_and_csv_export(
    client: AsyncClient, db_session: AsyncSession
):
    await seed_demo_data(db_session)
    sa_token = await _login(client, "superadmin@myconnect.demo")
    blr_token = await _login(client, "blr.admin@myconnect.demo")
    emp_token = await _login(client, "emp1.blr@myconnect.demo")

    # Fetch an employee lead and schedule a follow-up that is already past due
    leads_resp = await client.get("/api/v1/leads", headers={"Authorization": f"Bearer {emp_token}"})
    lead_id = leads_resp.json()["items"][0]["id"]

    fu_resp = await client.post(
        "/api/v1/follow-ups",
        headers={"Authorization": f"Bearer {emp_token}"},
        json={
            "lead_id": lead_id,
            "title": "=CMD|'/C calc'!A0 Callback",
            "due_at": (utc_now() - timedelta(minutes=2)).isoformat(),
        },
    )
    assert fu_resp.status_code == 201
    fu_id = fu_resp.json()["id"]

    # Complete the follow-up
    comp = await client.post(
        f"/api/v1/follow-ups/{fu_id}/complete",
        headers={"Authorization": f"Bearer {emp_token}"},
    )
    assert comp.status_code == 200
    assert comp.json()["status"] == "Completed"

    # Run periodic reminder processor on seeded pending follow-ups
    stats = await process_due_and_overdue_followups(db_session)
    assert "reminders_sent" in stats

    # Analytics scope reconciliation: Super Admin > Branch Admin > Employee
    sa_an = (
        await client.get("/api/v1/analytics/summary", headers={"Authorization": f"Bearer {sa_token}"})
    ).json()
    blr_an = (
        await client.get("/api/v1/analytics/summary", headers={"Authorization": f"Bearer {blr_token}"})
    ).json()
    emp_an = (
        await client.get("/api/v1/analytics/summary", headers={"Authorization": f"Bearer {emp_token}"})
    ).json()

    assert sa_an["total_branches"] == 3
    assert sa_an["total_leads"] >= 108
    assert blr_an["total_branches"] == 1
    assert sa_an["total_leads"] > blr_an["total_leads"] > emp_an["total_leads"]
    assert sa_an["total_calls"] >= blr_an["total_calls"] >= emp_an["total_calls"]

    # CSV export works for Admin and blocks Employee
    assert (
        await client.get("/api/v1/analytics/export", headers={"Authorization": f"Bearer {emp_token}"})
    ).status_code == 403
    export_resp = await client.get(
        "/api/v1/analytics/export", headers={"Authorization": f"Bearer {sa_token}"}
    )
    assert export_resp.status_code == 200
    assert "text/csv" in export_resp.headers["content-type"]
    assert "Employee" in export_resp.text


def test_websocket_channel_authorization_scoping():
    emp_ctx = ActorContext(
        user_id="u-emp",
        organization_id="org-1",
        branch_id="br-1",
        role="employee",
        permissions=frozenset(),
        team_ids=("t-1",),
        recording_access_authorized=False,
        session_id="s-1",
        ip_address=None,
    )
    emp_channels = compute_authorized_channels(emp_ctx)
    assert user_channel("org-1", "u-emp") in emp_channels
    assert org_channel("org-1") not in emp_channels
    assert branch_channel("org-1", "br-1") not in emp_channels

    ba_ctx = ActorContext(
        user_id="u-ba",
        organization_id="org-1",
        branch_id="br-1",
        role="branch_admin",
        permissions=frozenset(),
        team_ids=(),
        recording_access_authorized=True,
        session_id="s-2",
        ip_address=None,
    )
    ba_channels = compute_authorized_channels(ba_ctx)
    assert branch_channel("org-1", "br-1") in ba_channels
    assert org_channel("org-1") not in ba_channels
