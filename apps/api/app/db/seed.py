import asyncio
import random
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import encrypt_secret
from app.core.database import AsyncSessionLocal
from app.core.permissions import PERMISSIONS_CATALOG, ROLE_PERMISSION_MAP
from app.core.security import hash_password_sync
from app.models.auth import EmployeeProfile, Permission, Role, RolePermission, User
from app.models.base import new_uuid, utc_now
from app.models.crm import Customer, Lead, LeadActivity
from app.models.operations import AuditLog, FollowUp
from app.models.organization import Branch, Organization, Team, TeamMember
from app.models.telephony import (
    Call,
    CallDisposition,
    CallLeg,
    CallRecording,
    TelephonyConfig,
    TelephonyNumber,
)

DEMO_PASSWORD = "DemoPass@123!"

INDIAN_FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Ayaan",
    "Krishna", "Ishaan", "Ananya", "Diya", "Saanvi", "Aadhya", "Pari", "Myra",
    "Riya", "Kavya", "Neha", "Pooja", "Rahul", "Rohan", "Vikram", "Karthik",
    "Sneha", "Priya", "Nikhil", "Siddharth", "Meera", "Tanvi",
]
INDIAN_LAST_NAMES = [
    "Sharma", "Verma", "Patel", "Reddy", "Nair", "Iyer", "Gupta", "Mehta",
    "Desai", "Joshi", "Kulkarni", "Bhat", "Singh", "Kapoor", "Malhotra", "Rao",
]
COMPANIES = [
    "Deccan Logistics Pvt Ltd", "Indus FinServe", "Narmada Retail Co", "Sahyadri MedTech",
    "Vindhya Cloud Systems", "Kaveri Manufacturing", "Chola Realty Group", "Malabar Exports",
    "Aravalli Textiles", "Godavari Agro Foods",
]
LEAD_SOURCES = ["website_inbound", "trade_expo", "partner_referral", "google_ads", "csv_campaign"]
LEAD_STATUSES = [
    "New", "Assigned", "Contacted", "Interested", "Not Interested", "Follow-up", "Converted", "Lost"
]
PRIORITIES = ["low", "medium", "high", "urgent"]


async def ensure_roles_and_permissions(db: AsyncSession) -> dict[str, Role]:
    existing_perms = {
        p.key: p for p in (await db.execute(select(Permission))).scalars().all()
    }
    for key, desc in PERMISSIONS_CATALOG.items():
        if key not in existing_perms:
            p = Permission(key=key, description=desc)
            db.add(p)
            existing_perms[key] = p
    await db.flush()

    roles_map: dict[str, Role] = {
        r.name: r for r in (await db.execute(select(Role))).scalars().all()
    }
    for role_name, perm_keys in ROLE_PERMISSION_MAP.items():
        if role_name not in roles_map:
            r = Role(name=role_name, description=f"System role: {role_name}")
            db.add(r)
            await db.flush()
            roles_map[role_name] = r

        existing_rp = set(
            (
                await db.execute(
                    select(RolePermission.permission_id).where(
                        RolePermission.role_id == roles_map[role_name].id
                    )
                )
            )
            .scalars()
            .all()
        )
        for pk in perm_keys:
            perm_id = existing_perms[pk].id
            if perm_id not in existing_rp:
                db.add(RolePermission(role_id=roles_map[role_name].id, permission_id=perm_id))
    await db.flush()
    return roles_map


async def seed_demo_data(db: AsyncSession) -> None:
    roles = await ensure_roles_and_permissions(db)

    existing_org = (
        await db.execute(select(Organization).where(Organization.slug == "apex-enterprise"))
    ).scalar_one_or_none()
    if existing_org:
        await db.commit()
        return

    pw_hash = hash_password_sync(DEMO_PASSWORD)
    now = utc_now()

    org = Organization(
        name="Apex Enterprise Telecallers (Demo)",
        slug="apex-enterprise",
        timezone="Asia/Kolkata",
        business_hours_json={"start": "09:00", "end": "20:00", "days": [1, 2, 3, 4, 5, 6]},
        is_active=True,
    )
    db.add(org)
    await db.flush()

    # 3 Branches
    branches_spec = [
        ("Bengaluru HQ", "BLR", "Bengaluru"),
        ("Mumbai West", "BOM", "Mumbai"),
        ("Delhi NCR", "DEL", "Gurugram"),
    ]
    branches: list[Branch] = []
    for name, code, city in branches_spec:
        b = Branch(organization_id=org.id, name=name, code=code, city=city, is_active=True)
        db.add(b)
        branches.append(b)
    await db.flush()

    # Central Telephony Config (Organization-only) + EXACTLY 2 Virtual Numbers
    webhook_token = "demo-webhook-token-apex-2026"
    tcfg = TelephonyConfig(
        organization_id=org.id,
        provider_type="simulator",
        exotel_region="in",
        exotel_account_sid="sim_apex_sid",
        webhook_token_encrypted=encrypt_secret(
            webhook_token, associated_data=f"myconnect:telephony:org:{org.id}"
        ),
        webhook_token_sha256="demo",
        recording_enabled=True,
        recording_channels="dual",
        is_active=True,
        last_health_check_at=now,
        last_health_status="ok",
    )
    db.add(tcfg)
    await db.flush()

    num_in = TelephonyNumber(
        organization_id=org.id,
        telephony_config_id=tcfg.id,
        direction="incoming",
        phone_e164="+918040001000",
        exophone_sid="SIM_EXO_IN_001",
        label="Central Incoming ExoPhone (Demo)",
        is_active=True,
    )
    num_out = TelephonyNumber(
        organization_id=org.id,
        telephony_config_id=tcfg.id,
        direction="outgoing",
        phone_e164="+918040002000",
        exophone_sid="SIM_EXO_OUT_001",
        label="Central Outgoing ExoPhone (Demo)",
        is_active=True,
    )
    db.add_all([num_in, num_out])
    await db.flush()

    # Super Admin
    super_admin = User(
        organization_id=org.id,
        branch_id=None,
        role_id=roles["super_admin"].id,
        email="superadmin@myconnect.demo",
        full_name="Rajeshwari Menon",
        password_hash=pw_hash,
        is_active=True,
        recording_access_authorized=True,
    )
    db.add(super_admin)

    # 3 Branch Admins (BLR authorized for recordings, BOM/DEL not authorized by default)
    branch_admin_specs = [
        (branches[0], "blr.admin@myconnect.demo", "Siddharth Rao", True),
        (branches[1], "bom.admin@myconnect.demo", "Nandini Deshmukh", False),
        (branches[2], "del.admin@myconnect.demo", "Vikramaditya Khanna", False),
    ]
    for branch, email, full_name, rec_auth in branch_admin_specs:
        db.add(
            User(
                organization_id=org.id,
                branch_id=branch.id,
                role_id=roles["branch_admin"].id,
                email=email,
                full_name=full_name,
                password_hash=pw_hash,
                is_active=True,
                recording_access_authorized=rec_auth,
            )
        )

    # 3 Team Leaders + 3 Teams + 6 Employees
    tl_specs = [
        (branches[0], "blr.tl@myconnect.demo", "Anirudh Kulkarni", "EXT-201", "+919845000201", "BLR Alpha Pod"),
        (branches[1], "bom.tl@myconnect.demo", "Priyanka Joshi", "EXT-202", "+919820000202", "BOM Enterprise Pod"),
        (branches[2], "del.tl@myconnect.demo", "Gaurav Malhotra", "EXT-203", "+919811000203", "DEL Growth Pod"),
    ]
    teams: list[Team] = []
    for branch, email, full_name, ext, phone, team_name in tl_specs:
        tl = User(
            organization_id=org.id,
            branch_id=branch.id,
            role_id=roles["team_leader"].id,
            email=email,
            full_name=full_name,
            password_hash=pw_hash,
            is_active=True,
            recording_access_authorized=False,
        )
        db.add(tl)
        await db.flush()
        db.add(
            EmployeeProfile(
                organization_id=org.id,
                branch_id=branch.id,
                user_id=tl.id,
                extension=ext,
                phone_e164=phone,
                availability_status="available",
            )
        )
        team = Team(
            organization_id=org.id,
            branch_id=branch.id,
            leader_user_id=tl.id,
            name=team_name,
            is_active=True,
        )
        db.add(team)
        await db.flush()
        teams.append(team)

    emp_specs = [
        (branches[0], teams[0], "emp1.blr@myconnect.demo", "Kiran Gowda", "EXT-101", "+919845000101"),
        (branches[0], teams[0], "emp2.blr@myconnect.demo", "Sneha Hegde", "EXT-102", "+919845000102"),
        (branches[1], teams[1], "emp1.bom@myconnect.demo", "Rohan Sawant", "EXT-103", "+919820000103"),
        (branches[1], teams[1], "emp2.bom@myconnect.demo", "Meera Nair", "EXT-104", "+919820000104"),
        (branches[2], teams[2], "emp1.del@myconnect.demo", "Aditya Verma", "EXT-105", "+919811000105"),
        (branches[2], teams[2], "emp2.del@myconnect.demo", "Tanvi Kapoor", "EXT-106", "+919811000106"),
    ]
    employees: list[tuple[User, Branch, Team, EmployeeProfile]] = []
    for branch, team, email, full_name, ext, phone in emp_specs:
        emp_user = User(
            organization_id=org.id,
            branch_id=branch.id,
            role_id=roles["employee"].id,
            email=email,
            full_name=full_name,
            password_hash=pw_hash,
            is_active=True,
            recording_access_authorized=False,
        )
        db.add(emp_user)
        await db.flush()
        profile = EmployeeProfile(
            organization_id=org.id,
            branch_id=branch.id,
            user_id=emp_user.id,
            extension=ext,
            phone_e164=phone,
            availability_status="available",
        )
        db.add(profile)
        db.add(TeamMember(organization_id=org.id, team_id=team.id, user_id=emp_user.id))
        employees.append((emp_user, branch, team, profile))
    await db.flush()

    # Deterministic PRNG for 108 realistic sample customers & leads
    rng = random.Random(20261208)
    leads_created: list[Lead] = []
    for idx in range(108):
        fn = INDIAN_FIRST_NAMES[idx % len(INDIAN_FIRST_NAMES)]
        ln = INDIAN_LAST_NAMES[(idx * 3) % len(INDIAN_LAST_NAMES)]
        full_name = f"{fn} {ln}"
        phone_e164 = f"+9198{10000000 + idx * 7919:08d}"
        branch_idx = idx % 3
        emp_user, branch, team, emp_profile = employees[idx % len(employees)]
        status = LEAD_STATUSES[idx % len(LEAD_STATUSES)]
        priority = PRIORITIES[idx % len(PRIORITIES)]
        source = LEAD_SOURCES[idx % len(LEAD_SOURCES)]
        company = COMPANIES[idx % len(COMPANIES)]

        customer = Customer(
            organization_id=org.id,
            full_name=full_name,
            phone_e164=phone_e164,
            email=f"{fn.lower()}.{ln.lower()}.{idx}@example.in",
            company=company,
            city=branch.city,
            notes="Synthetic demo customer record",
        )
        db.add(customer)
        await db.flush()

        assigned_user_id = emp_user.id if status != "New" else None
        lead = Lead(
            organization_id=org.id,
            branch_id=branch.id,
            team_id=team.id if assigned_user_id else None,
            customer_id=customer.id,
            assigned_to_user_id=assigned_user_id,
            source=source,
            status=status,
            priority=priority,
            notes=f"Synthetic demo lead #{idx + 1} for {company}",
            last_contacted_at=now - timedelta(hours=rng.randint(1, 96)) if status not in ("New", "Assigned") else None,
            converted_at=now - timedelta(hours=rng.randint(2, 72)) if status == "Converted" else None,
        )
        db.add(lead)
        await db.flush()
        leads_created.append(lead)

        db.add(
            LeadActivity(
                organization_id=org.id,
                branch_id=branch.id,
                lead_id=lead.id,
                customer_id=customer.id,
                actor_user_id=super_admin.id,
                activity_type="lead_created",
                summary=f"Lead created from {source} ({branch.code})",
            )
        )

        # Create realistic historical calls for first 36 leads
        if idx < 36:
            call_statuses = ["completed", "completed", "completed", "missed", "busy", "no_answer"]
            c_status = call_statuses[idx % len(call_statuses)]
            direction = "incoming" if idx % 4 == 0 else "outgoing"
            t_num = num_in if direction == "incoming" else num_out
            started = now - timedelta(hours=idx + 1, minutes=15)
            duration = rng.randint(45, 320) if c_status == "completed" else 0
            ended = started + timedelta(seconds=duration + 8)

            call = Call(
                organization_id=org.id,
                branch_id=branch.id,
                team_id=team.id,
                lead_id=lead.id,
                customer_id=customer.id,
                employee_user_id=emp_user.id,
                telephony_number_id=t_num.id,
                direction=direction,
                provider="simulator",
                provider_call_id=f"sim_seed_{new_uuid()}",
                from_e164=phone_e164 if direction == "incoming" else emp_profile.phone_e164,
                to_e164=emp_profile.phone_e164 if direction == "incoming" else phone_e164,
                caller_id_e164=t_num.phone_e164,
                status=c_status,
                started_at=started,
                answered_at=started + timedelta(seconds=5) if c_status == "completed" else None,
                ended_at=ended,
                duration_seconds=duration,
                disposition_required=c_status == "completed",
                disposition_status="completed" if c_status == "completed" else "not_required",
            )
            db.add(call)
            await db.flush()

            db.add_all([
                CallLeg(
                    organization_id=org.id,
                    call_id=call.id,
                    leg_type="agent",
                    party_e164=emp_profile.phone_e164,
                    status=c_status,
                    started_at=started,
                    ended_at=ended,
                    duration_seconds=duration,
                ),
                CallLeg(
                    organization_id=org.id,
                    call_id=call.id,
                    leg_type="customer",
                    party_e164=phone_e164,
                    status=c_status,
                    started_at=started,
                    ended_at=ended,
                    duration_seconds=duration,
                ),
            ])

            if c_status == "completed":
                disps = ["Interested", "Follow-up Required", "Converted", "Call Back Later", "Not Interested"]
                disp = disps[idx % len(disps)]
                db.add(
                    CallDisposition(
                        organization_id=org.id,
                        branch_id=branch.id,
                        call_id=call.id,
                        lead_id=lead.id,
                        submitted_by_user_id=emp_user.id,
                        disposition=disp,
                        notes=f"Seeded call outcome: {disp}",
                    )
                )
                db.add(
                    CallRecording(
                        organization_id=org.id,
                        branch_id=branch.id,
                        call_id=call.id,
                        storage_backend="local",
                        object_key=f"orgs/{org.id}/calls/{call.id}/demo.wav",
                        mime_type="audio/wav",
                        duration_seconds=duration,
                        file_size_bytes=44100,
                        availability_status="available",
                    )
                )

        # Create realistic follow-ups for first 18 leads
        if idx < 18:
            fu_statuses = ["Pending", "Due", "Overdue", "Completed"]
            fu_status = fu_statuses[idx % len(fu_statuses)]
            due_delta = timedelta(hours=-4) if fu_status == "Overdue" else timedelta(hours=6 + idx)
            db.add(
                FollowUp(
                    organization_id=org.id,
                    branch_id=branch.id,
                    team_id=team.id,
                    lead_id=lead.id,
                    customer_id=customer.id,
                    assigned_to_user_id=emp_user.id,
                    created_by_user_id=emp_user.id,
                    title=f"Follow-up call with {full_name}",
                    notes="Discuss enterprise onboarding proposal",
                    due_at=now + due_delta,
                    status=fu_status,
                    completed_at=now - timedelta(hours=1) if fu_status == "Completed" else None,
                )
            )

    db.add(
        AuditLog(
            organization_id=org.id,
            actor_user_id=super_admin.id,
            action="seed.initialized",
            resource_type="organization",
            resource_id=org.id,
            status="success",
            metadata={"branches": 3, "leads": len(leads_created)},
        )
    )
    await db.commit()


async def main() -> None:
    async with AsyncSessionLocal() as session:
        await seed_demo_data(session)


if __name__ == "__main__":
    asyncio.run(main())
