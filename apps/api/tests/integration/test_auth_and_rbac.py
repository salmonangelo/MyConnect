import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed import DEMO_PASSWORD, seed_demo_data


async def _login(client: AsyncClient, email: str, password: str = DEMO_PASSWORD) -> dict:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_refresh_token_rotation_and_replay_revocation(
    client: AsyncClient, db_session: AsyncSession
):
    await seed_demo_data(db_session)
    login_data = await _login(client, "emp1.blr@myconnect.demo")
    access_1 = login_data["access_token"]
    refresh_1 = login_data["refresh_token"]

    # First refresh rotates token cleanly
    r1 = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert r1.status_code == 200
    refresh_2 = r1.json()["refresh_token"]
    access_2 = r1.json()["access_token"]
    assert refresh_2 != refresh_1

    # Replaying old refresh_1 triggers family revocation & bumps token_version
    replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert replay.status_code == 401
    assert "reuse detected" in replay.json()["detail"].lower()

    # The legitimately issued refresh_2 is now ALSO revoked
    r2 = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_2})
    assert r2.status_code == 401

    # Existing access tokens for that bumped token_version are invalidated
    me_resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_2}"})
    assert me_resp.status_code == 401

    # Original access_1 also fails
    me_resp_1 = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_1}"})
    assert me_resp_1.status_code == 401


@pytest.mark.asyncio
async def test_rbac_branch_isolation_and_extension_uniqueness(
    client: AsyncClient, db_session: AsyncSession
):
    await seed_demo_data(db_session)

    sa_tokens = await _login(client, "superadmin@myconnect.demo")
    sa_headers = {"Authorization": f"Bearer {sa_tokens['access_token']}"}

    blr_tokens = await _login(client, "blr.admin@myconnect.demo")
    blr_headers = {"Authorization": f"Bearer {blr_tokens['access_token']}"}

    emp_tokens = await _login(client, "emp1.blr@myconnect.demo")
    emp_headers = {"Authorization": f"Bearer {emp_tokens['access_token']}"}

    # Employee cannot create branch or users
    r_emp_branch = await client.post(
        "/api/v1/branches",
        headers=emp_headers,
        json={"name": "Rogue Branch", "code": "ROG"},
    )
    assert r_emp_branch.status_code == 403

    # Branch Admin cannot create branches or inject virtual number fields
    r_ba_branch = await client.post(
        "/api/v1/branches",
        headers=blr_headers,
        json={"name": "Rogue Branch", "code": "ROG"},
    )
    assert r_ba_branch.status_code == 403

    r_sa_extra = await client.post(
        "/api/v1/branches",
        headers=sa_headers,
        json={"name": "Chennai", "code": "MAA", "virtual_number": "+914440009999"},
    )
    assert r_sa_extra.status_code == 422

    # Branch Admin only sees their own branch and own branch users
    ba_branches = (await client.get("/api/v1/branches", headers=blr_headers)).json()
    assert len(ba_branches) == 1
    assert ba_branches[0]["code"] == "BLR"

    ba_users = (await client.get("/api/v1/users", headers=blr_headers)).json()
    assert all(u["branch_id"] == ba_branches[0]["id"] for u in ba_users)

    # Org-unique extension enforcement across branches
    sa_branches = (await client.get("/api/v1/branches", headers=sa_headers)).json()
    bom_branch = next(b for b in sa_branches if b["code"] == "BOM")
    dup_ext = await client.post(
        "/api/v1/users",
        headers=sa_headers,
        json={
            "email": "dup.ext@myconnect.demo",
            "full_name": "Dup Ext User",
            "password": "StrongPass@123",
            "role": "employee",
            "branch_id": bom_branch["id"],
            "extension": "EXT-101",  # Already used in BLR branch
            "phone": "+919820009999",
        },
    )
    assert dup_ext.status_code == 409

    # Deactivating an employee revokes their active session immediately
    emp_id = emp_tokens["user"]["id"]
    deact = await client.post(f"/api/v1/users/{emp_id}/deactivate", headers=sa_headers)
    assert deact.status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=emp_headers)).status_code == 401
