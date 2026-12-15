from pydantic import BaseModel


class BranchMetricItem(BaseModel):
    branch_id: str
    branch_name: str
    branch_code: str
    total_leads: int
    converted_leads: int
    conversion_rate_pct: float
    total_calls: int
    connected_calls: int
    total_duration_seconds: int
    avg_csat_score: float | None = None
    ai_calls_count: int = 0


class EmployeePerformanceItem(BaseModel):
    user_id: str
    full_name: str
    extension: str | None = None
    branch_name: str | None = None
    assigned_leads: int
    converted_leads: int
    total_calls: int
    connected_calls: int
    total_duration_seconds: int
    pending_followups: int
    avg_csat_score: float | None = None
    open_leads_load: int = 0
    total_workload: int = 0
    effective_load_cap: int = 25
    is_on_leave: bool = False


class FunnelItem(BaseModel):
    status: str
    count: int


class GoalMetricItem(BaseModel):
    goal: str
    count: int


class AnalyticsSummaryResponse(BaseModel):
    scope_role: str
    total_branches: int
    total_employees: int
    total_leads: int
    eligible_leads: int
    converted_leads: int
    conversion_rate_pct: float
    total_calls: int
    incoming_calls: int
    outgoing_calls: int
    answered_calls: int
    missed_calls: int
    busy_calls: int
    failed_calls: int
    no_answer_calls: int
    total_call_duration_seconds: int
    total_followups: int
    completed_followups: int
    pending_followups: int
    overdue_followups: int
    followup_completion_rate_pct: float
    avg_csat_score: float | None = None
    avg_time_to_first_call_minutes: float | None = None
    queued_unmatched_leads: int = 0
    queued_at_cap_leads: int = 0
    ai_calls_total: int = 0
    ai_calls_today: int = 0
    ai_auto_filled_count: int = 0
    ai_auto_fill_success_rate_pct: float = 0.0
    lead_funnel: list[FunnelItem]
    leads_by_goal: list[GoalMetricItem] = []
    branch_comparison: list[BranchMetricItem]
    employee_performance: list[EmployeePerformanceItem]
