from collections import defaultdict
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext
from app.core.permissions import (
    ROLE_BRANCH_ADMIN,
    ROLE_EMPLOYEE,
    ROLE_SUPER_ADMIN,
    ROLE_TEAM_LEADER,
)
from app.models.auth import EmployeeProfile, Role, User
from app.models.base import utc_now
from app.models.crm import Lead
from app.models.operations import FollowUp
from app.models.organization import Branch, TeamMember
from app.models.telephony import Call, CallDisposition
from app.repositories.scope import apply_tenant_scope
from app.schemas.analytics import (
    AnalyticsSummaryResponse,
    BranchMetricItem,
    EmployeePerformanceItem,
    FunnelItem,
    GoalMetricItem,
)
from app.services.csv_security import rows_to_safe_csv_bytes
from app.services.routing_service import CLOSED_LEAD_STATUSES, OPEN_FOLLOWUP_STATUSES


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

    # 2. Leads aggregation (SQL GROUP BY instead of loading all Lead rows)
    lead_base = apply_tenant_scope(
        select(
            Lead.branch_id,
            Lead.assigned_to_user_id,
            Lead.status,
            Lead.assignment_status,
            Lead.goal,
            func.count(Lead.id),
        ),
        Lead,
        actor,
        owner_column="assigned_to_user_id",
    )
    ttfc_stmt = apply_tenant_scope(
        select(Lead.first_called_at, Lead.created_at),
        Lead,
        actor,
        owner_column="assigned_to_user_id",
    ).where(Lead.first_called_at.is_not(None))
    if actor.role == ROLE_SUPER_ADMIN and branch_id:
        lead_base = lead_base.where(Lead.branch_id == branch_id)
        ttfc_stmt = ttfc_stmt.where(Lead.branch_id == branch_id)
    if df:
        lead_base = lead_base.where(Lead.created_at >= df)
        ttfc_stmt = ttfc_stmt.where(Lead.created_at >= df)
    if dt:
        lead_base = lead_base.where(Lead.created_at <= dt)
        ttfc_stmt = ttfc_stmt.where(Lead.created_at <= dt)

    lead_groups = (
        await db.execute(
            lead_base.group_by(
                Lead.branch_id,
                Lead.assigned_to_user_id,
                Lead.status,
                Lead.assignment_status,
                Lead.goal,
            )
        )
    ).all()
    ttfc_rows = (await db.execute(ttfc_stmt)).all()

    total_leads = 0
    converted_leads = 0
    funnel_counts: dict[str, int] = defaultdict(int)
    goal_counts: dict[str, int] = defaultdict(int)
    queued_unmatched_leads = 0
    queued_at_cap_leads = 0
    branch_leads_cnt: dict[str, int] = defaultdict(int)
    branch_conv_cnt: dict[str, int] = defaultdict(int)
    emp_leads_cnt: dict[str, int] = defaultdict(int)
    emp_conv_cnt: dict[str, int] = defaultdict(int)
    emp_open_leads_cnt: dict[str, int] = defaultdict(int)

    for b_id, assignee_id, status, assign_status, goal, cnt in lead_groups:
        total_leads += cnt
        funnel_counts[status] += cnt
        goal_counts[goal or "General Fitness"] += cnt
        if assign_status == "queued_unmatched":
            queued_unmatched_leads += cnt
        elif assign_status == "queued_at_cap":
            queued_at_cap_leads += cnt
        is_conv = status in ("Converted", "Joined")
        if is_conv:
            converted_leads += cnt
        if b_id:
            branch_leads_cnt[b_id] += cnt
            if is_conv:
                branch_conv_cnt[b_id] += cnt
        if assignee_id:
            emp_leads_cnt[assignee_id] += cnt
            if is_conv:
                emp_conv_cnt[assignee_id] += cnt
            if status not in CLOSED_LEAD_STATUSES:
                emp_open_leads_cnt[assignee_id] += cnt

    eligible_leads = total_leads
    conversion_rate_pct = round((converted_leads / eligible_leads) * 100, 2) if eligible_leads else 0.0
    lead_funnel = [FunnelItem(status=k, count=v) for k, v in funnel_counts.items()]
    leads_by_goal = [GoalMetricItem(goal=k, count=v) for k, v in goal_counts.items()]

    ttfc_minutes: list[float] = []
    for first_called_at, created_at in ttfc_rows:
        if first_called_at and created_at:
            fc = first_called_at.replace(tzinfo=UTC) if first_called_at.tzinfo is None else first_called_at
            cr = created_at.replace(tzinfo=UTC) if created_at.tzinfo is None else created_at
            ttfc_minutes.append(max(0.0, (fc - cr).total_seconds() / 60.0))
    avg_time_to_first_call_minutes = (
        round(sum(ttfc_minutes) / len(ttfc_minutes), 1) if ttfc_minutes else None
    )

    # 3. Calls aggregation (SQL GROUP BY, strictly separating total vs connected/answered calls)
    call_stmt = apply_tenant_scope(
        select(
            Call.branch_id,
            Call.employee_user_id,
            Call.direction,
            Call.status,
            func.count(Call.id),
            func.coalesce(func.sum(Call.duration_seconds), 0),
        ),
        Call,
        actor,
        owner_column="employee_user_id",
    )
    if actor.role == ROLE_SUPER_ADMIN and branch_id:
        call_stmt = call_stmt.where(Call.branch_id == branch_id)
    if df:
        call_stmt = call_stmt.where(Call.created_at >= df)
    if dt:
        call_stmt = call_stmt.where(Call.created_at <= dt)
    call_groups = (
        await db.execute(
            call_stmt.group_by(Call.branch_id, Call.employee_user_id, Call.direction, Call.status)
        )
    ).all()

    total_calls = 0
    incoming_calls = 0
    outgoing_calls = 0
    answered_calls = 0
    missed_calls = 0
    busy_calls = 0
    failed_calls = 0
    no_answer_calls = 0
    total_call_duration_seconds = 0
    branch_calls_cnt: dict[str, int] = defaultdict(int)
    branch_conn_cnt: dict[str, int] = defaultdict(int)
    branch_dur_sum: dict[str, int] = defaultdict(int)
    emp_calls_cnt: dict[str, int] = defaultdict(int)
    emp_conn_cnt: dict[str, int] = defaultdict(int)
    emp_dur_sum: dict[str, int] = defaultdict(int)

    for b_id, emp_id, direction, status, cnt, dur in call_groups:
        dur_int = int(dur or 0)
        total_calls += cnt
        total_call_duration_seconds += dur_int
        if direction == "incoming":
            incoming_calls += cnt
        elif direction == "outgoing":
            outgoing_calls += cnt
        is_conn = status in ("connected", "completed")
        if is_conn:
            answered_calls += cnt
        elif status == "missed":
            missed_calls += cnt
        elif status == "busy":
            busy_calls += cnt
        elif status == "failed":
            failed_calls += cnt
        elif status == "no_answer":
            no_answer_calls += cnt
        if b_id:
            branch_calls_cnt[b_id] += cnt
            branch_dur_sum[b_id] += dur_int
            if is_conn:
                branch_conn_cnt[b_id] += cnt
        if emp_id:
            emp_calls_cnt[emp_id] += cnt
            emp_dur_sum[emp_id] += dur_int
            if is_conn:
                emp_conn_cnt[emp_id] += cnt

    # 3b. AI Calls aggregation (SQL GROUP BY preserving date/branch/tenant filters)
    ai_stmt = apply_tenant_scope(
        select(
            Call.branch_id,
            Call.status,
            Call.disposition_status,
            func.count(Call.id),
        ),
        Call,
        actor,
        owner_column="employee_user_id",
    ).where(Call.is_ai_call.is_(True))
    if actor.role == ROLE_SUPER_ADMIN and branch_id:
        ai_stmt = ai_stmt.where(Call.branch_id == branch_id)
    if df:
        ai_stmt = ai_stmt.where(Call.created_at >= df)
    if dt:
        ai_stmt = ai_stmt.where(Call.created_at <= dt)
    ai_groups = (
        await db.execute(
            ai_stmt.group_by(Call.branch_id, Call.status, Call.disposition_status)
        )
    ).all()

    ai_calls_total = 0
    ai_auto_filled_count = 0
    branch_ai_calls_cnt: dict[str, int] = defaultdict(int)
    for b_id, ai_status, disp_status, cnt in ai_groups:
        ai_calls_total += cnt
        if ai_status == "completed" and disp_status == "completed":
            ai_auto_filled_count += cnt
        if b_id:
            branch_ai_calls_cnt[b_id] += cnt

    today_start = utc_now().replace(hour=0, minute=0, second=0, microsecond=0)
    ai_today_stmt = apply_tenant_scope(
        select(func.count(Call.id)),
        Call,
        actor,
        owner_column="employee_user_id",
    ).where(Call.is_ai_call.is_(True), Call.created_at >= today_start)
    if actor.role == ROLE_SUPER_ADMIN and branch_id:
        ai_today_stmt = ai_today_stmt.where(Call.branch_id == branch_id)
    if df:
        ai_today_stmt = ai_today_stmt.where(Call.created_at >= df)
    if dt:
        ai_today_stmt = ai_today_stmt.where(Call.created_at <= dt)
    ai_calls_today = int((await db.execute(ai_today_stmt)).scalar_one() or 0)
    ai_auto_fill_success_rate_pct = (
        round((ai_auto_filled_count / ai_calls_total) * 100, 1) if ai_calls_total else 0.0
    )

    # 4. Follow-ups aggregation (SQL GROUP BY)
    fu_stmt = apply_tenant_scope(
        select(FollowUp.assigned_to_user_id, FollowUp.status, func.count(FollowUp.id)),
        FollowUp,
        actor,
        owner_column="assigned_to_user_id",
    )
    if actor.role == ROLE_SUPER_ADMIN and branch_id:
        fu_stmt = fu_stmt.where(FollowUp.branch_id == branch_id)
    if df:
        fu_stmt = fu_stmt.where(FollowUp.created_at >= df)
    if dt:
        fu_stmt = fu_stmt.where(FollowUp.created_at <= dt)
    fu_groups = (
        await db.execute(fu_stmt.group_by(FollowUp.assigned_to_user_id, FollowUp.status))
    ).all()

    total_followups = 0
    completed_followups = 0
    pending_followups = 0
    overdue_followups = 0
    emp_pend_fu_cnt: dict[str, int] = defaultdict(int)
    for assignee_id, status, cnt in fu_groups:
        total_followups += cnt
        if status == "Completed":
            completed_followups += cnt
        elif status in ("Pending", "Due"):
            pending_followups += cnt
        elif status == "Overdue":
            overdue_followups += cnt
        if assignee_id and status in OPEN_FOLLOWUP_STATUSES:
            emp_pend_fu_cnt[assignee_id] += cnt

    followup_completion_rate_pct = (
        round((completed_followups / total_followups) * 100, 2) if total_followups else 0.0
    )

    # 4b. Call Dispositions (CSAT) in scope (SQL GROUP BY)
    disp_stmt = apply_tenant_scope(
        select(
            CallDisposition.branch_id,
            CallDisposition.submitted_by_user_id,
            func.count(CallDisposition.satisfaction_score),
            func.coalesce(func.sum(CallDisposition.satisfaction_score), 0),
        ),
        CallDisposition,
        actor,
        owner_column="submitted_by_user_id",
    ).where(CallDisposition.satisfaction_score.is_not(None))
    if actor.role == ROLE_SUPER_ADMIN and branch_id:
        disp_stmt = disp_stmt.where(CallDisposition.branch_id == branch_id)
    if df:
        disp_stmt = disp_stmt.where(CallDisposition.created_at >= df)
    if dt:
        disp_stmt = disp_stmt.where(CallDisposition.created_at <= dt)
    disp_groups = (
        await db.execute(
            disp_stmt.group_by(CallDisposition.branch_id, CallDisposition.submitted_by_user_id)
        )
    ).all()

    total_csat_cnt = 0
    total_csat_sum = 0.0
    branch_csat_cnt: dict[str, int] = defaultdict(int)
    branch_csat_sum: dict[str, float] = defaultdict(float)
    emp_csat_cnt: dict[str, int] = defaultdict(int)
    emp_csat_sum: dict[str, float] = defaultdict(float)
    for b_id, sub_id, cnt, score_sum in disp_groups:
        s_val = float(score_sum or 0)
        total_csat_cnt += cnt
        total_csat_sum += s_val
        if b_id:
            branch_csat_cnt[b_id] += cnt
            branch_csat_sum[b_id] += s_val
        if sub_id:
            emp_csat_cnt[sub_id] += cnt
            emp_csat_sum[sub_id] += s_val

    avg_csat_score = round(total_csat_sum / total_csat_cnt, 2) if total_csat_cnt else None

    # 5. Branch Comparison (Super Admin sees all branches; Branch Admin sees own branch; TL/Emp empty)
    branch_comparison: list[BranchMetricItem] = []
    if actor.role in (ROLE_SUPER_ADMIN, ROLE_BRANCH_ADMIN):
        for b in branches:
            b_leads_n = branch_leads_cnt[b.id]
            b_conv_n = branch_conv_cnt[b.id]
            b_csat_n = branch_csat_cnt[b.id]
            branch_comparison.append(
                BranchMetricItem(
                    branch_id=b.id,
                    branch_name=b.name,
                    branch_code=b.code,
                    total_leads=b_leads_n,
                    converted_leads=b_conv_n,
                    conversion_rate_pct=round((b_conv_n / b_leads_n) * 100, 2) if b_leads_n else 0.0,
                    total_calls=branch_calls_cnt[b.id],
                    connected_calls=branch_conn_cnt[b.id],
                    total_duration_seconds=branch_dur_sum[b.id],
                    avg_csat_score=round(branch_csat_sum[b.id] / b_csat_n, 2) if b_csat_n else None,
                    ai_calls_count=branch_ai_calls_cnt[b.id],
                )
            )

    # 6. Employee Performance & Load Balance
    employee_performance: list[EmployeePerformanceItem] = []
    for u, emp_prof in emp_rows:
        u_open_leads = emp_open_leads_cnt[u.id]
        u_pend_fu = emp_pend_fu_cnt[u.id]
        u_csat_n = emp_csat_cnt[u.id]
        b_obj = branch_map.get(u.branch_id or "")
        eff_cap = (
            emp_prof.max_load_cap
            if (emp_prof and emp_prof.max_load_cap is not None)
            else (b_obj.default_caller_load_cap if b_obj else 25)
        )
        employee_performance.append(
            EmployeePerformanceItem(
                user_id=u.id,
                full_name=u.full_name,
                extension=emp_prof.extension if emp_prof else None,
                branch_name=b_obj.name if b_obj else None,
                assigned_leads=emp_leads_cnt[u.id],
                converted_leads=emp_conv_cnt[u.id],
                total_calls=emp_calls_cnt[u.id],
                connected_calls=emp_conn_cnt[u.id],
                total_duration_seconds=emp_dur_sum[u.id],
                pending_followups=u_pend_fu,
                avg_csat_score=round(emp_csat_sum[u.id] / u_csat_n, 2) if u_csat_n else None,
                open_leads_load=u_open_leads,
                total_workload=u_open_leads + u_pend_fu,
                effective_load_cap=eff_cap,
                is_on_leave=emp_prof.is_on_leave if emp_prof else False,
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
        avg_csat_score=avg_csat_score,
        avg_time_to_first_call_minutes=avg_time_to_first_call_minutes,
        queued_unmatched_leads=queued_unmatched_leads,
        queued_at_cap_leads=queued_at_cap_leads,
        ai_calls_total=ai_calls_total,
        ai_calls_today=ai_calls_today,
        ai_auto_filled_count=ai_auto_filled_count,
        ai_auto_fill_success_rate_pct=ai_auto_fill_success_rate_pct,
        lead_funnel=lead_funnel,
        leads_by_goal=leads_by_goal,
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
