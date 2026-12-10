import hashlib
import time
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import NotFoundError, RateLimitError, ValidationDomainError
from app.core.geo import GeoMatch, haversine_km, resolve_chennai_location
from app.core.permissions import ROLE_BRANCH_ADMIN, ROLE_EMPLOYEE
from app.core.phone import normalize_e164
from app.core.redis import get_async_redis
from app.models.auth import EmployeeProfile, Role, User
from app.models.base import utc_now
from app.models.crm import Customer, Lead, LeadActivity
from app.models.operations import FollowUp, Notification
from app.models.organization import Branch, Organization, Team, TeamMember
from app.schemas.crm import PublicEnquiryRequest, PublicEnquiryResponse
from app.services.csv_security import sanitize_import_text
from app.services.realtime_service import publish_event

CLOSED_LEAD_STATUSES = frozenset({"Joined", "Converted", "Not interested", "Not Interested", "Lost"})
OPEN_FOLLOWUP_STATUSES = frozenset({"Pending", "Due", "Overdue"})

_IN_MEMORY_RATE_LIMITS: dict[str, list[float]] = {}


def clear_public_rate_limits() -> None:
    """Test helper to reset in-memory public rate limit buckets."""
    _IN_MEMORY_RATE_LIMITS.clear()


async def _check_public_rate_limit(bucket: str, limit: int, window_seconds: int) -> None:
    try:
        redis = get_async_redis()
        count = await redis.incr(bucket)
        if count == 1:
            await redis.expire(bucket, window_seconds)
        if count > limit:
            raise RateLimitError("Too many enquiries submitted. Please try again later.")
        return
    except RateLimitError:
        raise
    except Exception as exc:
        if get_settings().APP_ENV == "production":
            raise RateLimitError("Enquiry rate limiter unavailable. Please retry shortly.") from exc

    now = time.monotonic()
    timestamps = [t for t in _IN_MEMORY_RATE_LIMITS.get(bucket, []) if (now - t) < window_seconds]
    if len(timestamps) >= limit:
        _IN_MEMORY_RATE_LIMITS[bucket] = timestamps
        raise RateLimitError("Too many enquiries submitted. Please try again later.")
    timestamps.append(now)
    _IN_MEMORY_RATE_LIMITS[bucket] = timestamps


async def select_nearest_branch(
    db: AsyncSession, organization_id: str, location_input: str
) -> tuple[Branch, float | None, GeoMatch | None, bool]:
    """Return (branch, distance_km, geo_match, is_unmatched_fallback)."""
    branches = (
        await db.execute(
            select(Branch)
            .where(Branch.organization_id == organization_id, Branch.is_active.is_(True))
            .order_by(Branch.code.asc())
        )
    ).scalars().all()
    if not branches:
        raise NotFoundError("No active studio branches configured")

    default_branch = next((b for b in branches if b.is_default_queue), branches[0])
    geo = resolve_chennai_location(location_input)
    if not geo:
        return default_branch, None, None, True

    candidates: list[tuple[float, str, Branch]] = []
    for b in branches:
        if b.latitude is None or b.longitude is None:
            continue
        dist = haversine_km(geo.latitude, geo.longitude, b.latitude, b.longitude)
        if dist <= b.service_radius_km:
            candidates.append((round(dist, 4), b.code, b))

    if not candidates:
        return default_branch, None, geo, True

    candidates.sort(key=lambda item: (item[0], item[1]))
    best_dist, _, best_branch = candidates[0]
    return best_branch, best_dist, geo, False


async def _compute_caller_workload(db: AsyncSession, user_id: str) -> tuple[int, int]:
    open_leads = int(
        (
            await db.execute(
                select(func.count(Lead.id)).where(
                    Lead.assigned_to_user_id == user_id,
                    Lead.status.notin_(CLOSED_LEAD_STATUSES),
                )
            )
        ).scalar_one()
    )
    pending_followups = int(
        (
            await db.execute(
                select(func.count(FollowUp.id)).where(
                    FollowUp.assigned_to_user_id == user_id,
                    FollowUp.status.in_(OPEN_FOLLOWUP_STATUSES),
                )
            )
        ).scalar_one()
    )
    return open_leads, pending_followups


async def allocate_caller_with_lock(
    db: AsyncSession, organization_id: str, branch: Branch
) -> tuple[EmployeeProfile, str | None, int, int] | None:
    """Lock branch caller rows and pick the lightest-workload eligible caller."""
    rows = (
        await db.execute(
            select(EmployeeProfile, User)
            .join(User, EmployeeProfile.user_id == User.id)
            .join(Role, User.role_id == Role.id)
            .where(
                EmployeeProfile.organization_id == organization_id,
                EmployeeProfile.branch_id == branch.id,
                User.is_active.is_(True),
                Role.name == ROLE_EMPLOYEE,
                EmployeeProfile.is_on_leave.is_(False),
                EmployeeProfile.availability_status == "available",
            )
            .order_by(EmployeeProfile.id.asc())
            .with_for_update()
        )
    ).all()

    eligible: list[tuple[int, datetime, str, EmployeeProfile, int]] = []
    min_dt = datetime.min.replace(tzinfo=UTC)
    for emp, user in rows:
        open_leads, pending_fu = await _compute_caller_workload(db, emp.user_id)
        workload = open_leads + pending_fu
        cap = emp.max_load_cap if emp.max_load_cap is not None else branch.default_caller_load_cap
        if workload >= cap:
            continue
        last_assigned = emp.last_call_assigned_at or min_dt
        if last_assigned.tzinfo is None:
            last_assigned = last_assigned.replace(tzinfo=UTC)
        eligible.append((workload, last_assigned, user.id, emp, cap))

    if not eligible:
        return None

    eligible.sort(key=lambda item: (item[0], item[1], item[2]))
    workload, _, _, winner_emp, winner_cap = eligible[0]
    winner_emp.last_call_assigned_at = utc_now()

    team_id = (
        await db.execute(
            select(TeamMember.team_id)
            .where(TeamMember.user_id == winner_emp.user_id, TeamMember.organization_id == organization_id)
            .limit(1)
        )
    ).scalar_one_or_none()
    return winner_emp, team_id, workload, winner_cap


async def _notify_routing_stakeholders(
    db: AsyncSession,
    *,
    organization_id: str,
    branch_id: str,
    team_id: str | None,
    caller_user_id: str | None,
    lead_id: str,
    title: str,
    body: str,
    event_type: str,
) -> list[tuple[str, str | None, str | None, str, str]]:
    """Create in-app notifications for caller, team leader, and branch managers."""
    recipient_ids: list[str] = []
    if caller_user_id:
        recipient_ids.append(caller_user_id)

    if team_id:
        tl_id = (
            await db.execute(select(Team.leader_user_id).where(Team.id == team_id))
        ).scalar_one_or_none()
        if tl_id and tl_id not in recipient_ids:
            recipient_ids.append(tl_id)

    manager_ids = (
        await db.execute(
            select(User.id)
            .join(Role, User.role_id == Role.id)
            .where(
                User.organization_id == organization_id,
                User.branch_id == branch_id,
                User.is_active.is_(True),
                Role.name == ROLE_BRANCH_ADMIN,
            )
        )
    ).scalars().all()
    for mid in manager_ids:
        if mid not in recipient_ids:
            recipient_ids.append(mid)

    ws_targets: list[tuple[str, str | None, str | None, str, str]] = []
    for uid in recipient_ids:
        notif = Notification(
            organization_id=organization_id,
            branch_id=branch_id,
            user_id=uid,
            event_type=event_type,
            title=title,
            body=body,
            entity_type="lead",
            entity_id=lead_id,
        )
        db.add(notif)
        ws_targets.append((organization_id, branch_id, team_id, uid, notif.id))
    return ws_targets


async def _publish_ws_notifications(
    targets: list[tuple[str, str | None, str | None, str, str]],
    *,
    event_type: str,
    lead_id: str,
    title: str,
    body: str,
) -> None:
    for org_id, br_id, tm_id, uid, notif_id in targets:
        await publish_event(
            organization_id=org_id,
            branch_id=br_id,
            team_id=tm_id,
            user_id=uid,
            event_type=event_type,
            payload={"lead_id": lead_id, "notification_id": notif_id, "title": title, "body": body},
        )


async def intake_public_enquiry(
    db: AsyncSession,
    payload: PublicEnquiryRequest,
    *,
    client_ip: str | None,
) -> PublicEnquiryResponse:
    if payload.website_hp.strip():
        raise ValidationDomainError("Invalid enquiry submission")

    await _check_public_rate_limit(f"rl:pub_ip:{client_ip or 'unknown'}", limit=10, window_seconds=60)
    phone_e164 = normalize_e164(payload.phone)
    phone_hash = hashlib.sha256(phone_e164.encode("utf-8")).hexdigest()[:16]
    await _check_public_rate_limit(f"rl:pub_phone:{phone_hash}", limit=5, window_seconds=3600)

    org = (
        await db.execute(
            select(Organization).where(
                Organization.slug == payload.organization_slug.strip().lower(),
                Organization.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if not org:
        raise NotFoundError("Studio workspace not found")

    safe_name = sanitize_import_text(payload.name)
    safe_goal = sanitize_import_text(payload.goal)
    safe_loc = sanitize_import_text(payload.location)
    now = utc_now()

    customer = (
        await db.execute(
            select(Customer).where(
                Customer.organization_id == org.id,
                Customer.phone_e164 == phone_e164,
            )
        )
    ).scalar_one_or_none()

    if customer:
        existing_open_lead = (
            await db.execute(
                select(Lead)
                .where(
                    Lead.organization_id == org.id,
                    Lead.customer_id == customer.id,
                    Lead.status.notin_(CLOSED_LEAD_STATUSES),
                )
                .order_by(Lead.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing_open_lead:
            db.add(
                LeadActivity(
                    organization_id=org.id,
                    branch_id=existing_open_lead.branch_id,
                    lead_id=existing_open_lead.id,
                    customer_id=customer.id,
                    actor_user_id=None,
                    activity_type="returning_enquiry",
                    summary=f"Returning enquiry from web form: {safe_goal} ({safe_loc})",
                    metadata_json={"age": payload.age, "goal": safe_goal, "location": safe_loc},
                )
            )
            ws_targets = await _notify_routing_stakeholders(
                db,
                organization_id=org.id,
                branch_id=existing_open_lead.branch_id,
                team_id=existing_open_lead.team_id,
                caller_user_id=existing_open_lead.assigned_to_user_id,
                lead_id=existing_open_lead.id,
                title="Returning Trial Enquiry",
                body=f"{customer.full_name} submitted a repeat enquiry for {safe_goal}.",
                event_type="lead.assigned",
            )
            await db.commit()
            await _publish_ws_notifications(
                ws_targets,
                event_type="lead.assigned",
                lead_id=existing_open_lead.id,
                title="Returning Trial Enquiry",
                body=f"{customer.full_name} submitted a repeat enquiry for {safe_goal}.",
            )
            return PublicEnquiryResponse(status="received", reference_id=existing_open_lead.id)
    else:
        customer = Customer(
            organization_id=org.id,
            full_name=safe_name,
            phone_e164=phone_e164,
            company=safe_goal,
            city=safe_loc,
        )
        db.add(customer)
        await db.flush()

    branch, dist_km, geo, is_unmatched = await select_nearest_branch(db, org.id, safe_loc)

    assigned_user_id: str | None = None
    team_id: str | None = None
    assignment_status = "assigned"
    reason_summary = ""

    if is_unmatched:
        assignment_status = "queued_unmatched"
        reason_summary = (
            f"Location '{safe_loc}' could not be matched within studio radius; "
            f"queued in default studio {branch.name} for manager placement."
        )
    else:
        alloc = await allocate_caller_with_lock(db, org.id, branch)
        if alloc:
            winner_emp, team_id, prev_load, cap = alloc
            assigned_user_id = winner_emp.user_id
            assignment_status = "assigned"
            reason_summary = (
                f"Auto-assigned to nearest studio {branch.name} ({dist_km:.1f} km from {geo.matched_area if geo else safe_loc}) "
                f"with lightest workload ({prev_load}/{cap})."
            )
        else:
            assignment_status = "queued_at_cap"
            reason_summary = (
                f"Matched nearest studio {branch.name} ({dist_km:.1f} km), but all active callers "
                f"are at load cap or on leave; queued for auto-assignment."
            )

    lead = Lead(
        organization_id=org.id,
        branch_id=branch.id,
        team_id=team_id,
        customer_id=customer.id,
        assigned_to_user_id=assigned_user_id,
        source="website_form",
        status="New",
        priority="high" if safe_goal.lower() == "franchise enquiry" else "medium",
        age=payload.age,
        goal=safe_goal,
        location_input=safe_loc,
        pincode=geo.pincode if geo else None,
        matched_lat=geo.latitude if geo else None,
        matched_lng=geo.longitude if geo else None,
        assignment_status=assignment_status,
        consent_given=True,
        consent_at=now,
        notes=f"Goal: {safe_goal} | Location: {safe_loc}",
    )
    db.add(lead)
    await db.flush()

    db.add(
        LeadActivity(
            organization_id=org.id,
            branch_id=branch.id,
            lead_id=lead.id,
            customer_id=customer.id,
            actor_user_id=None,
            activity_type="lead_routed",
            summary=reason_summary,
            metadata_json={
                "assignment_status": assignment_status,
                "branch_code": branch.code,
                "distance_km": dist_km,
            },
        )
    )

    notif_title = "New Trial Lead Assigned" if assigned_user_id else "New Lead Queued in Studio"
    ws_targets = await _notify_routing_stakeholders(
        db,
        organization_id=org.id,
        branch_id=branch.id,
        team_id=team_id,
        caller_user_id=assigned_user_id,
        lead_id=lead.id,
        title=notif_title,
        body=f"{safe_name} ({safe_goal}) — {reason_summary}",
        event_type="lead.assigned",
    )
    await db.commit()
    await _publish_ws_notifications(
        ws_targets,
        event_type="lead.assigned",
        lead_id=lead.id,
        title=notif_title,
        body=f"{safe_name} ({safe_goal}) — {reason_summary}",
    )
    return PublicEnquiryResponse(status="received", reference_id=lead.id)


async def drain_queued_leads_for_branch(
    db: AsyncSession, organization_id: str, branch_id: str
) -> int:
    """Automatically assign queued_at_cap leads when caller capacity frees up."""
    branch = (
        await db.execute(
            select(Branch).where(
                Branch.id == branch_id,
                Branch.organization_id == organization_id,
                Branch.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if not branch:
        return 0

    queued = (
        await db.execute(
            select(Lead)
            .where(
                Lead.organization_id == organization_id,
                Lead.branch_id == branch_id,
                Lead.assignment_status == "queued_at_cap",
                Lead.assigned_to_user_id.is_(None),
            )
            .order_by(Lead.created_at.asc())
        )
    ).scalars().all()

    assigned_count = 0
    ws_all: list[tuple[str, str | None, str | None, str, str]] = []
    for lead in queued:
        alloc = await allocate_caller_with_lock(db, organization_id, branch)
        if not alloc:
            break
        winner_emp, team_id, prev_load, cap = alloc
        lead.assigned_to_user_id = winner_emp.user_id
        lead.team_id = team_id
        lead.assignment_status = "assigned"
        db.add(
            LeadActivity(
                organization_id=organization_id,
                branch_id=branch_id,
                lead_id=lead.id,
                customer_id=lead.customer_id,
                actor_user_id=None,
                activity_type="lead_auto_drained",
                summary=f"Auto-assigned from branch cap queue (workload {prev_load}/{cap}).",
            )
        )
        ws_targets = await _notify_routing_stakeholders(
            db,
            organization_id=organization_id,
            branch_id=branch_id,
            team_id=team_id,
            caller_user_id=winner_emp.user_id,
            lead_id=lead.id,
            title="Queued Lead Assigned",
            body=f"Capacity opened in {branch.name}; lead auto-assigned to you.",
            event_type="lead.assigned",
        )
        ws_all.extend(ws_targets)
        assigned_count += 1

    if assigned_count > 0:
        await db.flush()
    return assigned_count
