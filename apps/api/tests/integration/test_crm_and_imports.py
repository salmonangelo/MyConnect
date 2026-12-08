import io
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed import DEMO_PASSWORD, seed_demo_data


async def _login(client: AsyncClient, email: str) -> str:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert resp.status_code == 200
    return resp.json()["access_token"]


@pytest.mark.asyncio
async def test_crm_lead_lifecycle_and_branch_isolation(
    client: AsyncClient, db_session: AsyncSession
):
    await seed_demo_data(db_session)
    blr_token = await _login(client, "blr.admin@myconnect.demo")
    bom_token = await _login(client, "bom.admin@myconnect.demo")
    emp_blr_token = await _login(client, "emp1.blr@myconnect.demo")

    # BLR admin creates a lead
    create_resp = await client.post(
        "/api/v1/leads",
        headers={"Authorization": f"Bearer {blr_token}"},
        json={
            "full_name": "Kaveri Trader",
            "phone": "9845012345",
            "company": "Kaveri Co",
            "priority": "high",
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    lead = create_resp.json()
    assert lead["customer_phone_e164"] == "+919845012345"
    assert lead["status"] == "New"

    # BOM branch admin cannot access BLR lead
    cross = await client.get(
        f"/api/v1/leads/{lead['id']}",
        headers={"Authorization": f"Bearer {bom_token}"},
    )
    assert cross.status_code == 404

    # Assign lead to BLR employee
    emp_me = (
        await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {emp_blr_token}"})
    ).json()
    assign_resp = await client.post(
        "/api/v1/leads/assign",
        headers={"Authorization": f"Bearer {blr_token}"},
        json={"lead_ids": [lead["id"]], "assigned_to_user_id": emp_me["id"]},
    )
    assert assign_resp.status_code == 200
    assert assign_resp.json()[0]["assigned_to_user_id"] == emp_me["id"]
    assert assign_resp.json()[0]["status"] == "Assigned"

    # Employee sees assigned lead and customer timeline
    emp_list = await client.get("/api/v1/leads", headers={"Authorization": f"Bearer {emp_blr_token}"})
    assert any(item["id"] == lead["id"] for item in emp_list.json()["items"])

    tl_resp = await client.get(
        f"/api/v1/customers/{lead['customer_id']}/timeline",
        headers={"Authorization": f"Bearer {emp_blr_token}"},
    )
    assert tl_resp.status_code == 200
    assert len(tl_resp.json()["timeline"]) >= 2


@pytest.mark.asyncio
async def test_csv_import_preview_confirm_duplicates_and_formula_safety(
    client: AsyncClient, db_session: AsyncSession
):
    await seed_demo_data(db_session)
    blr_token = await _login(client, "blr.admin@myconnect.demo")
    emp_token = await _login(client, "emp1.blr@myconnect.demo")

    # Employee cannot import leads
    csv_content = (
        "full_name,phone,email,company,priority\n"
        "Ramesh Rao,9845099001,ramesh@test.in,Rao Corp,high\n"
        "=CMD|'/C calc'!A0,9845099002,evil@test.in,Evil Co,low\n"
        "Duplicate Phone,9845099001,dup@test.in,Dup Co,medium\n"
        "Bad Phone,1234,bad@test.in,Bad Co,low\n"
    ).encode("utf-8")

    denied = await client.post(
        "/api/v1/leads/imports/preview",
        headers={"Authorization": f"Bearer {emp_token}"},
        files={"file": ("leads.csv", io.BytesIO(csv_content), "text/csv")},
    )
    assert denied.status_code == 403

    preview = await client.post(
        "/api/v1/leads/imports/preview",
        headers={"Authorization": f"Bearer {blr_token}"},
        files={"file": ("leads.csv", io.BytesIO(csv_content), "text/csv")},
    )
    assert preview.status_code == 200, preview.text
    pdata = preview.json()
    assert pdata["total_rows"] == 4
    assert pdata["valid_count"] == 2
    assert pdata["duplicate_count"] == 1
    assert pdata["error_count"] == 1
    assert pdata["preview_rows"][1]["full_name"].startswith("'")

    confirm = await client.post(
        "/api/v1/leads/imports/confirm",
        headers={"Authorization": f"Bearer {blr_token}"},
        json={"import_token": pdata["import_token"], "skip_duplicates": True},
    )
    assert confirm.status_code == 200, confirm.text
    jdata = confirm.json()
    assert jdata["created_count"] == 2
    assert jdata["duplicate_count"] == 1
    assert jdata["error_count"] == 1
    assert len(jdata["errors"]) == 1
    assert jdata["errors"][0]["row_number"] == 4
