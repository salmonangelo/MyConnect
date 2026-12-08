from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed import DEMO_PASSWORD, seed_demo_data
from app.integrations.telephony.base import OutgoingCallRequest
from app.integrations.telephony.exotel import ExotelProvider
from app.models.base import utc_now
from app.services.realtime_service import ws_manager


async def _login(client: AsyncClient, email: str) -> dict:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert resp.status_code == 200
    return resp.json()


@pytest.mark.asyncio
async def test_org_team_crm_followup_notifications_and_analytics_edges(
    client: AsyncClient, db_session: AsyncSession
):
    await seed_demo_data(db_session)
    sa = await _login(client, "superadmin@myconnect.demo")
    blr = await _login(client, "blr.admin@myconnect.demo")
    tl = await _login(client, "blr.tl@myconnect.demo")
    emp = await _login(client, "emp1.blr@myconnect.demo")

    sa_h = {"Authorization": f"Bearer {sa['access_token']}"}
    blr_h = {"Authorization": f"Bearer {blr['access_token']}"}
    tl_h = {"Authorization": f"Bearer {tl['access_token']}"}
    emp_h = {"Authorization": f"Bearer {emp['access_token']}"}

    # Org read & branch create/update
    org_resp = await client.get("/api/v1/organization", headers=sa_h)
    assert org_resp.status_code == 200
    assert org_resp.json()["slug"] == "apex-enterprise"

    new_br = await client.post(
        "/api/v1/branches",
        headers=sa_h,
        json={"name": "Chennai South", "code": "MAA", "city": "Chennai"},
    )
    assert new_br.status_code == 201
    br_id = new_br.json()["id"]
    upd_br = await client.patch(
        f"/api/v1/branches/{br_id}",
        headers=sa_h,
        json={"city": "Chennai Metro"},
    )
    assert upd_br.status_code == 200
    assert upd_br.json()["city"] == "Chennai Metro"

    # Team create, update, add member
    blr_branches = (await client.get("/api/v1/branches", headers=blr_h)).json()
    blr_branch_id = blr_branches[0]["id"]
    new_team = await client.post(
        "/api/v1/teams",
        headers=blr_h,
        json={"name": "BLR Beta Pod", "leader_user_id": tl["user"]["id"]},
    )
    assert new_team.status_code == 201
    team_id = new_team.json()["id"]
    assert (
        await client.patch(
            f"/api/v1/teams/{team_id}",
            headers=blr_h,
            json={"name": "BLR Beta Pod v2"},
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/api/v1/teams/{team_id}/members",
            headers=blr_h,
            json={"user_id": emp["user"]["id"]},
        )
    ).status_code == 200
    assert len((await client.get("/api/v1/teams", headers=tl_h)).json()) >= 1

    # Extension update & recording auth boundary
    ext_upd = await client.patch(
        f"/api/v1/employees/{emp['user']['id']}/extension",
        headers=blr_h,
        json={"extension": "EXT-777", "phone": "+919845000777"},
    )
    assert ext_upd.status_code == 200
    assert ext_upd.json()["extension"] == "EXT-777"

    # Non-super-admin cannot inspect audit logs
    assert (await client.get("/api/v1/audit-logs", headers=blr_h)).status_code == 403
    assert (await client.get("/api/v1/audit-logs", headers=emp_h)).status_code == 403

    # Customers list, lead update, and employee reassign denial
    custs = await client.get("/api/v1/customers?search=Aarav", headers=blr_h)
    assert custs.status_code == 200
    emp_leads = (await client.get("/api/v1/leads", headers=emp_h)).json()["items"]
    lead_id = emp_leads[0]["id"]
    assert (
        await client.patch(
            f"/api/v1/leads/{lead_id}",
            headers=emp_h,
            json={"status": "Contacted", "notes": "Spoke briefly"},
        )
    ).status_code == 200
    assert (
        await client.patch(
            f"/api/v1/leads/{lead_id}",
            headers=emp_h,
            json={"assigned_to_user_id": tl["user"]["id"]},
        )
    ).status_code == 403

    # Telephony health check + config update + simulated incoming + call list/detail
    hc = await client.post("/api/v1/telephony/health-check", headers=sa_h)
    assert hc.status_code == 200
    assert hc.json()["healthy"] is True

    # Sticky incoming routing to emp1.blr's assigned lead customer -> 200 for emp_h
    emp_cust_phone = emp_leads[0]["customer_phone_e164"]
    sim_in = await client.post(
        "/api/v1/telephony/webhooks/simulator/incoming",
        headers=emp_h,
        json={"caller_phone": emp_cust_phone},
    )
    assert sim_in.status_code == 200
    in_call_id = sim_in.json()["id"]
    assert (await client.get(f"/api/v1/calls/{in_call_id}", headers=emp_h)).status_code == 200
    assert (await client.get("/api/v1/calls?direction=incoming", headers=sa_h)).status_code == 200

    # Telephony config update (masked secrets returned)
    cfg_upd = await client.put(
        "/api/v1/telephony/config",
        headers=sa_h,
        json={
            "provider_type": "simulator",
            "exotel_region": "in",
            "exotel_account_sid": "sim_sid_updated",
            "webhook_token": "demo-webhook-token-apex-2026",
            "recording_enabled": True,
            "recording_channels": "dual",
        },
    )
    assert cfg_upd.status_code == 200
    assert cfg_upd.json()["exotel_account_sid"] == "sim_sid_updated"

    # Follow-ups update, reassign, notifications read
    fu = (
        await client.post(
            "/api/v1/follow-ups",
            headers=blr_h,
            json={
                "lead_id": lead_id,
                "title": "Demo Check-in",
                "due_at": (utc_now() + timedelta(hours=2)).isoformat(),
                "assigned_to_user_id": emp["user"]["id"],
            },
        )
    ).json()
    assert (
        await client.patch(
            f"/api/v1/follow-ups/{fu['id']}",
            headers=blr_h,
            json={"title": "Demo Check-in Updated"},
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/api/v1/follow-ups/{fu['id']}/reassign",
            headers=blr_h,
            json={"assigned_to_user_id": tl["user"]["id"]},
        )
    ).status_code == 200
    assert (await client.get("/api/v1/notifications", headers=emp_h)).status_code == 200
    assert (await client.post("/api/v1/notifications/read-all", headers=emp_h)).status_code == 200

    # Team Leader & Super Admin filtered analytics
    tl_an = await client.get("/api/v1/analytics/summary", headers=tl_h)
    assert tl_an.status_code == 200
    sa_br_an = await client.get(
        f"/api/v1/analytics/summary?branch_id={blr_branch_id}", headers=sa_h
    )
    assert sa_br_an.status_code == 200

    # Logout cleans session AND invalidates existing access token immediately
    assert (
        await client.post(
            "/api/v1/auth/logout",
            headers=emp_h,
            json={"refresh_token": emp["refresh_token"]},
        )
    ).status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=emp_h)).status_code == 401

    # SSRF protection on Exotel RecordingUrl & subdomain
    from app.core.errors import ValidationDomainError

    with pytest.raises(ValidationDomainError):
        ExotelProvider(
            account_sid="sid",
            api_key="k",
            api_token="t",
            subdomain="http://169.254.169.254",
        )
    with pytest.raises(ValidationDomainError):
        ex = ExotelProvider(account_sid="sid", api_key="k", api_token="t")
        await ex.get_recording_reference("c-1", "https://evil.attacker.com/steal.mp3")

    # Cross-branch assign_to_user_id in confirm_import is rejected (422)
    import io

    bom_emp = await _login(client, "emp1.bom@myconnect.demo")
    pv = (
        await client.post(
            "/api/v1/leads/imports/preview",
            headers=blr_h,
            files={
                "file": (
                    "cross.csv",
                    io.BytesIO(b"full_name,phone\nTest Cross,+919845099111\n"),
                    "text/csv",
                )
            },
        )
    ).json()
    bad_imp = await client.post(
        "/api/v1/leads/imports/confirm",
        headers=blr_h,
        json={"import_token": pv["import_token"], "assign_to_user_id": bom_emp["user"]["id"]},
    )
    assert bad_imp.status_code == 422


@pytest.mark.asyncio
async def test_exotel_provider_mocked_http_and_ws_manager():
    exotel = ExotelProvider(
        account_sid="test_sid",
        api_key="test_key",
        api_token="test_token",
        region="in",
    )
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {"Call": {"Sid": "exo_sid_999", "Status": "queued"}}

    with patch("httpx.AsyncClient") as mock_client_cls:
        inst = AsyncMock()
        inst.post = AsyncMock(return_value=mock_resp)
        inst.get = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=inst)
        mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        res = await exotel.initiate_outgoing_call(
            OutgoingCallRequest(
                call_id="c-1",
                organization_id="o-1",
                employee_phone_e164="+919845000101",
                customer_phone_e164="+919845099999",
                caller_id_e164="+918040002000",
                recording_enabled=True,
                recording_channels="dual",
                status_callback_url="https://example.com/cb",
                custom_field="c-1",
            )
        )
        assert res.provider_call_id == "exo_sid_999"
        health = await exotel.health_check()
        assert health.healthy is True
        details = await exotel.get_call_details("exo_sid_999")
        assert "Call" in details

    # Verify ws_manager connect/dispatch/disconnect lifecycle
    from app.api.deps import ActorContext

    fake_ws = AsyncMock()
    actor = ActorContext(
        user_id="u1",
        organization_id="o1",
        branch_id="b1",
        role="employee",
        permissions=frozenset(),
        team_ids=(),
        recording_access_authorized=False,
        session_id="s1",
        ip_address=None,
    )
    conn = await ws_manager.connect(fake_ws, actor)
    await ws_manager.dispatch_local(conn.channels, '{"event_id":"e1","event_type":"call.ringing"}')
    assert not conn.queue.empty()
    await ws_manager.disconnect(conn)
