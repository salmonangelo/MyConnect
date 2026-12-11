from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext
from app.core.errors import ForbiddenError, NotFoundError, ValidationDomainError
from app.core.permissions import (
    ROLE_EMPLOYEE,
    ROLE_SUPER_ADMIN,
    ROLE_TEAM_LEADER,
)
from app.core.phone import normalize_e164
from app.models.auth import User
from app.models.base import utc_now
from app.models.crm import Customer, Lead, LeadActivity
from app.models.operations import FollowUp
from app.models.organization import Branch, TeamMember
from app.models.telephony import Call, CallDisposition
from app.repositories.scope import apply_tenant_scope, resolve_branch_id_for_write
from app.schemas.crm import (
    CustomerDetailResponse,
    CustomerResponse,
    LeadAssignRequest,
    LeadCreate,
    LeadResponse,
    LeadUpdate,
    PaginatedLeadsResponse,
    TimelineItemResponse,
)
from app.services.audit_service import write_audit_log
from app.services.csv_security import sanitize_import_text


def _build_lead_response(
    lead: Lead,
    customer: Customer,
    branch_name: str | None,
    assigned_name: str | None,
) -> LeadResponse:
    return LeadResponse(
        id=lead.id,
        organization_id=lead.organization_id,
        branch_id=lead.branch_id,
        branch_name=branch_name,
        team_id=lead.team_id,
        customer_id=customer.id,
        customer_name=customer.full_name,
        customer_phone_e164=customer.phone_e164,
        customer_email=customer.email,
        customer_company=customer.company,
        customer_city=customer.city,
        assigned_to_user_id=lead.assigned_to_user_id,
        assigned_to_name=assigned_name,
        source=lead.source,
        status=lead.status,
        priority=lead.priority,
        age=lead.age,
        goal=lead.goal,
        location_input=lead.location_input,
        pincode=lead.pincode,
        assignment_status=lead.assignment_status,
        consent_given=lead.consent_given,
        consent_at=lead.consent_at,
        do_not_call=customer.do_not_call,
        first_called_at=lead.first_called_at,
        notes=lead.notes,
        last_contacted_at=lead.last_contacted_at,
        converted_at=lead.converted_at,
        created_at=lead.created_at,
        updated_at=lead.updated_at,
    )


async def _serialize_lead(db: AsyncSession, lead: Lead, customer: Customer) -> LeadResponse:
    branch_name = (
        await db.execute(select(Branch.name).where(Branch.id == lead.branch_id))
    ).scalar_one_or_none()
    assigned_name = None
    if lead.assigned_to_user_id:
        assigned_name = (
            await db.execute(select(User.full_name).where(User.id == lead.assigned_to_user_id))
        ).scalar_one_or_none()

    return _build_lead_response(lead, customer, branch_name, assigned_name)


async def list_leads(
    db: AsyncSession,
    actor: ActorContext,
    *,
    status: str | None = None,
    priority: str | None = None,
    branch_id: str | None = None,
    assigned_to_user_id: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> PaginatedLeadsResponse:
    base_stmt = (
        select(Lead, Customer)
        .join(Customer, Lead.customer_id == Customer.id)
    )
    base_stmt = apply_tenant_scope(base_stmt, Lead, actor, owner_column="assigned_to_user_id")

    if branch_id and actor.role == ROLE_SUPER_ADMIN:
        base_stmt = base_stmt.where(Lead.branch_id == branch_id)
    if status:
        base_stmt = base_stmt.where(Lead.status == status)
    if priority:
        base_stmt = base_stmt.where(Lead.priority == priority)
    if assigned_to_user_id and actor.role != ROLE_EMPLOYEE:
        base_stmt = base_stmt.where(Lead.assigned_to_user_id == assigned_to_user_id)
    if search:
        like_q = f"%{search.strip()}%"
        base_stmt = base_stmt.where(
            or_(
                Customer.full_name.ilike(like_q),
                Customer.phone_e164.ilike(like_q),
                Customer.company.ilike(like_q),
                Customer.email.ilike(like_q),
            )
        )

    count_stmt = select(func.count()).select_from(base_stmt.subquery())
    total = int((await db.execute(count_stmt)).scalar_one())

    data_stmt = (
        base_stmt.add_columns(Branch.name, User.full_name)
        .outerjoin(Branch, Lead.branch_id == Branch.id)
        .outerjoin(User, Lead.assigned_to_user_id == User.id)
        .order_by(Lead.updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(data_stmt)).all()
    items = [
        _build_lead_response(lead, cust, branch_name, assigned_name)
        for lead, cust, branch_name, assigned_name in rows
    ]
    return PaginatedLeadsResponse(items=items, total=total, page=page, page_size=page_size)


async def get_lead_in_scope(
    db: AsyncSession, actor: ActorContext, lead_id: str
) -> tuple[Lead, Customer]:
    stmt = (
        select(Lead, Customer)
        .join(Customer, Lead.customer_id == Customer.id)
        .where(Lead.id == lead_id)
    )
    stmt = apply_tenant_scope(stmt, Lead, actor, owner_column="assigned_to_user_id")
    row = (await db.execute(stmt)).first()
    if not row:
        raise NotFoundError("Lead not found in your permitted scope")
    return row[0], row[1]


async def get_lead(db: AsyncSession, actor: ActorContext, lead_id: str) -> LeadResponse:
    lead, cust = await get_lead_in_scope(db, actor, lead_id)
    return await _serialize_lead(db, lead, cust)


async def _resolve_assignee(
    db: AsyncSession,
    actor: ActorContext,
    target_user_id: str,
    branch_id: str,
) -> tuple[User, str | None]:
    target = (
        await db.execute(
            select(User).where(
                User.id == target_user_id,
                User.organization_id == actor.organization_id,
                User.branch_id == branch_id,
                User.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if not target:
        raise ValidationDomainError("Assignee must be an active user in the same branch")

    team_id = (
        await db.execute(
            select(TeamMember.team_id).where(TeamMember.user_id == target.id).limit(1)
        )
    ).scalar_one_or_none()

    if actor.role == ROLE_TEAM_LEADER:
        if team_id not in actor.team_ids and target.id != actor.user_id:
            raise ForbiddenError("Team Leader can only assign within their team")

    return target, team_id


async def create_lead(db: AsyncSession, actor: ActorContext, payload: LeadCreate) -> LeadResponse:
    branch_id = resolve_branch_id_for_write(actor, payload.branch_id)
    branch = (
        await db.execute(
            select(Branch).where(Branch.id == branch_id, Branch.organization_id == actor.organization_id)
        )
    ).scalar_one_or_none()
    if not branch:
        raise NotFoundError("Branch not found")

    phone_e164 = normalize_e164(payload.phone)
    alt_e164 = normalize_e164(payload.alternate_phone) if payload.alternate_phone else None

    full_name = sanitize_import_text(payload.full_name) or "Unknown"
    company = sanitize_import_text(payload.company)
    city = sanitize_import_text(payload.city)
    notes = sanitize_import_text(payload.notes)

    customer = (
        await db.execute(
            select(Customer).where(
                Customer.organization_id == actor.organization_id,
                Customer.phone_e164 == phone_e164,
            )
        )
    ).scalar_one_or_none()

    if not customer:
        customer = Customer(
            organization_id=actor.organization_id,
            full_name=full_name,
            phone_e164=phone_e164,
            alternate_phone_e164=alt_e164,
            email=str(payload.email).lower() if payload.email else None,
            company=company,
            city=city,
        )
        db.add(customer)
        await db.flush()

    assigned_user_id = payload.assigned_to_user_id
    team_id: str | None = None
    if assigned_user_id:
        _, team_id = await _resolve_assignee(db, actor, assigned_user_id, branch_id)

    lead = Lead(
        organization_id=actor.organization_id,
        branch_id=branch_id,
        team_id=team_id,
        customer_id=customer.id,
        assigned_to_user_id=assigned_user_id,
        source=sanitize_import_text(payload.source) or "manual",
        status="Assigned" if assigned_user_id else "New",
        priority=payload.priority,
        notes=notes,
    )
    db.add(lead)
    await db.flush()

    db.add(
        LeadActivity(
            organization_id=actor.organization_id,
            branch_id=branch_id,
            lead_id=lead.id,
            customer_id=customer.id,
            actor_user_id=actor.user_id,
            activity_type="lead_created",
            summary=f"Lead created for {customer.full_name}",
        )
    )
    await db.commit()
    return await _serialize_lead(db, lead, customer)


async def update_lead(
    db: AsyncSession, actor: ActorContext, lead_id: str, payload: LeadUpdate
) -> LeadResponse:
    lead, customer = await get_lead_in_scope(db, actor, lead_id)

    if payload.status is not None and payload.status != lead.status:
        old_status = lead.status
        lead.status = payload.status
        if payload.status in ("Converted", "Joined"):
            lead.converted_at = utc_now()
        db.add(
            LeadActivity(
                organization_id=actor.organization_id,
                branch_id=lead.branch_id,
                lead_id=lead.id,
                customer_id=customer.id,
                actor_user_id=actor.user_id,
                activity_type="status_changed",
                summary=f"Status updated from {old_status} to {payload.status}",
            )
        )
        if payload.status in ("Converted", "Joined", "Not Interested", "Not interested", "Lost"):
            from app.services.routing_service import drain_queued_leads_for_branch

            await drain_queued_leads_for_branch(db, actor.organization_id, lead.branch_id)

    if payload.priority is not None:
        lead.priority = payload.priority

    if payload.notes is not None:
        lead.notes = sanitize_import_text(payload.notes)
        db.add(
            LeadActivity(
                organization_id=actor.organization_id,
                branch_id=lead.branch_id,
                lead_id=lead.id,
                customer_id=customer.id,
                actor_user_id=actor.user_id,
                activity_type="note_added",
                summary="Lead notes updated",
            )
        )

    if payload.assigned_to_user_id is not None:
        if actor.role == ROLE_EMPLOYEE:
            raise ForbiddenError("Employees cannot reassign leads")
        _, team_id = await _resolve_assignee(db, actor, payload.assigned_to_user_id, lead.branch_id)
        lead.assigned_to_user_id = payload.assigned_to_user_id
        lead.team_id = team_id
        if lead.status == "New":
            lead.status = "Assigned"
        db.add(
            LeadActivity(
                organization_id=actor.organization_id,
                branch_id=lead.branch_id,
                lead_id=lead.id,
                customer_id=customer.id,
                actor_user_id=actor.user_id,
                activity_type="lead_assigned",
                summary="Lead reassigned",
                metadata_json={"assigned_to_user_id": payload.assigned_to_user_id},
            )
        )

    await db.commit()
    return await _serialize_lead(db, lead, customer)


async def assign_leads(
    db: AsyncSession, actor: ActorContext, payload: LeadAssignRequest
) -> list[LeadResponse]:
    if actor.role == ROLE_EMPLOYEE:
        raise ForbiddenError("Employees cannot assign leads")

    results: list[LeadResponse] = []
    assigned_events: list[tuple[str, str, str | None, str]] = []
    for lead_id in payload.lead_ids:
        lead, customer = await get_lead_in_scope(db, actor, lead_id)
        if lead.assigned_to_user_id and lead.assigned_to_user_id != payload.assigned_to_user_id:
            if not (payload.reason and payload.reason.strip()):
                raise ValidationDomainError("A reason is required when overriding an already-assigned lead")
        target_user, team_id = await _resolve_assignee(
            db, actor, payload.assigned_to_user_id, lead.branch_id
        )
        was_override = lead.assigned_to_user_id is not None
        lead.assigned_to_user_id = target_user.id
        lead.team_id = team_id
        lead.assignment_status = "assigned"
        if lead.status == "New":
            lead.status = "Assigned"
        reason_text = f" (Reason: {payload.reason.strip()})" if payload.reason and payload.reason.strip() else ""
        db.add(
            LeadActivity(
                organization_id=actor.organization_id,
                branch_id=lead.branch_id,
                lead_id=lead.id,
                customer_id=customer.id,
                actor_user_id=actor.user_id,
                activity_type="lead_override_assigned" if was_override else "lead_assigned",
                summary=f"{'Override reassigned' if was_override else 'Assigned'} to {target_user.full_name}{reason_text}",
                metadata_json={"assigned_to_user_id": target_user.id, "reason": payload.reason},
            )
        )
        assigned_events.append((lead.id, lead.branch_id, team_id, target_user.id))
        results.append(await _serialize_lead(db, lead, customer))

    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        branch_id=actor.branch_id,
        actor_user_id=actor.user_id,
        action="leads.assigned",
        resource_type="lead",
        resource_id=payload.lead_ids[0],
        ip_address=actor.ip_address,
        metadata={
            "count": len(payload.lead_ids),
            "assigned_to_user_id": payload.assigned_to_user_id,
            "reason": payload.reason,
        },
    )
    await db.commit()

    # Post-commit real-time notification hook (wired safely if pubsub available)
    try:
        from app.services.realtime_service import publish_event

        for lid, bid, tid, uid in assigned_events:
            await publish_event(
                organization_id=actor.organization_id,
                branch_id=bid,
                team_id=tid,
                user_id=uid,
                event_type="lead.assigned",
                payload={"lead_id": lid, "assigned_to_user_id": uid},
            )
    except Exception:
        pass

    return results


async def list_customers(
    db: AsyncSession, actor: ActorContext, search: str | None = None, page: int = 1, page_size: int = 25
) -> list[CustomerResponse]:
    # Non-super-admins only see customers linked to leads in their scope
    if actor.role == ROLE_SUPER_ADMIN:
        stmt = select(Customer).where(Customer.organization_id == actor.organization_id)
    else:
        lead_sub = apply_tenant_scope(select(Lead.customer_id), Lead, actor).subquery()
        stmt = select(Customer).where(
            Customer.organization_id == actor.organization_id,
            Customer.id.in_(select(lead_sub)),
        )
    if search:
        like_q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Customer.full_name.ilike(like_q),
                Customer.phone_e164.ilike(like_q),
                Customer.company.ilike(like_q),
            )
        )
    stmt = stmt.order_by(Customer.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        CustomerResponse(
            id=c.id,
            organization_id=c.organization_id,
            full_name=c.full_name,
            phone_e164=c.phone_e164,
            alternate_phone_e164=c.alternate_phone_e164,
            email=c.email,
            company=c.company,
            city=c.city,
            notes=c.notes,
            do_not_call=c.do_not_call,
            dnc_reason=c.dnc_reason,
            dnc_marked_at=c.dnc_marked_at,
            created_at=c.created_at,
        )
        for c in rows
    ]


async def get_customer_detail(
    db: AsyncSession, actor: ActorContext, customer_id: str
) -> CustomerDetailResponse:
    cust = (
        await db.execute(
            select(Customer).where(
                Customer.id == customer_id,
                Customer.organization_id == actor.organization_id,
            )
        )
    ).scalar_one_or_none()
    if not cust:
        raise NotFoundError("Customer not found")

    lead_stmt = apply_tenant_scope(
        select(Lead).where(Lead.customer_id == customer_id), Lead, actor
    )
    leads = (await db.execute(lead_stmt.order_by(Lead.created_at.desc()))).scalars().all()
    if actor.role != ROLE_SUPER_ADMIN and not leads:
        raise NotFoundError("Customer not found in your scope")

    lead_responses = [await _serialize_lead(db, l, cust) for l in leads]

    # Build chronological timeline scoped to actor's visible branch/leads
    timeline: list[TimelineItemResponse] = []

    act_stmt = apply_tenant_scope(
        select(LeadActivity).where(LeadActivity.customer_id == customer_id),
        LeadActivity,
        actor,
        owner_column="actor_user_id",
    )
    if actor.role in (ROLE_EMPLOYEE, ROLE_TEAM_LEADER) and leads:
        act_stmt = select(LeadActivity).where(
            LeadActivity.organization_id == actor.organization_id,
            LeadActivity.lead_id.in_([l.id for l in leads]),
        )
    activities = (await db.execute(act_stmt)).scalars().all()
    for a in activities:
        timeline.append(
            TimelineItemResponse(
                id=a.id,
                item_type="activity",
                title=a.activity_type.replace("_", " ").title(),
                summary=a.summary,
                metadata=a.metadata_json,
                created_at=a.created_at,
            )
        )

    call_stmt = apply_tenant_scope(
        select(Call).where(Call.customer_id == customer_id),
        Call,
        actor,
        owner_column="employee_user_id",
    )
    calls = (await db.execute(call_stmt)).scalars().all()
    for c in calls:
        timeline.append(
            TimelineItemResponse(
                id=c.id,
                item_type="call",
                title=f"{c.direction.title()} Call ({c.status})",
                summary=f"Duration: {c.duration_seconds}s | From {c.from_e164} to {c.to_e164}",
                metadata={"status": c.status, "direction": c.direction, "duration_seconds": c.duration_seconds},
                created_at=c.created_at,
            )
        )
        disp = (
            await db.execute(select(CallDisposition).where(CallDisposition.call_id == c.id))
        ).scalar_one_or_none()
        if disp:
            timeline.append(
                TimelineItemResponse(
                    id=disp.id,
                    item_type="disposition",
                    title=f"Disposition: {disp.disposition}",
                    summary=disp.notes or "No disposition notes",
                    created_at=disp.created_at,
                )
            )

    fu_stmt = apply_tenant_scope(
        select(FollowUp).where(FollowUp.customer_id == customer_id),
        FollowUp,
        actor,
        owner_column="assigned_to_user_id",
    )
    followups = (await db.execute(fu_stmt)).scalars().all()
    for f in followups:
        timeline.append(
            TimelineItemResponse(
                id=f.id,
                item_type="followup",
                title=f"Follow-up ({f.status}): {f.title}",
                summary=f.notes or f"Due at {f.due_at.isoformat()}",
                created_at=f.created_at,
            )
        )

    timeline.sort(key=lambda item: item.created_at, reverse=True)
    return CustomerDetailResponse(
        customer=CustomerResponse(
            id=cust.id,
            organization_id=cust.organization_id,
            full_name=cust.full_name,
            phone_e164=cust.phone_e164,
            alternate_phone_e164=cust.alternate_phone_e164,
            email=cust.email,
            company=cust.company,
            city=cust.city,
            notes=cust.notes,
            do_not_call=cust.do_not_call,
            dnc_reason=cust.dnc_reason,
            dnc_marked_at=cust.dnc_marked_at,
            created_at=cust.created_at,
        ),
        leads=lead_responses,
        timeline=timeline,
    )
