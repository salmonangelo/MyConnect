"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart,
  Bar,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ArrowRight,
  Bot,
  Building2,
  CalendarClock,
  CheckCircle2,
  PhoneCall,
  PhoneIncoming,
  PhoneOutgoing,
  Users,
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch } from "@/lib/api-client";
import type { AnalyticsSummary, AuditLogItem, TelephonyConfig } from "@/lib/types";
import { formatDuration, formatUtcToLocal } from "@/lib/utils";
import { Badge, statusToBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function DashboardPage() {
  const { user } = useAuth();

  const { data: analytics, isLoading } = useQuery({
    queryKey: ["analytics", "summary"],
    queryFn: () => apiFetch<AnalyticsSummary>("/analytics/summary"),
    enabled: Boolean(user),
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

  if (isLoading || !analytics) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="theme-card h-28 animate-pulse rounded-2xl border" />
          ))}
        </div>
        <div className="theme-card h-72 animate-pulse rounded-2xl border" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[var(--foreground)]">
            {user?.role === "super_admin" && "Head Office Command Center"}
            {user?.role === "branch_admin" && `${user.branch_name || "Studio"} Operations`}
            {user?.role === "team_leader" && "Head Trainer Pod Overview"}
            {user?.role === "employee" && "Fitness Consultant Desk"}
          </h1>
          <p className="text-sm text-[var(--muted-foreground)]">
            Live studio enquiry, trial booking, and call metrics scoped to your hierarchy.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button asChild variant="outline" size="sm">
            <Link href="/leads">
              Manage Leads
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </Button>
          <Button asChild size="sm">
            <Link href="/workspace">
              Open Call Workspace
              <PhoneCall className="h-3.5 w-3.5" />
            </Link>
          </Button>
        </div>
      </div>

      {/* KPI Strip */}
      <div
        className={`grid grid-cols-1 gap-4 sm:grid-cols-2 ${
          user?.role === "super_admin" || user?.role === "branch_admin"
            ? "lg:grid-cols-5"
            : "lg:grid-cols-4"
        }`}
      >
        <Card className="border-blue-700 bg-blue-700 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="flex items-center justify-between text-blue-100/90">
              <span>{user?.role === "super_admin" ? "Active Branches & Leads" : "Scoped Leads"}</span>
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-800 text-white/90">
                <Users className="h-4 w-4" />
              </span>
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {analytics.total_leads}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-blue-100/90">
            {user?.role === "super_admin"
              ? `${analytics.total_branches} branches • ${analytics.total_employees} active agents`
              : `${analytics.converted_leads} converted (${analytics.conversion_rate_pct}%)`}
          </CardContent>
        </Card>

        <Card className="border-blue-600 bg-blue-600 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="flex items-center justify-between text-blue-100/90">
              <span>Call Attempts vs Connected</span>
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-700 text-white/90">
                <PhoneCall className="h-4 w-4" />
              </span>
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {analytics.total_calls}{" "}
              <span className="text-sm font-medium text-blue-100/90">
                / {analytics.answered_calls} connected
              </span>
            </CardTitle>
          </CardHeader>
          <CardContent className="flex items-center gap-3 text-xs text-blue-100/90">
            <span className="inline-flex items-center gap-1">
              <PhoneIncoming className="h-3 w-3 text-white/90" />
              {analytics.incoming_calls} in
            </span>
            <span className="inline-flex items-center gap-1">
              <PhoneOutgoing className="h-3 w-3 text-blue-100/90" />
              {analytics.outgoing_calls} out
            </span>
            <span>{formatDuration(analytics.total_call_duration_seconds)} talk</span>
          </CardContent>
        </Card>

        <Card className="border-emerald-600 bg-emerald-600 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="flex items-center justify-between text-emerald-100">
              <span>Lead Conversion Rate</span>
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-700 text-white/90">
                <CheckCircle2 className="h-4 w-4" />
              </span>
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {analytics.conversion_rate_pct}%
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-emerald-100">
            {analytics.converted_leads} converted out of {analytics.eligible_leads} eligible leads
          </CardContent>
        </Card>

        <Card
          className={
            analytics.overdue_followups > 0
              ? "border-rose-600 bg-rose-600 text-white"
              : "border-amber-500 bg-amber-500 text-white"
          }
        >
          <CardHeader className="pb-1">
            <CardDescription
              className={`flex items-center justify-between ${
                analytics.overdue_followups > 0 ? "text-rose-100" : "text-amber-50"
              }`}
            >
              <span>Follow-up SLA</span>
              <span
                className={`flex h-8 w-8 items-center justify-center rounded-lg text-white/90 ${
                  analytics.overdue_followups > 0 ? "bg-rose-700" : "bg-amber-600"
                }`}
              >
                <CalendarClock className="h-4 w-4" />
              </span>
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {analytics.followup_completion_rate_pct}%
            </CardTitle>
          </CardHeader>
          <CardContent
            className={`text-xs ${
              analytics.overdue_followups > 0 ? "text-rose-100" : "text-amber-50"
            }`}
          >
            {analytics.pending_followups} pending •{" "}
            <span className="font-semibold text-white">
              {analytics.overdue_followups} overdue
            </span>
          </CardContent>
        </Card>

        {(user?.role === "super_admin" || user?.role === "branch_admin") && (
          <Card className="border-blue-700 bg-blue-700 text-white">
            <CardHeader className="pb-1">
              <CardDescription className="flex items-center justify-between text-blue-100/90">
                <span>AI Calls</span>
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-800 text-white/90">
                  <Bot className="h-4 w-4" />
                </span>
              </CardDescription>
              <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
                {analytics.ai_calls_today ?? 0}{" "}
                <span className="text-sm font-medium text-blue-100/90">today</span>
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-blue-100/90">
              {analytics.ai_auto_fill_success_rate_pct ?? 0}% auto-fill rate ({analytics.ai_calls_total ?? 0} total)
            </CardContent>
          </Card>
        )}
      </div>

      {/* Central Telephony Two-Number Invariant Card for Super Admin */}
      {user?.role === "super_admin" && telephony && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Central Telephony & Two-Number Invariant</CardTitle>
              <CardDescription>
                Central Exotel / Practice Voice configuration shared across all Chennai studios.
              </CardDescription>
            </div>
            <div className="flex items-center gap-2">
              <Badge variant={telephony.is_active ? "success" : "warning"}>
                {telephony.provider_type.toUpperCase()} • {telephony.is_active ? "Active" : "Inactive"}
              </Badge>
              <Button asChild variant="outline" size="sm">
                <Link href="/telephony">Configure</Link>
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {telephony.numbers.map((num) => (
                <div
                  key={num.id}
                  className="flex items-center justify-between rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5"
                >
                  <div>
                    <div className="text-xs font-medium uppercase tracking-wide text-[var(--muted-foreground)]">
                      Central {num.direction} Virtual Number
                    </div>
                    <div className="font-mono-telemetry mt-0.5 text-base font-semibold text-[var(--foreground)]">
                      {num.phone_e164}
                    </div>
                  </div>
                  <Badge variant={num.direction === "incoming" ? "info" : "success"}>
                    {num.direction}
                  </Badge>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Charts + Breakdown */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>
              {analytics.branch_comparison.length > 1
                ? "Leads by Studio (Enquiries vs Connected Calls)"
                : "Leads by Stage & Goal"}
            </CardTitle>
            <CardDescription>Live trial-to-join funnel across Chennai studios</CardDescription>
          </CardHeader>
          <CardContent className="h-80 pt-2">
            {analytics.branch_comparison.length > 1 ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={analytics.branch_comparison}
                  margin={{ top: 16, right: 16, left: 4, bottom: 16 }}
                >
                  <CartesianGrid vertical={false} stroke="#e2e8f0" />
                  <XAxis
                    dataKey="branch_name"
                    tick={{ fontSize: 12, fill: "#475569", fontWeight: 500 }}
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
                    labelStyle={{ color: "#2563eb", fontWeight: 600, marginBottom: "2px" }}
                  />
                  <Bar
                    dataKey="total_leads"
                    name="Leads"
                    fill="#2563eb"
                    barSize={24}
                    radius={[8, 8, 0, 0]}
                    isAnimationActive={false}
                  />
                  <Bar
                    dataKey="connected_calls"
                    name="Connected Calls"
                    fill="#60a5fa"
                    barSize={24}
                    radius={[8, 8, 0, 0]}
                    isAnimationActive={false}
                  />
                  <Bar
                    dataKey="converted_leads"
                    name="Joined"
                    fill="#1d4ed8"
                    barSize={24}
                    radius={[8, 8, 0, 0]}
                    isAnimationActive={false}
                  />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={analytics.lead_funnel}
                  margin={{ top: 16, right: 16, left: 4, bottom: 24 }}
                >
                  <CartesianGrid vertical={false} stroke="#e2e8f0" />
                  <XAxis
                    dataKey="status"
                    interval={0}
                    angle={-30}
                    textAnchor="end"
                    height={56}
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
                    labelStyle={{ color: "#2563eb", fontWeight: 600, marginBottom: "2px" }}
                  />
                  <Bar
                    dataKey="count"
                    name="Leads"
                    fill="#2563eb"
                    barSize={30}
                    radius={[8, 8, 0, 0]}
                    isAnimationActive={false}
                  />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Call Outcomes</CardTitle>
            <CardDescription>Telephony disposition split</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {[
              { label: "Answered / Connected", value: analytics.answered_calls, variant: "success" as const },
              { label: "Missed", value: analytics.missed_calls, variant: "danger" as const },
              { label: "Busy", value: analytics.busy_calls, variant: "warning" as const },
              { label: "No Answer", value: analytics.no_answer_calls, variant: "neutral" as const },
              { label: "Failed", value: analytics.failed_calls, variant: "danger" as const },
            ].map((row) => (
              <div
                key={row.label}
                className="flex items-center justify-between rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-3.5 py-2.5"
              >
                <span className="text-xs font-medium text-[var(--text-body)]">{row.label}</span>
                <Badge variant={row.variant} className="font-mono-telemetry">
                  {row.value}
                </Badge>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      {/* Employee Performance Table */}
      {analytics.employee_performance.length > 0 && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Agent Productivity</CardTitle>
              <CardDescription>Scoped call volume, conversions, and follow-up load</CardDescription>
            </div>
            <Building2 className="h-4 w-4 text-[var(--muted-foreground)]" />
          </CardHeader>
          <CardContent>
            <div className="max-h-[calc(100vh-300px)] overflow-x-auto overflow-y-auto">
              <table className="w-full text-left text-sm">
                <thead className="sticky top-0 z-10 bg-blue-50 text-slate-700">
                  <tr className="border-b border-[var(--border)] text-xs uppercase text-slate-700">
                    <th className="py-2.5 pr-4">Agent</th>
                    <th className="py-2.5 pr-4">Extension</th>
                    <th className="py-2.5 pr-4">Branch</th>
                    <th className="py-2.5 pr-4 text-right">Leads</th>
                    <th className="py-2.5 pr-4 text-right">Converted</th>
                    <th className="py-2.5 pr-4 text-right">Calls</th>
                    <th className="py-2.5 pr-4 text-right">Connected</th>
                    <th className="py-2.5 text-right">Pending Follow-ups</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {analytics.employee_performance.map((emp) => (
                    <tr key={emp.user_id} className="hover:bg-blue-50/60">
                      <td className="py-2.5 pr-4 font-medium text-[var(--foreground)]">{emp.full_name}</td>
                      <td className="font-mono-telemetry py-2.5 pr-4 text-xs text-[var(--text-body)]">
                        {emp.extension || "—"}
                      </td>
                      <td className="py-2.5 pr-4 text-xs text-[var(--text-body)]">{emp.branch_name || "—"}</td>
                      <td className="font-mono-telemetry py-2.5 pr-4 text-right">{emp.assigned_leads}</td>
                      <td className="font-mono-telemetry py-2.5 pr-4 text-right text-emerald-700">
                        {emp.converted_leads}
                      </td>
                      <td className="font-mono-telemetry py-2.5 pr-4 text-right">{emp.total_calls}</td>
                      <td className="font-mono-telemetry py-2.5 pr-4 text-right">{emp.connected_calls}</td>
                      <td className="font-mono-telemetry py-2.5 text-right">{emp.pending_followups}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Recent Audit Feed for Super Admin */}
      {user?.role === "super_admin" && auditLogs.length > 0 && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Recent Security & Administrative Activity</CardTitle>
              <CardDescription>Immutable organization audit stream</CardDescription>
            </div>
            <Button asChild variant="outline" size="sm">
              <Link href="/audit-logs">View all logs</Link>
            </Button>
          </CardHeader>
          <CardContent className="space-y-2">
            {auditLogs.slice(0, 5).map((log) => (
              <div
                key={log.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-3.5 py-2.5 text-xs"
              >
                <div className="flex items-center gap-2">
                  <Badge variant={statusToBadgeVariant(log.status)}>{log.action}</Badge>
                  <span className="text-[var(--text-body)]">{log.actor_name || "System"}</span>
                </div>
                <span className="text-[var(--muted-foreground)]">{formatUtcToLocal(log.created_at)}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
