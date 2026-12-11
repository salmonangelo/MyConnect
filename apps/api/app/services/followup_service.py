from datetime import UTC

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext
from app.core.errors import ForbiddenError, NotFoundError, ValidationDomainError
from app.core.permissions import ROLE_EMPLOYEE, ROLE_SUPER_ADMIN
from app.models.auth import User
from app.models.base import utc_now
from app.models.crm import Customer, LeadActivity
from app.models.operations import AuditLog, FollowUp, Notification
from app.models.organization import TeamMember
from app.repositories.scope import apply_tenant_scope
from app.schemas.operations import (
    AuditLogResponse,
    FollowUpCreate,
    FollowUpResponse,
    FollowUpUpdate,
    NotificationResponse,
)
from app.services.crm_service import get_lead_in_scope


def _build_followup_response(
    fu: FollowUp,
    customer_name: str | None,
    customer_phone_e164: str | None,
    assigned_to_name: str | None,
) -> FollowUpResponse:
    return FollowUpResponse(
        id=fu.id,
        organization_id=fu.organization_id,
        branch_id=fu.branch_id,
        team_id=fu.team_id,
        lead_id=fu.lead_id,
        customer_id=fu.customer_id,
        customer_name=customer_name,
        customer_phone_e164=customer_phone_e164,
        assigned_to_user_id=fu.assigned_to_user_id,
        assigned_to_name=assigned_to_name,
        created_by_user_id=fu.created_by_user_id,
        title=fu.title,
        notes=fu.notes,
        due_at=fu.due_at,
        status=fu.status,
        reminder_sent_at=fu.reminder_sent_at,
        completed_at=fu.completed_at,
        created_at=fu.created_at,
    )


async def _serialize_followup(db: AsyncSession, fu: FollowUp) -> FollowUpResponse:
    cust = (
        await db.execute(select(Customer.full_name, Customer.phone_e164).where(Customer.id == fu.customer_id))
    ).first()
    assignee = (
        await db.execute(select(User.full_name).where(User.id == fu.assigned_to_user_id))
    ).scalar_one_or_none()
    return _build_followup_response(
        fu,
        cust[0] if cust else None,
        cust[1] if cust else None,
        assignee,
    )


async def list_followups(
    db: AsyncSession,
    actor: ActorContext,
    *,
    status: str | None = None,
    branch_id: str | None = None,
) -> list[FollowUpResponse]:
    stmt = (
        select(FollowUp, Customer.full_name, Customer.phone_e164, User.full_name)
        .outerjoin(Customer, FollowUp.customer_id == Customer.id)
        .outerjoin(User, FollowUp.assigned_to_user_id == User.id)
    )
    stmt = apply_tenant_scope(
        stmt,
        FollowUp,
        actor,
        owner_column="assigned_to_user_id",
    )
    if branch_id and actor.role == ROLE_SUPER_ADMIN:
        stmt = stmt.where(FollowUp.branch_id == branch_id)
    if status:
        stmt = stmt.where(FollowUp.status == status)

    rows = (await db.execute(stmt.order_by(FollowUp.due_at.asc()).limit(200))).all()
    return [
        _build_followup_response(fu, cust_name, cust_phone, assignee_name)
        for fu, cust_name, cust_phone, assignee_name in rows
    ]


async def create_followup(
    db: AsyncSession, actor: ActorContext, payload: FollowUpCreate
) -> FollowUpResponse:
    lead, customer = await get_lead_in_scope(db, actor, payload.lead_id)

    assignee_id = payload.assigned_to_user_id or actor.user_id
    if actor.role == ROLE_EMPLOYEE and assignee_id != actor.user_id:
        raise ForbiddenError("Employees cannot assign follow-ups to other users")

    team_id = lead.team_id
    if assignee_id != actor.user_id:
        target = (
            await db.execute(
                select(User).where(
                    User.id == assignee_id,
                    User.organization_id == actor.organization_id,
                    User.branch_id == lead.branch_id,
                    User.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
        if not target:
            raise ValidationDomainError("Assignee must be an active user in the same branch")
        team_id = (
            await db.execute(
                select(TeamMember.team_id)
                .where(TeamMember.user_id == target.id, TeamMember.organization_id == actor.organization_id)
                .limit(1)
            )
        ).scalar_one_or_none()
        if actor.role == "team_leader" and team_id not in actor.team_ids:
            raise ForbiddenError("Team Leader can only assign follow-ups within their team")

    due_at = payload.due_at
    if due_at.tzinfo is None:
        due_at = due_at.replace(tzinfo=UTC)

    now = utc_now()
    initial_status = "Overdue" if due_at < now else "Pending"
    fu = FollowUp(
        organization_id=actor.organization_id,
        branch_id=lead.branch_id,
        team_id=team_id,
        lead_id=lead.id,
        customer_id=customer.id,
        assigned_to_user_id=assignee_id,
        created_by_user_id=actor.user_id,
        title=payload.title.strip(),
        notes=payload.notes,
        due_at=due_at,
        status=initial_status,
    )
    db.add(fu)
    await db.flush()

    db.add(
        LeadActivity(
            organization_id=actor.organization_id,
            branch_id=lead.branch_id,
            lead_id=lead.id,
            customer_id=customer.id,
            actor_user_id=actor.user_id,
            activity_type="followup_scheduled",
            summary=f"Follow-up scheduled: {fu.title}",
        )
    )
    await db.commit()

    try:
        from app.services.realtime_service import publish_event

        await publish_event(
            organization_id=actor.organization_id,
            branch_id=fu.branch_id,
            team_id=fu.team_id,
            user_id=fu.assigned_to_user_id,
            event_type="followup.created",
            payload={"followup_id": fu.id, "title": fu.title, "due_at": fu.due_at.isoformat()},
        )
    except Exception:
        pass

    return await _serialize_followup(db, fu)


async def _get_followup_in_scope(
    db: AsyncSession, actor: ActorContext, followup_id: str
) -> FollowUp:
    stmt = apply_tenant_scope(
        select(FollowUp).where(FollowUp.id == followup_id),
        FollowUp,
        actor,
        owner_column="assigned_to_user_id",
    )
    fu = (await db.execute(stmt)).scalar_one_or_none()
    if not fu:
        raise NotFoundError("Follow-up not found in your permitted scope")
    return fu


async def update_followup(
    db: AsyncSession, actor: ActorContext, followup_id: str, payload: FollowUpUpdate
) -> FollowUpResponse:
    fu = await _get_followup_in_scope(db, actor, followup_id)
    if payload.title is not None:
        fu.title = payload.title.strip()
    if payload.notes is not None:
        fu.notes = payload.notes
    if payload.due_at is not None:
        due = payload.due_at
        if due.tzinfo is None:
            due = due.replace(tzinfo=UTC)
        fu.due_at = due
    if payload.status is not None:
        fu.status = payload.status
        if payload.status == "Completed":
            fu.completed_at = utc_now()
    await db.commit()
    return await _serialize_followup(db, fu)


async def complete_followup(
    db: AsyncSession, actor: ActorContext, followup_id: str
) -> FollowUpResponse:
    fu = await _get_followup_in_scope(db, actor, followup_id)
    fu.status = "Completed"
    fu.completed_at = utc_now()
    db.add(
        LeadActivity(
            organization_id=fu.organization_id,
            branch_id=fu.branch_id,
            lead_id=fu.lead_id,
            customer_id=fu.customer_id,
            actor_user_id=actor.user_id,
            activity_type="followup_completed",
            summary=f"Follow-up completed: {fu.title}",
        )
    )
    from app.services.routing_service import drain_queued_leads_for_branch

    await drain_queued_leads_for_branch(db, actor.organization_id, fu.branch_id)
    await db.commit()
    return await _serialize_followup(db, fu)


async def reassign_followup(
    db: AsyncSession, actor: ActorContext, followup_id: str, assigned_to_user_id: str
) -> FollowUpResponse:
    if actor.role == ROLE_EMPLOYEE:
        raise ForbiddenError("Employees cannot reassign follow-ups")
    fu = await _get_followup_in_scope(db, actor, followup_id)
    target = (
        await db.execute(
            select(User).where(
                User.id == assigned_to_user_id,
                User.organization_id == actor.organization_id,
                User.branch_id == fu.branch_id,
                User.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if not target:
        raise ValidationDomainError("Assignee must belong to the same branch")
    team_id = (
        await db.execute(
            select(TeamMember.team_id)
            .where(TeamMember.user_id == target.id, TeamMember.organization_id == actor.organization_id)
            .limit(1)
        )
    ).scalar_one_or_none()
    if actor.role == "team_leader" and target.id != actor.user_id and team_id not in actor.team_ids:
        raise ForbiddenError("Team Leader can only reassign follow-ups within their team")
    fu.assigned_to_user_id = target.id
    fu.team_id = team_id
    await db.commit()
    return await _serialize_followup(db, fu)


async def process_due_and_overdue_followups(db: AsyncSession) -> dict[str, int]:
    """Scan Pending/Due follow-ups, mark Due/Overdue, and generate reminder notifications."""
    now = utc_now()
    due_rows = (
        await db.execute(
            select(FollowUp).where(
                FollowUp.status.in_(["Pending", "Due"]),
                FollowUp.due_at <= now,
            )
        )
    ).scalars().all()

    due_marked = 0
    overdue_marked = 0
    events_to_emit: list[tuple[FollowUp, Notification]] = []

    for fu in due_rows:
        due_utc = fu.due_at.replace(tzinfo=UTC) if fu.due_at.tzinfo is None else fu.due_at
        if (now - due_utc).total_seconds() >= 900:  # > 15 mins past due -> Overdue
            if fu.status != "Overdue":
                fu.status = "Overdue"
                overdue_marked += 1
        elif fu.status == "Pending":
            fu.status = "Due"
            due_marked += 1

        if fu.reminder_sent_at is None:
            fu.reminder_sent_at = now
            notif = Notification(
                organization_id=fu.organization_id,
                branch_id=fu.branch_id,
                user_id=fu.assigned_to_user_id,
                event_type="followup.due",
                title="Follow-up Reminder Due",
                body=f"{fu.title} is due now.",
                entity_type="follow_up",
                entity_id=fu.id,
            )
            db.add(notif)
            events_to_emit.append((fu, notif))

    await db.commit()

    if events_to_emit:
        try:
            from app.services.realtime_service import publish_event

            for fu, notif in events_to_emit:
                await publish_event(
                    organization_id=fu.organization_id,
                    branch_id=fu.branch_id,
                    team_id=fu.team_id,
                    user_id=fu.assigned_to_user_id,
                    event_type="followup.due",
                    payload={"followup_id": fu.id, "title": fu.title, "notification_id": notif.id},
                )
                await publish_event(
                    organization_id=fu.organization_id,
                    branch_id=fu.branch_id,
                    team_id=fu.team_id,
                    user_id=fu.assigned_to_user_id,
                    event_type="notification.created",
                    payload={"notification_id": notif.id, "title": notif.title, "body": notif.body},
                )
        except Exception:
            pass

    return {"due_marked": due_marked, "overdue_marked": overdue_marked, "reminders_sent": len(events_to_emit)}


async def list_notifications(db: AsyncSession, actor: ActorContext) -> list[NotificationResponse]:
    rows = (
        await db.execute(
            select(Notification)
            .where(
                Notification.organization_id == actor.organization_id,
                Notification.user_id == actor.user_id,
            )
            .order_by(Notification.created_at.desc())
            .limit(50)
        )
    ).scalars().all()
    return [
        NotificationResponse(
            id=n.id,
            event_type=n.event_type,
            title=n.title,
            body=n.body,
            entity_type=n.entity_type,
            entity_id=n.entity_id,
            is_read=n.is_read,
            created_at=n.created_at,
        )
        for n in rows
    ]


async def mark_notification_read(
    db: AsyncSession, actor: ActorContext, notification_id: str
) -> dict[str, str]:
    n = (
        await db.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.user_id == actor.user_id,
                Notification.organization_id == actor.organization_id,
            )
        )
    ).scalar_one_or_none()
    if not n:
        raise NotFoundError("Notification not found")
    n.is_read = True
    await db.commit()
    return {"status": "read"}


async def mark_all_notifications_read(db: AsyncSession, actor: ActorContext) -> dict[str, str]:
    await db.execute(
        update(Notification)
        .where(Notification.user_id == actor.user_id, Notification.is_read.is_(False))
        .values(is_read=True)
    )
    await db.commit()
    return {"status": "all_read"}


async def list_audit_logs(
    db: AsyncSession, actor: ActorContext, action: str | None = None
) -> list[AuditLogResponse]:
    if actor.role != ROLE_SUPER_ADMIN:
        raise ForbiddenError("Only Super Admin may inspect organization audit logs")
    stmt = select(AuditLog).where(AuditLog.organization_id == actor.organization_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    rows = (await db.execute(stmt.order_by(AuditLog.created_at.desc()).limit(200))).scalars().all()

    actor_ids = {r.actor_user_id for r in rows if r.actor_user_id}
    actor_names: dict[str, str] = {}
    if actor_ids:
        actor_rows = (
            await db.execute(select(User.id, User.full_name).where(User.id.in_(actor_ids)))
        ).all()
        actor_names = {uid: name for uid, name in actor_rows}

    results: list[AuditLogResponse] = []
    for r in rows:
        results.append(
            AuditLogResponse(
                id=r.id,
                organization_id=r.organization_id,
                branch_id=r.branch_id,
                actor_user_id=r.actor_user_id,
                actor_name=actor_names.get(r.actor_user_id) if r.actor_user_id else None,
                action=r.action,
                resource_type=r.resource_type,
                resource_id=r.resource_id,
                status=r.status,
                ip_address=r.ip_address,
                metadata_json=r.metadata_json,
                created_at=r.created_at,
            )
        )
    return results
