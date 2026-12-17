"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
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
import {
  Calendar,
  ChevronDown,
  ChevronUp,
  Download,
  RotateCcw,
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { API_BASE_URL, apiFetch, getStoredTokens } from "@/lib/api-client";
import { playClick, playError, playSuccess } from "@/lib/sound";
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
  "In Progress": "#2563eb",
};

const FUNNEL_STAGE_ORDER = [
  "New",
  "Assigned",
  "Contacted",
  "Interested",
  "Follow-up",
  "Trial booked",
  "Converted",
  "Joined",
  "Not Interested",
  "Lost",
];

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
  const router = useRouter();
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [branchId, setBranchId] = useState("");
  const [filtersHydrated, setFiltersHydrated] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [showChartDetails, setShowChartDetails] = useState(false);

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
      if (!resp.ok) {
        playError();
        return;
      }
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
      playSuccess();
    } catch {
      playError();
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
    return <div className="theme-card h-80 animate-pulse rounded-3xl border" />;
  }

  const baseOutcomes = [
    { name: "Answered", value: Number(analytics.answered_calls ?? 0), color: OUTCOME_COLORS.Answered },
    { name: "Busy", value: Number(analytics.busy_calls ?? 0), color: OUTCOME_COLORS.Busy },
    { name: "No Answer", value: Number(analytics.no_answer_calls ?? 0), color: OUTCOME_COLORS["No Answer"] },
    { name: "Missed", value: Number(analytics.missed_calls ?? 0), color: OUTCOME_COLORS.Missed },
    { name: "Failed", value: Number(analytics.failed_calls ?? 0), color: OUTCOME_COLORS.Failed },
  ];
  const totalCallAttempts = Number(analytics.total_calls ?? 0);
  const outcomesKnownTotal = baseOutcomes.reduce((sum, item) => sum + item.value, 0);
  const inProgressCalls = Math.max(0, totalCallAttempts - outcomesKnownTotal);
  const navigateToOutcome = (outcomeName: string, fromChartSvg = false) => {
    const slug = outcomeName.toLowerCase().replace(/\s+/g, "_");
    if (fromChartSvg) playClick();
    router.push(`/calls?outcome=${encodeURIComponent(slug)}`);
  };

  const navigateToStage = (stage: string, fromChartSvg = false) => {
    if (fromChartSvg) playClick();
    router.push(`/calls-leads?tab=leads&status=${encodeURIComponent(stage)}`);
  };

  const callOutcomes =
    inProgressCalls > 0
      ? [...baseOutcomes, { name: "In Progress", value: inProgressCalls, color: OUTCOME_COLORS["In Progress"] }]
      : baseOutcomes;
  const callPieData = callOutcomes.filter((d) => d.value > 0);
  const connectRatePct =
    totalCallAttempts > 0 ? Math.round((Number(analytics.answered_calls ?? 0) / totalCallAttempts) * 100) : 0;

  // Normalize funnel stages into canonical order with numeric counts
  const rawFunnel = analytics.lead_funnel || [];
  const funnelMap = new Map<string, number>();
  for (const item of rawFunnel) {
    const label = String(item.status || "Unknown");
    funnelMap.set(label, (funnelMap.get(label) ?? 0) + Number(item.count ?? 0));
  }
  const leadFunnelData = Array.from(funnelMap.entries())
    .map(([status, count]) => ({ status, count }))
    .sort((a, b) => {
      const idxA = FUNNEL_STAGE_ORDER.indexOf(a.status);
      const idxB = FUNNEL_STAGE_ORDER.indexOf(b.status);
      if (idxA === -1 && idxB === -1) return b.count - a.count;
      if (idxA === -1) return 1;
      if (idxB === -1) return -1;
      return idxA - idxB;
    });

  // Explicit metric formatting with null/0 fallbacks -> "—"
  const rawAvgCsat =
    analytics.avg_csat_score ??
    (analytics as unknown as { avg_csat?: number | null }).avg_csat ??
    null;
  const csatDisplay =
    rawAvgCsat !== null && rawAvgCsat !== undefined && Number(rawAvgCsat) > 0
      ? `${Number(rawAvgCsat).toFixed(1)} / 5`
      : "—";

  const rawTtfcSeconds = (analytics as unknown as { avg_time_to_first_call_seconds?: number | null })
    .avg_time_to_first_call_seconds;
  const rawTtfcMinutes =
    analytics.avg_time_to_first_call_minutes ??
    (typeof rawTtfcSeconds === "number" ? Math.round((rawTtfcSeconds / 60) * 10) / 10 : null);
  const ttfcDisplay =
    totalCallAttempts > 0 &&
    rawTtfcMinutes !== null &&
    rawTtfcMinutes !== undefined &&
    Number(rawTtfcMinutes) > 0
      ? `${Number(rawTtfcMinutes)} min`
      : "—";

  const aiCallsTotal = Number(analytics.ai_calls_total ?? 0);
  const aiAutoFillRatePct = Number(analytics.ai_auto_fill_success_rate_pct ?? 0);
  const queuedUnmatched = Number(analytics.queued_unmatched_leads ?? 0);
  const queuedAtCap = Number(analytics.queued_at_cap_leads ?? 0);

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
          {hasActiveFilters && (
            <button
              type="button"
              onClick={handleClearFilters}
              className="inline-flex h-10 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium text-blue-700 hover:bg-blue-50"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset
            </button>
          )}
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
              {isExporting ? "Exporting..." : "Export"}
            </Button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <Card className="theme-card-solid flex h-full min-h-[116px] flex-col justify-between border border-blue-800/35 bg-blue-600 text-white hover:-translate-y-0.5">
          <CardContent className="flex h-full flex-col items-start justify-between p-5 text-left sm:p-6">
            <div>
              <CardDescription className="mb-1.5 text-left text-xs font-medium text-white/85">
                Avg Satisfaction (CSAT)
              </CardDescription>
              <CardTitle className="font-mono-telemetry text-left text-3xl font-bold leading-tight text-white">
                {csatDisplay}
              </CardTitle>
            </div>
            {csatDisplay === "—" && (
              <p className="mt-1.5 text-left text-xs text-white/80">No ratings yet</p>
            )}
          </CardContent>
        </Card>
        <Card className="theme-card-solid flex h-full min-h-[116px] flex-col justify-between border border-blue-800/35 bg-blue-600 text-white hover:-translate-y-0.5">
          <CardContent className="flex h-full flex-col items-start justify-between p-5 text-left sm:p-6">
            <div>
              <CardDescription className="mb-1.5 text-left text-xs font-medium text-white/85">
                Avg Time to First Call
              </CardDescription>
              <CardTitle className="font-mono-telemetry text-left text-3xl font-bold leading-tight text-white">
                {ttfcDisplay}
              </CardTitle>
            </div>
            {ttfcDisplay === "—" && (
              <p className="mt-1.5 text-left text-xs text-white/80">No call timing yet</p>
            )}
          </CardContent>
        </Card>
        <Link
          href="/calls"
          data-sound="click"
          onKeyDown={(e) => {
            if (e.key === " ") {
              e.preventDefault();
              e.currentTarget.click();
            }
          }}
          className="group block h-full rounded-3xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 focus-visible:ring-offset-2"
        >
          <Card className="theme-card-solid flex h-full min-h-[116px] cursor-pointer flex-col justify-between border border-blue-800/35 bg-blue-600 text-white group-hover:-translate-y-0.5">
            <CardContent className="flex h-full flex-col items-start justify-between p-5 text-left sm:p-6">
              <div>
                <CardDescription className="mb-1.5 text-left text-xs font-medium text-white/85">
                  AI Calls (Auto-Fill)
                </CardDescription>
                <CardTitle className="font-mono-telemetry text-left text-3xl font-bold leading-tight text-white">
                  {aiCallsTotal > 0 ? (
                    <>
                      {aiCallsTotal}{" "}
                      <span className="text-sm font-medium text-white/85">
                        ({aiAutoFillRatePct}%)
                      </span>
                    </>
                  ) : (
                    "—"
                  )}
                </CardTitle>
              </div>
              {aiCallsTotal === 0 && (
                <p className="mt-1.5 text-left text-xs text-white/80">No AI calls yet</p>
              )}
            </CardContent>
          </Card>
        </Link>
        <Link
          href={user?.role === "super_admin" ? "/routing" : "/calls-leads?tab=leads&queued=true"}
          data-sound="click"
          onKeyDown={(e) => {
            if (e.key === " ") {
              e.preventDefault();
              e.currentTarget.click();
            }
          }}
          className="group block h-full rounded-3xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 focus-visible:ring-offset-2"
        >
          <Card className="theme-card-solid flex h-full min-h-[116px] cursor-pointer flex-col justify-between border border-amber-700/35 bg-amber-500 text-slate-900 group-hover:-translate-y-0.5">
            <CardContent className="flex h-full flex-col items-start justify-between p-5 text-left sm:p-6">
              <div>
                <CardDescription className="mb-1.5 text-left text-xs font-semibold text-slate-900/80">
                  Queued (Unmatched Location)
                </CardDescription>
                <CardTitle className="font-mono-telemetry text-left text-3xl font-bold leading-tight text-slate-900">
                  {queuedUnmatched}
                </CardTitle>
              </div>
            </CardContent>
          </Card>
        </Link>
        <Link
          href={user?.role === "super_admin" ? "/routing" : "/calls-leads?tab=leads&queued=true"}
          data-sound="click"
          onKeyDown={(e) => {
            if (e.key === " ") {
              e.preventDefault();
              e.currentTarget.click();
            }
          }}
          className="group block h-full rounded-3xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 focus-visible:ring-offset-2"
        >
          <Card className="theme-card-solid flex h-full min-h-[116px] cursor-pointer flex-col justify-between border border-rose-800/35 bg-rose-600 text-white group-hover:-translate-y-0.5">
            <CardContent className="flex h-full flex-col items-start justify-between p-5 text-left sm:p-6">
              <div>
                <CardDescription className="mb-1.5 text-left text-xs font-medium text-white/85">
                  Queued (At Caller Cap)
                </CardDescription>
                <CardTitle className="font-mono-telemetry text-left text-3xl font-bold leading-tight text-white">
                  {queuedAtCap}
                </CardTitle>
              </div>
            </CardContent>
          </Card>
        </Link>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="border border-blue-500/10 shadow-[0_12px_28px_-6px_rgba(37,99,235,0.14),0_4px_12px_-4px_rgba(59,130,246,0.08)]">
          <CardHeader className="flex flex-row items-start justify-between gap-4 p-5 pb-3 sm:p-6 sm:pb-3">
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
          <CardContent className="h-80 p-5 pt-2 sm:p-6 sm:pt-2">
            {leadFunnelData.length === 0 ? (
              <div className="flex h-64 items-center justify-center text-xs text-[var(--muted-foreground)]">
                — No lead funnel data in selected period
              </div>
            ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={leadFunnelData}
                margin={{ top: 18, right: 18, left: 8, bottom: 26 }}
              >
                <defs>
                  <linearGradient id="analyticsLeadBarGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#3b82f6" />
                    <stop offset="100%" stopColor="#2563eb" />
                  </linearGradient>
                </defs>
                <CartesianGrid vertical={false} stroke="rgba(59, 130, 246, 0.09)" />
                <XAxis
                  dataKey="status"
                  interval={0}
                  angle={-35}
                  textAnchor="end"
                  height={60}
                  tick={{ fontSize: 11, fill: "#475569", fontWeight: 500 }}
                  axisLine={{ stroke: "#cbd5e1", strokeWidth: 1.25 }}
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
                  cursor={{ fill: "rgba(59, 130, 246, 0.08)", radius: 8 }}
                  contentStyle={{
                    backgroundColor: "#ffffff",
                    borderColor: "#bfdbfe",
                    borderRadius: "12px",
                    boxShadow: "0 12px 28px -6px rgba(37, 99, 235, 0.22)",
                    color: "#0f1f3d",
                    fontSize: "12px",
                  }}
                  labelStyle={{ color: "#1d4ed8", fontWeight: 600, marginBottom: "2px" }}
                  formatter={(value) => [`${value ?? 0} Leads • Click bar to view`, "Stage Count"]}
                />
                <Bar
                  dataKey="count"
                  name="Leads"
                  fill="url(#analyticsLeadBarGradient)"
                  background={{ fill: "rgba(59, 130, 246, 0.05)", radius: 8 }}
                  barSize={30}
                  radius={[8, 8, 0, 0]}
                  cursor="pointer"
                  onClick={(barData) => {
                    const payload = (barData?.payload ?? barData) as { status?: string } | undefined;
                    if (payload?.status) {
                      navigateToStage(payload.status, true);
                    }
                  }}
                  isAnimationActive={false}
                >
                  {leadFunnelData.map((entry) => (
                    <Cell
                      key={entry.status}
                      fill="url(#analyticsLeadBarGradient)"
                      className="cursor-pointer outline-none"
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card className="border border-blue-500/10 shadow-[0_12px_28px_-6px_rgba(37,99,235,0.14),0_4px_12px_-4px_rgba(59,130,246,0.08)]">
          <CardHeader className="flex flex-row items-start justify-between gap-4 p-5 pb-3 sm:p-6 sm:pb-3">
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
          <CardContent className="flex min-h-[20rem] flex-col justify-between p-5 pt-2 sm:p-6 sm:pt-2">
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
                        innerRadius={58}
                        outerRadius={94}
                        paddingAngle={3}
                        cornerRadius={4}
                        stroke="#ffffff"
                        strokeWidth={2}
                        cursor="pointer"
                        onClick={(slice) => {
                          const entry = slice as { name?: string; payload?: { name?: string } };
                          const outcomeName = String(entry?.name ?? entry?.payload?.name ?? "");
                          if (outcomeName) {
                            navigateToOutcome(outcomeName, true);
                          }
                        }}
                        isAnimationActive={false}
                      >
                        {callPieData.map((entry) => (
                          <Cell
                            key={entry.name}
                            fill={entry.color}
                            className="cursor-pointer outline-none"
                          />
                        ))}
                      </Pie>
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#ffffff",
                          borderColor: "#bfdbfe",
                          borderRadius: "12px",
                          boxShadow: "0 12px 28px -6px rgba(37, 99, 235, 0.22)",
                          color: "#0f1f3d",
                          fontSize: "12px",
                        }}
                        formatter={(value, name) => {
                          const numeric = Number(value ?? 0);
                          const pct =
                            totalCallAttempts > 0 ? Math.round((numeric / totalCallAttempts) * 100) : 0;
                          return [`${numeric} calls (${pct}%) • Click to view`, String(name ?? "")];
                        }}
                      />
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
                    <span className="font-mono-telemetry text-3xl font-bold leading-none text-[var(--foreground)]">
                      {totalCallAttempts}
                    </span>
                    <span className="mt-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--muted-foreground)]">
                      Total Calls
                    </span>
                  </div>
                </div>
                <div className="mt-3 flex flex-wrap items-center justify-center gap-2">
                  {callOutcomes.map((item) => {
                    const pct =
                      totalCallAttempts > 0 ? Math.round((item.value / totalCallAttempts) * 100) : 0;
                    return (
                      <button
                        key={item.name}
                        type="button"
                        onClick={() => navigateToOutcome(item.name, false)}
                        aria-label={`View ${item.name} call logs (${item.value})`}
                        title="Click to view matching calls"
                        className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-2.5 py-1.5 text-xs transition-colors hover:border-blue-300 hover:bg-blue-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60"
                      >
                        <span
                          className="h-2.5 w-2.5 shrink-0 rounded-full"
                          style={{ backgroundColor: item.color }}
                        />
                        <span className="font-medium text-[var(--foreground)]">{item.name}</span>
                        <span className="font-mono-telemetry font-semibold text-[var(--text-body)]">
                          {item.value} ({pct}%)
                        </span>
                      </button>
                    );
                  })}
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="flex items-center justify-between border-t border-[var(--border-subtle)] pt-2">
        <span className="text-xs font-medium text-[var(--muted-foreground)]">
          Goals, team workload &amp; branch breakdown
        </span>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => setShowChartDetails((v) => !v)}
        >
          {showChartDetails ? (
            <>
              Hide chart details
              <ChevronUp className="h-3.5 w-3.5" />
            </>
          ) : (
            <>
              Show chart details
              <ChevronDown className="h-3.5 w-3.5" />
            </>
          )}
        </Button>
      </div>

      {showChartDetails && (
      <>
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
      </>
      )}
    </div>
  );
}
