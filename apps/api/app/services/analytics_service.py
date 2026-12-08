from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext
from app.core.permissions import (
    ROLE_BRANCH_ADMIN,
    ROLE_EMPLOYEE,
    ROLE_SUPER_ADMIN,
    ROLE_TEAM_LEADER,
)
from app.models.auth import EmployeeProfile, Role, User
from app.models.crm import Lead
from app.models.operations import FollowUp
from app.models.organization import Branch, TeamMember
from app.models.telephony import Call
from app.repositories.scope import apply_tenant_scope
from app.schemas.analytics import (
    AnalyticsSummaryResponse,
    BranchMetricItem,
    EmployeePerformanceItem,
    FunnelItem,
)
from app.services.csv_security import rows_to_safe_csv_bytes


def _normalize_dt_bounds(
    date_from: datetime | None, date_to: datetime | None
) -> tuple[datetime | None, datetime | None]:
    if date_from and date_from.tzinfo is None:
        date_from = date_from.replace(tzinfo=UTC)
    if date_to and date_to.tzinfo is None:
        date_to = date_to.replace(tzinfo=UTC)
    return date_from, date_to


async def get_analytics_summary(
    db: AsyncSession,
    actor: ActorContext,
    *,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    branch_id: str | None = None,
) -> AnalyticsSummaryResponse:
    df, dt = _normalize_dt_bounds(date_from, date_to)

    # 1. Branch & Employee Counts in scope
    b_stmt = select(Branch).where(Branch.organization_id == actor.organization_id, Branch.is_active.is_(True))
    if actor.role == ROLE_SUPER_ADMIN and branch_id:
        b_stmt = b_stmt.where(Branch.id == branch_id)
    elif actor.role != ROLE_SUPER_ADMIN:
        if actor.branch_id:
            b_stmt = b_stmt.where(Branch.id == actor.branch_id)
        else:
            b_stmt = b_stmt.where(Branch.id == "__none__")
    branches = (await db.execute(b_stmt.order_by(Branch.name.asc()))).scalars().all()
    branch_map = {b.id: b for b in branches}

    u_stmt = (
        select(User, EmployeeProfile)
        .join(Role, User.role_id == Role.id)
        .outerjoin(EmployeeProfile, EmployeeProfile.user_id == User.id)
        .where(
            User.organization_id == actor.organization_id,
            User.is_active.is_(True),
            Role.name.in_(["employee", "team_leader"]),
        )
    )
    if actor.role == ROLE_SUPER_ADMIN and branch_id:
        u_stmt = u_stmt.where(User.branch_id == branch_id)
    elif actor.role == ROLE_BRANCH_ADMIN:
        u_stmt = u_stmt.where(User.branch_id == actor.branch_id)
    elif actor.role == ROLE_TEAM_LEADER:
        member_ids = (
            await db.execute(select(TeamMember.user_id).where(TeamMember.team_id.in_(actor.team_ids)))
        ).scalars().all() if actor.team_ids else []
        u_stmt = u_stmt.where(User.id.in_(set(member_ids) | {actor.user_id}))
    elif actor.role == ROLE_EMPLOYEE:
        u_stmt = u_stmt.where(User.id == actor.user_id)

    emp_rows = (await db.execute(u_stmt)).all()

    # 2. Leads aggregation
    lead_stmt = apply_tenant_scope(select(Lead), Lead, actor, owner_column="assigned_to_user_id")
    if actor.role == ROLE_SUPER_ADMIN and branch_id:
        lead_stmt = lead_stmt.where(Lead.branch_id == branch_id)
    if df:
        lead_stmt = lead_stmt.where(Lead.created_at >= df)
    if dt:
        lead_stmt = lead_stmt.where(Lead.created_at <= dt)
    leads = (await db.execute(lead_stmt)).scalars().all()

    total_leads = len(leads)
    converted_leads = sum(1 for l in leads if l.status == "Converted")
    # Conversion rate formula: converted / eligible leads (excluding Lost due to Invalid Number is documented; here Lost/Not Interested stay in eligible unless marked Lost from Invalid Number, or simply total_leads > 0)
    eligible_leads = total_leads
    conversion_rate_pct = round((converted_leads / eligible_leads) * 100, 2) if eligible_leads else 0.0

    funnel_counts: dict[str, int] = {}
    for l in leads:
        funnel_counts[l.status] = funnel_counts.get(l.status, 0) + 1
    lead_funnel = [FunnelItem(status=k, count=v) for k, v in funnel_counts.items()]

    # 3. Calls aggregation (strictly separating total calls vs connected/answered calls)
    call_stmt = apply_tenant_scope(select(Call), Call, actor, owner_column="employee_user_id")
    if actor.role == ROLE_SUPER_ADMIN and branch_id:
        call_stmt = call_stmt.where(Call.branch_id == branch_id)
    if df:
        call_stmt = call_stmt.where(Call.created_at >= df)
    if dt:
        call_stmt = call_stmt.where(Call.created_at <= dt)
    calls = (await db.execute(call_stmt)).scalars().all()

    total_calls = len(calls)
    incoming_calls = sum(1 for c in calls if c.direction == "incoming")
    outgoing_calls = sum(1 for c in calls if c.direction == "outgoing")
    answered_calls = sum(1 for c in calls if c.status in ("connected", "completed"))
    missed_calls = sum(1 for c in calls if c.status == "missed")
    busy_calls = sum(1 for c in calls if c.status == "busy")
    failed_calls = sum(1 for c in calls if c.status == "failed")
    no_answer_calls = sum(1 for c in calls if c.status == "no_answer")
    total_call_duration_seconds = sum(c.duration_seconds for c in calls)

    # 4. Follow-ups aggregation
    fu_stmt = apply_tenant_scope(select(FollowUp), FollowUp, actor, owner_column="assigned_to_user_id")
    if actor.role == ROLE_SUPER_ADMIN and branch_id:
        fu_stmt = fu_stmt.where(FollowUp.branch_id == branch_id)
    if df:
        fu_stmt = fu_stmt.where(FollowUp.created_at >= df)
    if dt:
        fu_stmt = fu_stmt.where(FollowUp.created_at <= dt)
    followups = (await db.execute(fu_stmt)).scalars().all()

    total_followups = len(followups)
    completed_followups = sum(1 for f in followups if f.status == "Completed")
    pending_followups = sum(1 for f in followups if f.status in ("Pending", "Due"))
    overdue_followups = sum(1 for f in followups if f.status == "Overdue")
    followup_completion_rate_pct = (
        round((completed_followups / total_followups) * 100, 2) if total_followups else 0.0
    )

    # 5. Branch Comparison (Super Admin sees all branches; Branch Admin sees own branch; TL/Emp empty)
    branch_comparison: list[BranchMetricItem] = []
    if actor.role in (ROLE_SUPER_ADMIN, ROLE_BRANCH_ADMIN):
        for b in branches:
            b_leads = [l for l in leads if l.branch_id == b.id]
            b_conv = sum(1 for l in b_leads if l.status == "Converted")
            b_calls = [c for c in calls if c.branch_id == b.id]
            b_conn = sum(1 for c in b_calls if c.status in ("connected", "completed"))
            b_dur = sum(c.duration_seconds for c in b_calls)
            branch_comparison.append(
                BranchMetricItem(
                    branch_id=b.id,
                    branch_name=b.name,
                    branch_code=b.code,
                    total_leads=len(b_leads),
                    converted_leads=b_conv,
                    conversion_rate_pct=round((b_conv / len(b_leads)) * 100, 2) if b_leads else 0.0,
                    total_calls=len(b_calls),
                    connected_calls=b_conn,
                    total_duration_seconds=b_dur,
                )
            )

    # 6. Employee Performance
    employee_performance: list[EmployeePerformanceItem] = []
    for u, emp_prof in emp_rows:
        u_leads = [l for l in leads if l.assigned_to_user_id == u.id]
        u_conv = sum(1 for l in u_leads if l.status == "Converted")
        u_calls = [c for c in calls if c.employee_user_id == u.id]
        u_conn = sum(1 for c in u_calls if c.status in ("connected", "completed"))
        u_dur = sum(c.duration_seconds for c in u_calls)
        u_pend_fu = sum(1 for f in followups if f.assigned_to_user_id == u.id and f.status in ("Pending", "Due", "Overdue"))
        b_obj = branch_map.get(u.branch_id or "")
        employee_performance.append(
            EmployeePerformanceItem(
                user_id=u.id,
                full_name=u.full_name,
                extension=emp_prof.extension if emp_prof else None,
                branch_name=b_obj.name if b_obj else None,
                assigned_leads=len(u_leads),
                converted_leads=u_conv,
                total_calls=len(u_calls),
                connected_calls=u_conn,
                total_duration_seconds=u_dur,
                pending_followups=u_pend_fu,
            )
        )

    return AnalyticsSummaryResponse(
        scope_role=actor.role,
        total_branches=len(branches),
        total_employees=len(emp_rows),
        total_leads=total_leads,
        eligible_leads=eligible_leads,
        converted_leads=converted_leads,
        conversion_rate_pct=conversion_rate_pct,
        total_calls=total_calls,
        incoming_calls=incoming_calls,
        outgoing_calls=outgoing_calls,
        answered_calls=answered_calls,
        missed_calls=missed_calls,
        busy_calls=busy_calls,
        failed_calls=failed_calls,
        no_answer_calls=no_answer_calls,
        total_call_duration_seconds=total_call_duration_seconds,
        total_followups=total_followups,
        completed_followups=completed_followups,
        pending_followups=pending_followups,
        overdue_followups=overdue_followups,
        followup_completion_rate_pct=followup_completion_rate_pct,
        lead_funnel=lead_funnel,
        branch_comparison=branch_comparison,
        employee_performance=employee_performance,
    )


async def export_analytics_csv(
    db: AsyncSession,
    actor: ActorContext,
    *,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    branch_id: str | None = None,
) -> bytes:
    summary = await get_analytics_summary(
        db, actor, date_from=date_from, date_to=date_to, branch_id=branch_id
    )
    headers = [
        "Employee",
        "Extension",
        "Branch",
        "Assigned Leads",
        "Converted Leads",
        "Total Calls",
        "Connected Calls",
        "Call Duration (sec)",
        "Pending Follow-ups",
    ]
    rows = [
        [
            item.full_name,
            item.extension or "",
            item.branch_name or "",
            item.assigned_leads,
            item.converted_leads,
            item.total_calls,
            item.connected_calls,
            item.total_duration_seconds,
            item.pending_followups,
        ]
        for item in summary.employee_performance
    ]
    return rows_to_safe_csv_bytes(headers, rows)
