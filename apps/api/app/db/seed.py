import asyncio
import random
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import encrypt_secret
from app.core.database import AsyncSessionLocal
from app.core.permissions import PERMISSIONS_CATALOG, ROLE_PERMISSION_MAP
from app.core.security import hash_password_sync
from app.models.ai import AIAgentConfig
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

SEED_PASSWORD = "DemoPass@123!"
DEMO_PASSWORD = SEED_PASSWORD  # backwards-compatible alias for integration tests

CHENNAI_FIRST_NAMES = [
    "Karthik", "Vignesh", "Praveen", "Aravind", "Surya", "Harish", "Deepak", "Naveen",
    "Dinesh", "Bala", "Divya", "Keerthana", "Nithya", "Swathi", "Priya", "Aishwarya",
    "Sneha", "Pavithra", "Ramya", "Shruthi", "Santhosh", "Madhan", "Gokul", "Ashwin",
    "Kavya", "Lakshmi", "Rohan", "Vikram", "Ananya", "Meera",
]
CHENNAI_LAST_NAMES = [
    "Sundaram", "Subramanian", "Krishnan", "Venkatesh", "Natarajan", "Rajendran",
    "Balasubramanian", "Murugan", "Selvam", "Narayanan", "Raghavan", "Srinivasan",
    "Chandrasekhar", "Anand", "Kalyanasundaram", "Parthasarathy",
]
SERVICES = [
    "Functional Training",
    "Fitness Bootcamp",
    "Body Transformation",
    "Weight Loss",
    "Weight Gain",
]
LEAD_SOURCES = [
    "website_form",
    "walk_in",
    "instagram",
    "referral",
    "franchise_enquiry",
]
LEAD_STATUSES = [
    "New",
    "Trial booked",
    "Visited",
    "Joined",
    "Not interested",
    "Lost",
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
        await db.execute(select(Organization).where(Organization.slug == "slam-fitness"))
    ).scalar_one_or_none()
    if existing_org:
        existing_ai_cfg = (
            await db.execute(
                select(AIAgentConfig).where(AIAgentConfig.organization_id == existing_org.id)
            )
        ).scalar_one_or_none()
        if not existing_ai_cfg:
            db.add(
                AIAgentConfig(
                    organization_id=existing_org.id,
                    is_enabled=False,
                    kill_switch_active=False,
                    text_enabled=True,
                )
            )
        await db.commit()
        return

    pw_hash = hash_password_sync(SEED_PASSWORD)
    now = utc_now()

    org = Organization(
        name="SLAM Fitness Studio",
        slug="slam-fitness",
        timezone="Asia/Kolkata",
        business_hours_json={"start": "06:00", "end": "22:00", "days": [1, 2, 3, 4, 5, 6, 7]},
        is_active=True,
    )
    db.add(org)
    await db.flush()

    db.add(
        AIAgentConfig(
            organization_id=org.id,
            is_enabled=False,
            kill_switch_active=False,
            text_enabled=True,
        )
    )

    # Chennai Studios: Kilpauk Head Office + 2 placeholder Chennai studios
    branches_spec = [
        ("Kilpauk Head Office", "KLP", "Chennai - Kilpauk", 13.0827, 80.2425, 50, True, 25),
        ("Anna Nagar Studio (Placeholder)", "ANR", "Chennai - Anna Nagar", 13.0850, 80.2101, 50, False, 25),
        ("Adyar Studio (Placeholder)", "ADY", "Chennai - Adyar", 13.0012, 80.2565, 50, False, 25),
    ]
    branches: list[Branch] = []
    for name, code, city, lat, lng, radius_km, is_default, cap in branches_spec:
        b = Branch(
            organization_id=org.id,
            name=name,
            code=code,
            city=city,
            latitude=lat,
            longitude=lng,
            service_radius_km=radius_km,
            is_default_queue=is_default,
            default_caller_load_cap=cap,
            is_active=True,
        )
        db.add(b)
        branches.append(b)
    await db.flush()

    # Central Telephony Config (Organization-only) + EXACTLY 2 Virtual Numbers (clearly fake)
    webhook_token = "slam-webhook-token-local-2026"
    tcfg = TelephonyConfig(
        organization_id=org.id,
        provider_type="simulator",
        exotel_region="in",
        exotel_account_sid="slam_local_sid",
        webhook_token_encrypted=encrypt_secret(
            webhook_token, associated_data=f"myconnect:telephony:org:{org.id}"
        ),
        webhook_token_sha256="seeded",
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
        phone_e164="+914400001000",
        exophone_sid="SIM_SLAM_IN_001",
        label="Central Incoming Studio Line",
        is_active=True,
    )
    num_out = TelephonyNumber(
        organization_id=org.id,
        telephony_config_id=tcfg.id,
        direction="outgoing",
        phone_e164="+914400002000",
        exophone_sid="SIM_SLAM_OUT_001",
        label="Central Outgoing Studio Line",
        is_active=True,
    )
    db.add_all([num_in, num_out])
    await db.flush()

    # Head Office (super_admin)
    head_office = User(
        organization_id=org.id,
        branch_id=None,
        role_id=roles["super_admin"].id,
        email="headoffice@slamfit.example",
        full_name="Karthikeyan Sundaram",
        password_hash=pw_hash,
        is_active=True,
        recording_access_authorized=True,
    )
    db.add(head_office)

    # Studio Managers (branch_admin)
    manager_specs = [
        (branches[0], "kilpauk.manager@slamfit.example", "Meenakshi Ramanathan", True),
        (branches[1], "annanagar.manager@slamfit.example", "Senthil Nathan", False),
        (branches[2], "adyar.manager@slamfit.example", "Divya Balasubramanian", False),
    ]
    for branch, email, full_name, rec_auth in manager_specs:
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

    # Head Trainers (team_leader) + Studio Teams + Fitness Consultants (employee)
    tl_specs = [
        (branches[0], "kilpauk.trainer@slamfit.example", "Praveen Rajendran", "EXT-201", "+919000000201", "Kilpauk Floor Team"),
        (branches[1], "annanagar.trainer@slamfit.example", "Keerthana Subramanian", "EXT-202", "+919000000202", "Anna Nagar Floor Team"),
        (branches[2], "adyar.trainer@slamfit.example", "Harishankar Narayanan", "EXT-203", "+919000000203", "Adyar Floor Team"),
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
        (branches[0], teams[0], "aravind.klp@slamfit.example", "Aravind Krishnan", "EXT-101", "+919000000101"),
        (branches[0], teams[0], "nithya.klp@slamfit.example", "Nithya Venkataraman", "EXT-102", "+919000000102"),
        (branches[1], teams[1], "vignesh.anr@slamfit.example", "Vigneshwaran Selvam", "EXT-103", "+919000000103"),
        (branches[1], teams[1], "swathi.anr@slamfit.example", "Swathi Murugan", "EXT-104", "+919000000104"),
        (branches[2], teams[2], "deepak.ady@slamfit.example", "Deepak Natarajan", "EXT-105", "+919000000105"),
        (branches[2], teams[2], "pavithra.ady@slamfit.example", "Pavithra Srinivasan", "EXT-106", "+919000000106"),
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

    # Deterministic PRNG for 108 synthetic Chennai enquiry leads (fake phones/emails only)
    rng = random.Random(20261210)
    leads_created: list[Lead] = []
    for idx in range(108):
        fn = CHENNAI_FIRST_NAMES[idx % len(CHENNAI_FIRST_NAMES)]
        ln = CHENNAI_LAST_NAMES[(idx * 3) % len(CHENNAI_LAST_NAMES)]
        full_name = f"{fn} {ln}"
        phone_e164 = f"+9190001{10000 + idx:05d}"
        emp_user, branch, team, emp_profile = employees[idx % len(employees)]
        status = LEAD_STATUSES[idx % len(LEAD_STATUSES)]
        priority = PRIORITIES[idx % len(PRIORITIES)]
        source = LEAD_SOURCES[idx % len(LEAD_SOURCES)]
        service_goal = SERVICES[idx % len(SERVICES)]

        customer = Customer(
            organization_id=org.id,
            full_name=full_name,
            phone_e164=phone_e164,
            email=f"{fn.lower()}.{ln.lower()}.{idx}@example.invalid",
            company=service_goal,
            city=branch.city,
            notes=f"Goal: {service_goal} ({branch.name})",
        )
        db.add(customer)
        await db.flush()

        assigned_user_id = emp_user.id if status != "New" else None
        pincodes = {"KLP": "600010", "ANR": "600040", "ADY": "600020"}
        created_offset = now - timedelta(hours=rng.randint(24, 120))
        first_call_ts = created_offset + timedelta(minutes=rng.randint(8, 90)) if idx < 36 else None
        lead = Lead(
            organization_id=org.id,
            branch_id=branch.id,
            team_id=team.id if assigned_user_id else None,
            customer_id=customer.id,
            assigned_to_user_id=assigned_user_id,
            source=source,
            status=status,
            priority=priority,
            age=20 + (idx % 25),
            goal=service_goal,
            location_input=branch.city,
            pincode=pincodes.get(branch.code, "600010"),
            matched_lat=branch.latitude,
            matched_lng=branch.longitude,
            assignment_status="assigned" if assigned_user_id else "queued_at_cap",
            consent_given=True,
            consent_at=created_offset,
            first_called_at=first_call_ts,
            notes=f"Goal: {service_goal} | Source: {source} | Studio: {branch.name}",
            last_contacted_at=now - timedelta(hours=rng.randint(1, 96)) if status != "New" else None,
            converted_at=now - timedelta(hours=rng.randint(2, 72)) if status == "Joined" else None,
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
                actor_user_id=head_office.id,
                activity_type="lead_created",
                summary=f"Enquiry received via {source} for {service_goal} ({branch.code})",
            )
        )

        # Historical calls for first 36 leads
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
                disps = [
                    "Interested",
                    "Trial booked",
                    "Call back",
                    "Price concern",
                    "Joined",
                    "Wrong number",
                ]
                disp = disps[idx % len(disps)]
                db.add(
                    CallDisposition(
                        organization_id=org.id,
                        branch_id=branch.id,
                        call_id=call.id,
                        lead_id=lead.id,
                        submitted_by_user_id=emp_user.id,
                        disposition=disp,
                        satisfaction_score=3 + (idx % 3),
                        summary=f"Discussed {service_goal} trial schedule and studio timings ({disp}).",
                        notes=f"{service_goal} enquiry outcome: {disp}",
                    )
                )
                db.add(
                    CallRecording(
                        organization_id=org.id,
                        branch_id=branch.id,
                        call_id=call.id,
                        storage_backend="local",
                        object_key=f"orgs/{org.id}/calls/{call.id}/sample_recording.wav",
                        mime_type="audio/wav",
                        duration_seconds=duration,
                        file_size_bytes=44100,
                        availability_status="available",
                    )
                )

        # Follow-ups for first 18 leads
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
                    title=f"Trial follow-up with {full_name}",
                    notes=f"Confirm studio visit for {service_goal}",
                    due_at=now + due_delta,
                    status=fu_status,
                    completed_at=now - timedelta(hours=1) if fu_status == "Completed" else None,
                )
            )

    db.add(
        AuditLog(
            organization_id=org.id,
            actor_user_id=head_office.id,
            action="seed.initialized",
            resource_type="organization",
            resource_id=org.id,
            status="success",
            metadata={"studios": 3, "leads": len(leads_created)},
        )
    )
    await db.commit()


async def main() -> None:
    async with AsyncSessionLocal() as session:
        await seed_demo_data(session)


if __name__ == "__main__":
    asyncio.run(main())
