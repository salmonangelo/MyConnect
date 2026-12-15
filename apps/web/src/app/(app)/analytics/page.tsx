"use client";

import React, { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Calendar, Download, RotateCcw } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { API_BASE_URL, apiFetch, getStoredTokens } from "@/lib/api-client";
import type { AnalyticsSummary, Branch } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

const OUTCOME_COLORS: Record<string, string> = {
  Answered: "#059669",
  Busy: "#f59e0b",
  "No Answer": "#fbbf24",
  Missed: "#e11d48",
  Failed: "#dc2626",
};

function formatReadableDate(isoDate: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDate);
  if (!match) return isoDate;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  return new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(Date.UTC(year, month - 1, day)));
}

function getTimeframeLabel(dateFrom: string, dateTo: string): string {
  if (!dateFrom && !dateTo) return "All Time";
  if (dateFrom && dateTo) {
    if (dateFrom === dateTo) return formatReadableDate(dateFrom);
    const startMatch = /^(\d{4})-(\d{2})-01$/.exec(dateFrom);
    if (startMatch) {
      const year = Number(startMatch[1]);
      const month = Number(startMatch[2]);
      const lastDay = new Date(Date.UTC(year, month, 0)).getUTCDate();
      const expectedEnd = `${startMatch[1]}-${startMatch[2]}-${String(lastDay).padStart(2, "0")}`;
      if (dateTo === expectedEnd) {
        const monthYear = new Intl.DateTimeFormat("en-GB", {
          month: "long",
          year: "numeric",
          timeZone: "UTC",
        }).format(new Date(Date.UTC(year, month - 1, 1)));
        return `${monthYear} (${formatReadableDate(dateFrom)} – ${formatReadableDate(dateTo)})`;
      }
    }
    return `${formatReadableDate(dateFrom)} – ${formatReadableDate(dateTo)}`;
  }
  if (dateFrom) return `From ${formatReadableDate(dateFrom)}`;
  return `Up to ${formatReadableDate(dateTo)}`;
}

export default function AnalyticsPage() {
  const { user, hasPermission } = useAuth();
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [branchId, setBranchId] = useState("");
  const [filtersHydrated, setFiltersHydrated] = useState(false);
  const [isExporting, setIsExporting] = useState(false);

  useEffect(() => {
    const sp = new URLSearchParams(window.location.search);
    const datePattern = /^\d{4}-\d{2}-\d{2}$/;
    const urlFrom = (sp.get("date_from") ?? "").slice(0, 10);
    const urlTo = (sp.get("date_to") ?? "").slice(0, 10);
    const urlBranch = sp.get("branch_id") ?? "";
    if (datePattern.test(urlFrom)) setDateFrom(urlFrom);
    if (datePattern.test(urlTo)) setDateTo(urlTo);
    if (urlBranch) setBranchId(urlBranch);
    setFiltersHydrated(true);
  }, []);

  useEffect(() => {
    if (!filtersHydrated) return;
    const sp = new URLSearchParams(window.location.search);
    if (dateFrom) sp.set("date_from", dateFrom);
    else sp.delete("date_from");
    if (dateTo) sp.set("date_to", dateTo);
    else sp.delete("date_to");
    if (user) {
      if (branchId && user.role === "super_admin") sp.set("branch_id", branchId);
      else sp.delete("branch_id");
    }
    const nextQuery = sp.toString();
    const nextUrl = nextQuery ? `${window.location.pathname}?${nextQuery}` : window.location.pathname;
    window.history.replaceState(null, "", nextUrl);
  }, [filtersHydrated, dateFrom, dateTo, branchId, user]);

  const params = new URLSearchParams();
  if (dateFrom) params.set("date_from", new Date(`${dateFrom}T00:00:00.000Z`).toISOString());
  if (dateTo) params.set("date_to", new Date(`${dateTo}T23:59:59.999Z`).toISOString());
  if (branchId && user?.role === "super_admin") params.set("branch_id", branchId);

  const { data: analytics, isLoading, isFetching } = useQuery({
    queryKey: ["analytics", dateFrom, dateTo, branchId],
    queryFn: () => apiFetch<AnalyticsSummary>(`/analytics/summary?${params.toString()}`),
    enabled: Boolean(user),
    placeholderData: (previousData) => previousData,
  });

  const { data: branches = [] } = useQuery({
    queryKey: ["branches"],
    queryFn: () => apiFetch<Branch[]>("/branches"),
    enabled: user?.role === "super_admin",
  });

  const handleExportCsv = async () => {
    setIsExporting(true);
    try {
      const { accessToken } = getStoredTokens();
      const resp = await fetch(`${API_BASE_URL}/analytics/export?${params.toString()}`, {
        headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
      });
      if (!resp.ok) return;
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download =
        dateFrom || dateTo
          ? `myconnect-analytics-${dateFrom || "start"}-to-${dateTo || "latest"}.csv`
          : "myconnect-analytics.csv";
      a.click();
      URL.revokeObjectURL(url);
    } finally {
      setIsExporting(false);
    }
  };

  const hasActiveFilters = Boolean(dateFrom || dateTo || branchId);
  const timeframeLabel = getTimeframeLabel(dateFrom, dateTo);

  const handleClearFilters = () => {
    setDateFrom("");
    setDateTo("");
    setBranchId("");
  };

  if (isLoading || !analytics) {
    return <div className="theme-card h-80 animate-pulse rounded-2xl border" />;
  }

  const callOutcomes = [
    { name: "Answered", value: analytics.answered_calls, color: OUTCOME_COLORS.Answered },
    { name: "Busy", value: analytics.busy_calls, color: OUTCOME_COLORS.Busy },
    { name: "No Answer", value: analytics.no_answer_calls, color: OUTCOME_COLORS["No Answer"] },
    { name: "Missed", value: analytics.missed_calls, color: OUTCOME_COLORS.Missed },
    { name: "Failed", value: analytics.failed_calls, color: OUTCOME_COLORS.Failed },
  ];
  const callPieData = callOutcomes.filter((d) => d.value > 0);
  const totalCallAttempts = analytics.total_calls;
  const connectRatePct =
    totalCallAttempts > 0 ? Math.round((analytics.answered_calls / totalCallAttempts) * 100) : 0;
  const goalData = (analytics.leads_by_goal || []).filter((g) => g.count > 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-bold tracking-tight text-[var(--foreground)]">
              Studio Analytics &amp; Reports
            </h1>
            <Badge
              variant="info"
              data-testid="analytics-timeframe-badge"
              className="inline-flex items-center gap-1.5 px-3 py-1 text-xs font-semibold"
            >
              <Calendar className="h-3.5 w-3.5 shrink-0" />
              <span>Showing Data For: {timeframeLabel}</span>
              {isFetching && <span className="ml-1 opacity-75">· Updating…</span>}
            </Badge>
          </div>
          <p className="text-sm text-[var(--muted-foreground)]">
            Trial-to-Join Rate = Joined / Eligible Leads ({analytics.conversion_rate_pct}%).
          </p>
        </div>

        <div className="flex flex-wrap items-end gap-2.5">
          <div className="flex flex-col gap-1">
            <label
              htmlFor="analytics-date-from"
              className="text-[11px] font-medium text-[var(--muted-foreground)]"
            >
              From {dateFrom ? `(${formatReadableDate(dateFrom)})` : ""}
            </label>
            <Input
              id="analytics-date-from"
              type="date"
              aria-label="From date"
              value={dateFrom}
              max={dateTo || undefined}
              onChange={(e) => setDateFrom(e.target.value)}
              className="w-40"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label
              htmlFor="analytics-date-to"
              className="text-[11px] font-medium text-[var(--muted-foreground)]"
            >
              To {dateTo ? `(${formatReadableDate(dateTo)})` : ""}
            </label>
            <Input
              id="analytics-date-to"
              type="date"
              aria-label="To date"
              value={dateTo}
              min={dateFrom || undefined}
              onChange={(e) => setDateTo(e.target.value)}
              className="w-40"
            />
          </div>
          {user?.role === "super_admin" && (
            <div className="flex flex-col gap-1">
              <label
                htmlFor="analytics-branch-filter"
                className="text-[11px] font-medium text-[var(--muted-foreground)]"
              >
                Studio
              </label>
              <Select
                id="analytics-branch-filter"
                aria-label="Studio filter"
                value={branchId}
                onChange={(e) => setBranchId(e.target.value)}
                className="w-40"
              >
                <option value="">All Studios</option>
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </Select>
            </div>
          )}
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleClearFilters}
            disabled={!hasActiveFilters}
            className="h-10"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Clear Filters
          </Button>
          {hasPermission("analytics:export") && (
            <Button
              type="button"
              variant="default"
              size="sm"
              onClick={handleExportCsv}
              disabled={isExporting}
              className="h-10"
            >
              <Download className="h-3.5 w-3.5" />
              {isExporting ? "Exporting..." : "Export CSV"}
            </Button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <Card className="border-emerald-600 bg-emerald-600 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="flex items-center justify-between text-emerald-100">
              <span>Avg Satisfaction (CSAT)</span>
              <span className="h-2.5 w-2.5 rounded-full bg-emerald-200" />
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {analytics.avg_csat_score !== null && analytics.avg_csat_score !== undefined
                ? `${analytics.avg_csat_score} / 5`
                : "N/A"}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card className="border-blue-700 bg-blue-700 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="flex items-center justify-between text-blue-100/90">
              <span>Avg Time to First Call</span>
              <span className="h-2.5 w-2.5 rounded-full bg-blue-200" />
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {analytics.avg_time_to_first_call_minutes !== null &&
              analytics.avg_time_to_first_call_minutes !== undefined
                ? `${analytics.avg_time_to_first_call_minutes} min`
                : "N/A"}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card className="border-blue-600 bg-blue-600 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="flex items-center justify-between text-blue-100/90">
              <span>AI Calls (Auto-Fill)</span>
              <span className="h-2.5 w-2.5 rounded-full bg-blue-200" />
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {analytics.ai_calls_total ?? 0}{" "}
              <span className="text-sm font-medium text-blue-100/90">
                ({analytics.ai_auto_fill_success_rate_pct ?? 0}%)
              </span>
            </CardTitle>
          </CardHeader>
        </Card>
        <Card className="border-amber-500 bg-amber-500 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="flex items-center justify-between text-amber-50">
              <span>Queued (Unmatched Location)</span>
              <span className="h-2.5 w-2.5 rounded-full bg-amber-100" />
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {analytics.queued_unmatched_leads ?? 0}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card className="border-rose-600 bg-rose-600 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="flex items-center justify-between text-rose-100">
              <span>Queued (At Caller Cap)</span>
              <span className="h-2.5 w-2.5 rounded-full bg-rose-200" />
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {analytics.queued_at_cap_leads ?? 0}
            </CardTitle>
          </CardHeader>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader className="flex flex-row items-start justify-between gap-4">
            <div>
              <CardTitle className="text-base font-bold text-[var(--foreground)]">
                Leads by Goal &amp; Trial Stage
              </CardTitle>
              <CardDescription className="text-[var(--text-body)]">
                Live studio distribution across enquiry stages
              </CardDescription>
            </div>
            <Badge variant="info">{analytics.total_leads} Total Leads</Badge>
          </CardHeader>
          <CardContent className="h-80 pt-2">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={analytics.lead_funnel}
                margin={{ top: 18, right: 18, left: 8, bottom: 26 }}
              >
                <CartesianGrid vertical={false} stroke="#e2e8f0" />
                <XAxis
                  dataKey="status"
                  interval={0}
                  angle={-35}
                  textAnchor="end"
                  height={60}
                  tick={{ fontSize: 11, fill: "#475569", fontWeight: 500 }}
                  axisLine={{ stroke: "#94a3b8", strokeWidth: 1.5 }}
                  tickLine={false}
                />
                <YAxis
                  allowDecimals={false}
                  width={36}
                  tick={{ fontSize: 12, fill: "#475569" }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  cursor={{ fill: "rgba(59, 130, 246, 0.08)" }}
                  contentStyle={{
                    backgroundColor: "#ffffff",
                    borderColor: "#bfdbfe",
                    borderRadius: "12px",
                    boxShadow: "var(--shadow-popover)",
                    color: "#0f1f3d",
                    fontSize: "12px",
                  }}
                  labelStyle={{ color: "#1d4ed8", fontWeight: 600, marginBottom: "2px" }}
                  formatter={(value) => [`${value ?? 0} Leads`, "Stage Count"]}
                />
                <Bar
                  dataKey="count"
                  name="Leads"
                  fill="#2563eb"
                  barSize={32}
                  radius={[8, 8, 0, 0]}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-start justify-between gap-4">
            <div>
              <CardTitle className="text-base font-bold text-[var(--foreground)]">
                Call Outcomes Breakdown
              </CardTitle>
              <CardDescription className="text-[var(--text-body)]">
                Total attempts: {analytics.total_calls} • Connected conversations: {analytics.answered_calls}
              </CardDescription>
            </div>
            <Badge variant="success">{connectRatePct}% Connected</Badge>
          </CardHeader>
          <CardContent className="flex min-h-[20rem] flex-col justify-between pt-2">
            {callPieData.length === 0 ? (
              <div className="flex h-64 items-center justify-center text-xs text-[var(--muted-foreground)]">
                No call events in selected window.
              </div>
            ) : (
              <>
                <div className="relative h-60 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={callPieData}
                        dataKey="value"
                        nameKey="name"
                        cx="50%"
                        cy="50%"
                        innerRadius={62}
                        outerRadius={92}
                        paddingAngle={3}
                        stroke="#ffffff"
                        strokeWidth={2}
                        isAnimationActive={false}
                      >
                        {callPieData.map((entry) => (
                          <Cell key={entry.name} fill={entry.color} />
                        ))}
                      </Pie>
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#ffffff",
                          borderColor: "#bfdbfe",
                          borderRadius: "12px",
                          boxShadow: "var(--shadow-popover)",
                          color: "#0f1f3d",
                          fontSize: "12px",
                        }}
                        formatter={(value, name) => {
                          const numeric = Number(value ?? 0);
                          const pct =
                            totalCallAttempts > 0 ? Math.round((numeric / totalCallAttempts) * 100) : 0;
                          return [`${numeric} calls (${pct}%)`, String(name ?? "")];
                        }}
                      />
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
                    <span className="text-2xl font-bold text-[var(--foreground)]">
                      {totalCallAttempts}
                    </span>
                    <span className="text-[11px] font-medium uppercase tracking-wider text-[var(--muted-foreground)]">
                      Total Calls
                    </span>
                  </div>
                </div>
                <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-3">
                  {callOutcomes.map((item) => {
                    const pct =
                      totalCallAttempts > 0 ? Math.round((item.value / totalCallAttempts) * 100) : 0;
                    return (
                      <div
                        key={item.name}
                        className="flex items-center justify-between rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-2.5 py-1.5 text-xs"
                      >
                        <span className="flex items-center gap-2 font-medium text-[var(--foreground)]">
                          <span
                            className="h-2.5 w-2.5 shrink-0 rounded-full"
                            style={{ backgroundColor: item.color }}
                          />
                          {item.name}
                        </span>
                        <span className="font-semibold text-[var(--text-body)]">
                          {item.value} ({pct}%)
                        </span>
                      </div>
                    );
                  })}
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="text-base font-bold text-[var(--foreground)]">
              Leads by Goal
            </CardTitle>
            <CardDescription className="text-[var(--text-body)]">
              Distribution across SLAM services and franchise enquiries
            </CardDescription>
          </CardHeader>
          <CardContent className="pt-2">
            {!goalData || goalData.length === 0 ? (
              <div className="flex min-h-[300px] flex-col items-center justify-center rounded-xl border border-dashed border-[var(--border)] bg-[var(--surface-subtle)] p-6 text-center">
                <p className="text-sm font-medium text-slate-500">
                  No goal data available yet.
                </p>
                <p className="mt-1 text-xs text-slate-600">
                  Goal distribution will appear once leads record a fitness goal or enquiry focus.
                </p>
              </div>
            ) : (
              <div className="min-h-[300px] h-[300px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={goalData}
                    layout="vertical"
                    margin={{ top: 10, right: 24, left: 16, bottom: 10 }}
                  >
                    <CartesianGrid horizontal={false} stroke="#e2e8f0" />
                    <XAxis
                      type="number"
                      allowDecimals={false}
                      tick={{ fontSize: 12, fill: "#475569" }}
                      axisLine={{ stroke: "#94a3b8", strokeWidth: 1.5 }}
                      tickLine={false}
                    />
                    <YAxis
                      type="category"
                      dataKey="goal"
                      width={130}
                      tick={{ fontSize: 12, fill: "#334155", fontWeight: 500 }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      cursor={{ fill: "rgba(59, 130, 246, 0.08)" }}
                      contentStyle={{
                        backgroundColor: "#ffffff",
                        borderColor: "#bfdbfe",
                        borderRadius: "12px",
                        boxShadow: "var(--shadow-popover)",
                        color: "#0f1f3d",
                        fontSize: "12px",
                      }}
                      labelStyle={{ color: "#1d4ed8", fontWeight: 600, marginBottom: "2px" }}
                      formatter={(value) => [`${value ?? 0} Leads`, "Goal Count"]}
                    />
                    <Bar
                      dataKey="count"
                      name="Leads"
                      fill="#2563eb"
                      barSize={24}
                      radius={[0, 8, 8, 0]}
                      isAnimationActive={false}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Caller Load Balance &amp; CSAT</CardTitle>
            <CardDescription>Open leads + pending follow-ups vs studio cap</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="max-h-[calc(100vh-300px)] overflow-x-auto overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 z-10 bg-blue-50 text-slate-700">
                  <tr className="border-b border-[var(--border)] uppercase text-slate-700">
                    <th className="py-2 pr-2">Consultant</th>
                    <th className="py-2 pr-2">Studio</th>
                    <th className="py-2 pr-2">Load / Cap</th>
                    <th className="py-2">Avg CSAT</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {analytics.employee_performance.map((emp) => (
                    <tr key={emp.user_id} className="hover:bg-blue-50/60">
                      <td className="py-2 pr-2 font-medium text-[var(--foreground)]">{emp.full_name}</td>
                      <td className="py-2 pr-2 text-[var(--text-body)]">{emp.branch_name || "—"}</td>
                      <td className="py-2 pr-2 font-mono-telemetry">
                        {emp.total_workload ?? 0} / {emp.effective_load_cap ?? 25}
                        {emp.is_on_leave ? " (Leave)" : ""}
                      </td>
                      <td className="py-2 font-mono-telemetry">
                        {emp.avg_csat_score !== null && emp.avg_csat_score !== undefined
                          ? `${emp.avg_csat_score} / 5`
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      </div>

      {user?.role === "super_admin" && analytics.branch_comparison.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base font-bold text-[var(--foreground)]">
              Studio AI Calls &amp; Conversion Summary
            </CardTitle>
            <CardDescription className="text-[var(--text-body)]">
              AI outbound calls, total leads, and trial conversion across branches
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="max-h-[calc(100vh-300px)] overflow-x-auto overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 z-10 bg-blue-50 text-slate-700">
                  <tr className="border-b border-[var(--border)] uppercase text-slate-700">
                    <th className="py-2 pr-3">Studio</th>
                    <th className="py-2 pr-3 text-right">AI Calls</th>
                    <th className="py-2 pr-3 text-right">Total Calls</th>
                    <th className="py-2 pr-3 text-right">Connected</th>
                    <th className="py-2 pr-3 text-right">Leads</th>
                    <th className="py-2 text-right">Conversion</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {analytics.branch_comparison.map((b) => (
                    <tr key={b.branch_id} className="hover:bg-blue-50/60">
                      <td className="py-2 pr-3 font-medium text-[var(--foreground)]">{b.branch_name}</td>
                      <td className="py-2 pr-3 text-right font-mono-telemetry font-semibold text-blue-700">
                        {b.ai_calls_count ?? 0}
                      </td>
                      <td className="py-2 pr-3 text-right font-mono-telemetry">{b.total_calls}</td>
                      <td className="py-2 pr-3 text-right font-mono-telemetry">{b.connected_calls}</td>
                      <td className="py-2 pr-3 text-right font-mono-telemetry">{b.total_leads}</td>
                      <td className="py-2 text-right font-mono-telemetry">{b.conversion_rate_pct}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
