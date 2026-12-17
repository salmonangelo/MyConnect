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
  AlertTriangle,
  ArrowRight,
  Bot,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  PhoneCall,
  Users,
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch } from "@/lib/api-client";
import { playClick } from "@/lib/sound";
import type { AnalyticsSummary, AuditLogItem, TelephonyConfig } from "@/lib/types";
import { formatUtcToLocal } from "@/lib/utils";
import { Badge, statusToBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function DashboardPage() {
  const { user } = useAuth();
  const router = useRouter();
  const isEmployee = user?.role === "employee";
  const [showDetails, setShowDetails] = useState(false);

  useEffect(() => {
    if (isEmployee) {
      router.replace("/workspace-hub");
    }
  }, [isEmployee, router]);

  const { data: analytics, isLoading } = useQuery({
    queryKey: ["analytics", "summary"],
    queryFn: () => apiFetch<AnalyticsSummary>("/analytics/summary"),
    enabled: Boolean(user) && !isEmployee,
  });

  const { data: telephony } = useQuery({
    queryKey: ["telephony", "config"],
    queryFn: () => apiFetch<TelephonyConfig>("/telephony/config"),
    enabled: user?.role === "super_admin",
  });

  const { data: auditLogs = [] } = useQuery({
    queryKey: ["audit-logs", "recent"],
    queryFn: () => apiFetch<AuditLogItem[]>("/audit-logs"),
    enabled: user?.role === "super_admin",
  });

  if (isEmployee) {
    return null;
  }

  if (isLoading || !analytics) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="theme-card h-28 animate-pulse rounded-3xl border" />
          ))}
        </div>
        <div className="theme-card h-72 animate-pulse rounded-3xl border" />
      </div>
    );
  }

  const zeroCallBranches = analytics.branch_comparison.filter((b) => b.total_calls === 0).length;
  const hasAnomalies = analytics.overdue_followups > 0 || zeroCallBranches > 0;
  const newLeadsCount =
    analytics.lead_funnel.find((f) => f.status === "New")?.count ?? analytics.total_leads;

  const outcomeSegments = [
    { name: "Answered", value: analytics.answered_calls, color: "#059669" },
    { name: "Missed", value: analytics.missed_calls, color: "#e11d48" },
    { name: "Busy", value: analytics.busy_calls, color: "#f59e0b" },
    { name: "No Answer", value: analytics.no_answer_calls, color: "#2563eb" },
    { name: "Failed", value: analytics.failed_calls, color: "#dc2626" },
  ];
  const outcomeChartData = outcomeSegments.filter((item) => item.value > 0);

  const navigateToOutcome = (outcomeName: string, fromChartSvg = false) => {
    const slug = outcomeName.toLowerCase().replace(/\s+/g, "_");
    if (fromChartSvg) playClick();
    router.push(`/calls-leads?tab=logs&outcome=${encodeURIComponent(slug)}`);
  };

  const navigateToStudio = (branchId: string, branchName?: string, fromChartSvg = false) => {
    if (fromChartSvg) playClick();
    const studioParam = branchName ? `&studio=${encodeURIComponent(branchName)}` : "";
    router.push(`/calls-leads?tab=leads&branch_id=${encodeURIComponent(branchId)}${studioParam}`);
  };

  const renderCallOutcomesDonut = () => (
    <Card className="border border-blue-500/10 shadow-[0_12px_28px_-6px_rgba(37,99,235,0.14),0_4px_12px_-4px_rgba(59,130,246,0.08)]">
      <CardHeader className="p-5 pb-2 sm:p-6 sm:pb-2">
        <CardTitle className="text-base font-bold">Call Outcomes</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4 p-5 pt-2 sm:p-6 sm:pt-2">
        {outcomeChartData.length === 0 ? (
          <div className="flex h-56 items-center justify-center text-xs text-[var(--muted-foreground)]">
            No calls yet
          </div>
        ) : (
          <div className="relative h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={outcomeChartData}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={54}
                  outerRadius={88}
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
                  {outcomeChartData.map((entry) => (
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
                    fontSize: "12px",
                  }}
                  formatter={(value, name) => [`${value ?? 0} calls • Click to view`, String(name ?? "")]}
                />
              </PieChart>
            </ResponsiveContainer>
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
              <span className="font-mono-telemetry text-3xl font-bold leading-none text-[var(--foreground)]">
                {analytics.total_calls}
              </span>
              <span className="mt-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--muted-foreground)]">
                Total Calls
              </span>
            </div>
          </div>
        )}
        <div className="flex flex-wrap items-center justify-center gap-2 text-xs">
          {outcomeSegments.map((item) => {
            const pct =
              analytics.total_calls > 0 ? Math.round((item.value / analytics.total_calls) * 100) : 0;
            return (
              <button
                key={item.name}
                type="button"
                onClick={() => navigateToOutcome(item.name, false)}
                aria-label={`View ${item.name} call logs (${item.value})`}
                title="Click to view matching calls"
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-2.5 py-1 font-medium text-[var(--foreground)] transition-colors hover:border-blue-300 hover:bg-blue-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60"
              >
                <span
                  className="h-2.5 w-2.5 shrink-0 rounded-full"
                  style={{ backgroundColor: item.color }}
                />
                <span>{item.name}</span>
                <span className="font-mono-telemetry text-[var(--muted-foreground)]">
                  {item.value} ({pct}%)
                </span>
              </button>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );

  const handleLinkSpaceKey = (e: React.KeyboardEvent<HTMLAnchorElement>) => {
    if (e.key === " ") {
      e.preventDefault();
      e.currentTarget.click();
    }
  };

  return (
    <div className="space-y-6">
      {user?.role === "super_admin" && (
        <Link
          href={analytics.overdue_followups > 0 ? "/calls-leads?followup=overdue#follow-ups" : "/analytics"}
          data-sound="click"
          onKeyDown={handleLinkSpaceKey}
          className="block rounded-2xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 focus-visible:ring-offset-2"
        >
          <div
            data-testid="anomaly-summary"
            className={`flex cursor-pointer items-center justify-between gap-2 rounded-2xl border px-4 py-2.5 text-sm font-medium transition-all hover:brightness-[0.98] ${
              hasAnomalies
                ? "border-amber-200 bg-amber-50 text-amber-900"
                : "border-emerald-200 bg-emerald-50 text-emerald-900"
            }`}
          >
            <div className="flex items-center gap-2">
              {hasAnomalies ? (
                <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
              ) : (
                <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
              )}
              <span>
                {hasAnomalies
                  ? `${analytics.overdue_followups} overdue follow-ups • ${zeroCallBranches} branch${
                      zeroCallBranches === 1 ? "" : "es"
                    } with 0 calls`
                  : "All studios active • 0 overdue follow-ups"}
              </span>
            </div>
            <ArrowRight className="h-3.5 w-3.5 shrink-0 opacity-60" />
          </div>
        </Link>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold tracking-tight text-[var(--foreground)]">
          {user?.role === "super_admin" && "Head Office"}
          {user?.role === "branch_admin" && `${user.branch_name || "Studio"} Overview`}
          {user?.role === "team_leader" && "Team Overview"}
        </h1>

        <Button asChild size="sm">
          <Link href="/leads" data-sound="click">
            Manage Leads
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </Button>
      </div>

      {/* Role-Specific First Screen */}
      {user?.role === "super_admin" && (
        <>
          {/* 4 Visual Stat Tiles */}
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Link
              href="/calls-leads?tab=leads"
              data-sound="click"
              onKeyDown={handleLinkSpaceKey}
              className="group block rounded-3xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 focus-visible:ring-offset-2"
            >
              <Card className="theme-card-solid flex min-h-[112px] cursor-pointer flex-col justify-center border border-blue-800/35 bg-blue-600 text-white group-hover:-translate-y-0.5">
                <CardContent className="flex items-center justify-between gap-4 p-4 sm:p-6">
                  <div className="flex flex-col justify-center gap-1.5">
                    <div className="font-mono-telemetry text-3xl font-bold text-white">
                      {analytics.total_leads}
                    </div>
                    <div className="text-xs font-medium text-white/85">Leads</div>
                  </div>
                  <div className="rounded-xl border border-white/20 bg-white/15 p-2 backdrop-blur-sm">
                    <Users className="h-5 w-5 text-white" />
                  </div>
                </CardContent>
              </Card>
            </Link>

            <Link
              href="/calls-leads?tab=logs"
              data-sound="click"
              onKeyDown={handleLinkSpaceKey}
              className="group block rounded-3xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 focus-visible:ring-offset-2"
            >
              <Card className="theme-card-solid flex min-h-[112px] cursor-pointer flex-col justify-center border border-blue-800/35 bg-blue-600 text-white group-hover:-translate-y-0.5">
                <CardContent className="flex items-center justify-between gap-4 p-4 sm:p-6">
                  <div className="flex flex-col justify-center gap-1.5">
                    <div className="font-mono-telemetry text-3xl font-bold text-white">
                      {analytics.total_calls}
                    </div>
                    <div className="text-xs font-medium text-white/85">Calls</div>
                  </div>
                  <div className="rounded-xl border border-white/20 bg-white/15 p-2 backdrop-blur-sm">
                    <PhoneCall className="h-5 w-5 text-white" />
                  </div>
                </CardContent>
              </Card>
            </Link>

            <Link
              href="/analytics"
              data-sound="click"
              onKeyDown={handleLinkSpaceKey}
              className="group block rounded-3xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 focus-visible:ring-offset-2"
            >
              <Card className="theme-card-solid flex min-h-[112px] cursor-pointer flex-col justify-center border border-emerald-800/35 bg-emerald-600 text-white group-hover:-translate-y-0.5">
                <CardContent className="flex items-center justify-between gap-4 p-4 sm:p-6">
                  <div className="flex flex-col justify-center gap-1.5">
                    <div className="font-mono-telemetry text-3xl font-bold text-white">
                      {analytics.conversion_rate_pct}
                      <span className="ml-0.5 text-lg font-semibold">%</span>
                    </div>
                    <div className="text-xs font-medium text-white/85">Converted</div>
                  </div>
                  <div className="rounded-xl border border-white/20 bg-white/15 p-2 backdrop-blur-sm">
                    <CheckCircle2 className="h-5 w-5 text-white" />
                  </div>
                </CardContent>
              </Card>
            </Link>

            <Link
              href="/calls-leads?followup=overdue#follow-ups"
              data-sound="click"
              onKeyDown={handleLinkSpaceKey}
              className="group block rounded-3xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 focus-visible:ring-offset-2"
            >
              <Card
                className={
                  analytics.overdue_followups > 0
                    ? "theme-card-solid flex min-h-[112px] cursor-pointer flex-col justify-center border border-rose-800/35 bg-rose-600 text-white group-hover:-translate-y-0.5"
                    : "theme-card-solid flex min-h-[112px] cursor-pointer flex-col justify-center border border-emerald-800/35 bg-emerald-600 text-white group-hover:-translate-y-0.5"
                }
              >
                <CardContent className="flex items-center justify-between gap-4 p-4 sm:p-6">
                  <div className="flex flex-col justify-center gap-1.5">
                    <div className="font-mono-telemetry text-3xl font-bold text-white">
                      {analytics.overdue_followups}
                    </div>
                    <div className="text-xs font-medium text-white/85">
                      Overdue
                    </div>
                  </div>
                  <div className="rounded-xl border border-white/20 bg-white/15 p-2 backdrop-blur-sm">
                    <CalendarClock className="h-5 w-5 text-white" />
                  </div>
                </CardContent>
              </Card>
            </Link>
          </div>

          {/* 2 Visual Charts */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {renderCallOutcomesDonut()}

            <Card className="border border-blue-500/10 shadow-[0_12px_28px_-6px_rgba(37,99,235,0.14),0_4px_12px_-4px_rgba(59,130,246,0.08)]">
              <CardHeader className="p-5 pb-2 sm:p-6 sm:pb-2">
                <CardTitle className="text-base font-bold">Leads by Studio</CardTitle>
              </CardHeader>
              <CardContent className="h-72 p-5 pt-2 sm:p-6 sm:pt-2">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={analytics.branch_comparison}
                    margin={{ top: 12, right: 12, left: 0, bottom: 12 }}
                  >
                    <defs>
                      <linearGradient id="dashStudioLeadGradient" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#3b82f6" />
                        <stop offset="100%" stopColor="#2563eb" />
                      </linearGradient>
                      <linearGradient id="dashStudioConnectedGradient" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#93c5fd" />
                        <stop offset="100%" stopColor="#60a5fa" />
                      </linearGradient>
                    </defs>
                    <CartesianGrid vertical={false} stroke="rgba(59, 130, 246, 0.09)" />
                    <XAxis
                      dataKey="branch_name"
                      tick={{ fontSize: 11, fill: "#475569", fontWeight: 500 }}
                      axisLine={{ stroke: "#cbd5e1", strokeWidth: 1.25 }}
                      tickLine={false}
                    />
                    <YAxis
                      allowDecimals={false}
                      width={32}
                      tick={{ fontSize: 11, fill: "#475569" }}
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
                        fontSize: "12px",
                      }}
                      formatter={(value, name) => [
                        `${value ?? 0} • Click to view studio leads`,
                        String(name ?? ""),
                      ]}
                    />
                    <Bar
                      dataKey="total_leads"
                      name="Leads"
                      fill="url(#dashStudioLeadGradient)"
                      background={{ fill: "rgba(59, 130, 246, 0.05)", radius: 8 }}
                      barSize={22}
                      radius={[8, 8, 0, 0]}
                      cursor="pointer"
                      onClick={(barData) => {
                        const payload = (barData?.payload ?? barData) as
                          | { branch_id?: string; branch_name?: string }
                          | undefined;
                        if (payload?.branch_id) {
                          navigateToStudio(payload.branch_id, payload.branch_name, true);
                        }
                      }}
                      isAnimationActive={false}
                    >
                      {analytics.branch_comparison.map((entry) => (
                        <Cell
                          key={entry.branch_id}
                          fill="url(#dashStudioLeadGradient)"
                          className="cursor-pointer outline-none"
                        />
                      ))}
                    </Bar>
                    <Bar
                      dataKey="connected_calls"
                      name="Connected"
                      fill="url(#dashStudioConnectedGradient)"
                      background={{ fill: "rgba(59, 130, 246, 0.04)", radius: 8 }}
                      barSize={22}
                      radius={[8, 8, 0, 0]}
                      cursor="pointer"
                      onClick={(barData) => {
                        const payload = (barData?.payload ?? barData) as
                          | { branch_id?: string; branch_name?: string }
                          | undefined;
                        if (payload?.branch_id) {
                          navigateToStudio(payload.branch_id, payload.branch_name, true);
                        }
                      }}
                      isAnimationActive={false}
                    >
                      {analytics.branch_comparison.map((entry) => (
                        <Cell
                          key={entry.branch_id}
                          fill="url(#dashStudioConnectedGradient)"
                          className="cursor-pointer outline-none"
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>
          </div>

          {/* Below-the-fold Details Toggle */}
          <div className="pt-2">
            <button
              type="button"
              onClick={() => setShowDetails((v) => !v)}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-blue-700 hover:underline"
            >
              {showDetails ? (
                <>
                  <ChevronDown className="h-4 w-4" />
                  Hide studio details
                </>
              ) : (
                <>
                  <ChevronRight className="h-4 w-4" />
                  Show Phone Lines, AI Calls &amp; Agent Table
                </>
              )}
            </button>
          </div>

          {showDetails && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
                <Link
                  href="/calls-leads"
                  data-sound="click"
                  onKeyDown={handleLinkSpaceKey}
                  className="group block rounded-3xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 focus-visible:ring-offset-2"
                >
                  <Card className="theme-card-solid flex min-h-[112px] cursor-pointer flex-col justify-center border border-blue-800/35 bg-blue-600 text-white group-hover:-translate-y-0.5">
                    <CardContent className="flex items-center justify-between gap-4 p-4 sm:p-6">
                      <div className="flex flex-col justify-center gap-1.5">
                        <div className="font-mono-telemetry text-3xl font-bold text-white">
                          {analytics.ai_calls_today ?? 0}
                        </div>
                        <div className="text-xs font-medium text-white/85">
                          AI Calls Today ({analytics.ai_auto_fill_success_rate_pct ?? 0}% auto-filled)
                        </div>
                      </div>
                      <div className="rounded-xl border border-white/20 bg-white/15 p-2 backdrop-blur-sm">
                        <Bot className="h-5 w-5 text-white" />
                      </div>
                    </CardContent>
                  </Card>
                </Link>

                {telephony && (
                  <Link
                    href="/telephony"
                    data-sound="click"
                    onKeyDown={handleLinkSpaceKey}
                    className="group block rounded-3xl lg:col-span-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 focus-visible:ring-offset-2"
                  >
                    <Card className="h-full cursor-pointer transition-transform duration-150 group-hover:-translate-y-0.5">
                      <CardHeader className="flex flex-row items-center justify-between pb-2">
                        <CardTitle className="text-base">Central Phone Lines (2)</CardTitle>
                        <span className="text-xs font-semibold text-blue-700 group-hover:underline">
                          Phone Lines
                        </span>
                      </CardHeader>
                      <CardContent className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        {telephony.numbers.map((num) => (
                          <div
                            key={num.id}
                            className="flex items-center justify-between rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] px-3.5 py-2.5"
                          >
                            <span className="font-mono-telemetry text-sm font-semibold text-[var(--foreground)]">
                              {num.phone_e164}
                            </span>
                            <Badge variant={num.direction === "incoming" ? "info" : "success"}>
                              {num.direction}
                            </Badge>
                          </div>
                        ))}
                      </CardContent>
                    </Card>
                  </Link>
                )}
              </div>

              {analytics.employee_performance.length > 0 && (
                <Card
                  role="link"
                  tabIndex={0}
                  data-sound="click"
                  onClick={() => router.push("/team")}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      router.push("/team");
                    }
                  }}
                  className="cursor-pointer transition-transform duration-150 hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 focus-visible:ring-offset-2"
                >
                  <CardHeader className="flex flex-row items-center justify-between pb-2">
                    <CardTitle className="text-base">Agent Productivity</CardTitle>
                    <span className="text-xs font-semibold text-blue-700">Studios &amp; Trainers</span>
                  </CardHeader>
                  <CardContent>
                    <div className="max-h-[calc(100vh-300px)] overflow-x-auto overflow-y-auto">
                      <table className="w-full text-left text-sm">
                        <thead className="sticky top-0 z-10 bg-blue-50 text-slate-700">
                          <tr className="border-b border-[var(--border)] text-xs uppercase text-slate-700">
                            <th className="py-2.5 pr-4">Agent</th>
                            <th className="py-2.5 pr-4">Branch</th>
                            <th className="py-2.5 pr-4 text-right">Leads</th>
                            <th className="py-2.5 pr-4 text-right">Converted</th>
                            <th className="py-2.5 pr-4 text-right">Calls</th>
                            <th className="py-2.5 text-right">Pending</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[var(--border-subtle)]">
                          {analytics.employee_performance.map((emp) => (
                            <tr key={emp.user_id} className="hover:bg-blue-50/60">
                              <td className="py-2.5 pr-4 font-medium text-[var(--foreground)]">
                                {emp.full_name}
                              </td>
                              <td className="py-2.5 pr-4 text-xs text-[var(--text-body)]">
                                {emp.branch_name || "—"}
                              </td>
                              <td className="font-mono-telemetry py-2.5 pr-4 text-right">
                                {emp.assigned_leads}
                              </td>
                              <td className="font-mono-telemetry py-2.5 pr-4 text-right text-emerald-700">
                                {emp.converted_leads}
                              </td>
                              <td className="font-mono-telemetry py-2.5 pr-4 text-right">
                                {emp.total_calls}
                              </td>
                              <td className="font-mono-telemetry py-2.5 text-right">
                                {emp.pending_followups}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </CardContent>
                </Card>
              )}

              {auditLogs.length > 0 && (
                <Link
                  href="/audit-logs"
                  data-sound="click"
                  onKeyDown={handleLinkSpaceKey}
                  className="group block rounded-3xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 focus-visible:ring-offset-2"
                >
                  <Card className="cursor-pointer transition-transform duration-150 group-hover:-translate-y-0.5">
                    <CardHeader className="flex flex-row items-center justify-between pb-2">
                      <CardTitle className="text-base">Recent Activity</CardTitle>
                      <span className="text-xs font-semibold text-blue-700 group-hover:underline">
                        View all
                      </span>
                    </CardHeader>
                    <CardContent className="space-y-2">
                      {auditLogs.slice(0, 5).map((log) => (
                        <div
                          key={log.id}
                          className="flex items-center justify-between gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-3.5 py-2 text-xs"
                        >
                          <div className="flex items-center gap-2">
                            <Badge variant={statusToBadgeVariant(log.status)}>{log.action}</Badge>
                            <span className="text-[var(--text-body)]">{log.actor_name || "System"}</span>
                          </div>
                          <span className="text-[var(--muted-foreground)]">
                            {formatUtcToLocal(log.created_at)}
                          </span>
                        </div>
                      ))}
                    </CardContent>
                  </Card>
                </Link>
              )}
            </div>
          )}
        </>
      )}

      {user?.role === "branch_admin" && (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <Link
              href="/calls-leads?tab=leads"
              data-sound="click"
              onKeyDown={handleLinkSpaceKey}
              className="group block rounded-3xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 focus-visible:ring-offset-2"
            >
              <Card className="theme-card-solid flex min-h-[112px] cursor-pointer flex-col justify-center border border-blue-800/35 bg-blue-600 text-white group-hover:-translate-y-0.5">
                <CardContent className="flex items-center justify-between gap-4 p-4 sm:p-6">
                  <div className="flex flex-col justify-center gap-1.5">
                    <div className="font-mono-telemetry text-3xl font-bold text-white">{newLeadsCount}</div>
                    <div className="text-xs font-medium text-white/85">New Leads</div>
                  </div>
                  <div className="rounded-xl border border-white/20 bg-white/15 p-2 backdrop-blur-sm">
                    <Users className="h-5 w-5 text-white" />
                  </div>
                </CardContent>
              </Card>
            </Link>

            <Link
              href="/calls-leads?followup=overdue#follow-ups"
              data-sound="click"
              onKeyDown={handleLinkSpaceKey}
              className="group block rounded-3xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 focus-visible:ring-offset-2"
            >
              <Card
                className={
                  analytics.overdue_followups > 0
                    ? "theme-card-solid flex min-h-[112px] cursor-pointer flex-col justify-center border border-rose-800/35 bg-rose-600 text-white group-hover:-translate-y-0.5"
                    : "theme-card-solid flex min-h-[112px] cursor-pointer flex-col justify-center border border-emerald-800/35 bg-emerald-600 text-white group-hover:-translate-y-0.5"
                }
              >
                <CardContent className="flex items-center justify-between gap-4 p-4 sm:p-6">
                  <div className="flex flex-col justify-center gap-1.5">
                    <div className="font-mono-telemetry text-3xl font-bold text-white">
                      {analytics.overdue_followups}
                    </div>
                    <div className="text-xs font-medium text-white/85">
                      Overdue Follow-ups
                    </div>
                  </div>
                  <div className="rounded-xl border border-white/20 bg-white/15 p-2 backdrop-blur-sm">
                    <CalendarClock className="h-5 w-5 text-white" />
                  </div>
                </CardContent>
              </Card>
            </Link>

            <Link
              href="/analytics"
              data-sound="click"
              onKeyDown={handleLinkSpaceKey}
              className="group block rounded-3xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 focus-visible:ring-offset-2"
            >
              <Card className="theme-card-solid flex min-h-[112px] cursor-pointer flex-col justify-center border border-emerald-800/35 bg-emerald-600 text-white group-hover:-translate-y-0.5">
                <CardContent className="flex items-center justify-between gap-4 p-4 sm:p-6">
                  <div className="flex flex-col justify-center gap-1.5">
                    <div className="font-mono-telemetry text-3xl font-bold text-white">
                      {analytics.conversion_rate_pct}
                      <span className="ml-0.5 text-lg font-semibold">%</span>
                    </div>
                    <div className="text-xs font-medium text-white/85">Conversion</div>
                  </div>
                  <div className="rounded-xl border border-white/20 bg-white/15 p-2 backdrop-blur-sm">
                    <CheckCircle2 className="h-5 w-5 text-white" />
                  </div>
                </CardContent>
              </Card>
            </Link>
          </div>

          {renderCallOutcomesDonut()}
        </>
      )}

      {user?.role === "team_leader" && (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Link
              href="/calls-leads?tab=leads"
              data-sound="click"
              onKeyDown={handleLinkSpaceKey}
              className="group block rounded-3xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 focus-visible:ring-offset-2"
            >
              <Card className="theme-card-solid flex min-h-[112px] cursor-pointer flex-col justify-center border border-blue-800/35 bg-blue-600 text-white group-hover:-translate-y-0.5">
                <CardContent className="flex items-center justify-between gap-4 p-4 sm:p-6">
                  <div className="flex flex-col justify-center gap-1.5">
                    <div className="font-mono-telemetry text-3xl font-bold text-white">
                      {analytics.total_leads}
                    </div>
                    <div className="text-xs font-medium text-white/85">Team Leads</div>
                  </div>
                  <div className="rounded-xl border border-white/20 bg-white/15 p-2 backdrop-blur-sm">
                    <Users className="h-5 w-5 text-white" />
                  </div>
                </CardContent>
              </Card>
            </Link>

            <Link
              href="/calls-leads?followup=overdue#follow-ups"
              data-sound="click"
              onKeyDown={handleLinkSpaceKey}
              className="group block rounded-3xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 focus-visible:ring-offset-2"
            >
              <Card
                className={
                  analytics.overdue_followups > 0
                    ? "theme-card-solid flex min-h-[112px] cursor-pointer flex-col justify-center border border-rose-800/35 bg-rose-600 text-white group-hover:-translate-y-0.5"
                    : "theme-card-solid flex min-h-[112px] cursor-pointer flex-col justify-center border border-emerald-800/35 bg-emerald-600 text-white group-hover:-translate-y-0.5"
                }
              >
                <CardContent className="flex items-center justify-between gap-4 p-4 sm:p-6">
                  <div className="flex flex-col justify-center gap-1.5">
                    <div className="font-mono-telemetry text-3xl font-bold text-white">
                      {analytics.overdue_followups}
                    </div>
                    <div className="text-xs font-medium text-white/85">
                      Overdue Follow-ups
                    </div>
                  </div>
                  <div className="rounded-xl border border-white/20 bg-white/15 p-2 backdrop-blur-sm">
                    <CalendarClock className="h-5 w-5 text-white" />
                  </div>
                </CardContent>
              </Card>
            </Link>
          </div>

          {analytics.total_calls > 0 && renderCallOutcomesDonut()}
        </>
      )}
    </div>
  );
}
