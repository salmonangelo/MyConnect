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


class FunnelItem(BaseModel):
    status: str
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
    lead_funnel: list[FunnelItem]
    branch_comparison: list[BranchMetricItem]
    employee_performance: list[EmployeePerformanceItem]
