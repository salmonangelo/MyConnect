"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Sliders, Users } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch, ApiError } from "@/lib/api-client";
import type { AnalyticsSummary, Branch, PaginatedLeads, UserSummary } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

export default function RoutingAndQueuePage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();

  const [msg, setMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [capInputs, setCapInputs] = useState<Record<string, string>>({});
  const [callerCaps, setCallerCaps] = useState<Record<string, string>>({});
  const [overrideLeadId, setOverrideLeadId] = useState("");
  const [overrideAssigneeId, setOverrideAssigneeId] = useState("");
  const [overrideReason, setOverrideReason] = useState("");

  const { data: branches = [] } = useQuery({
    queryKey: ["branches"],
    queryFn: () => apiFetch<Branch[]>("/branches"),
    enabled: Boolean(user),
  });

  const { data: users = [] } = useQuery({
    queryKey: ["users"],
    queryFn: () => apiFetch<UserSummary[]>("/users"),
    enabled: Boolean(user),
  });

  const { data: leadsPage } = useQuery({
    queryKey: ["leads", "routing-queue"],
    queryFn: () => apiFetch<PaginatedLeads>("/leads?page=1&page_size=25"),
    enabled: Boolean(user),
  });

  const { data: analytics } = useQuery({
    queryKey: ["analytics", "routing-load"],
    queryFn: () => apiFetch<AnalyticsSummary>("/analytics/summary"),
    enabled: Boolean(user),
  });

  const branchCapMutation = useMutation({
    mutationFn: ({ branchId, cap }: { branchId: string; cap: number }) =>
      apiFetch(`/branches/${branchId}/load-cap`, {
        method: "PATCH",
        body: JSON.stringify({ default_caller_load_cap: cap, reason: "Manager studio cap adjustment" }),
      }),
    onSuccess: () => {
      setErrMsg(null);
      setMsg("Studio default load cap updated and queued leads re-evaluated.");
      queryClient.invalidateQueries();
    },
    onError: (err) => setErrMsg(err instanceof ApiError ? err.message : "Failed to update cap"),
  });

  const callerCapMutation = useMutation({
    mutationFn: ({
      userId,
      maxLoadCap,
      isOnLeave,
    }: {
      userId: string;
      maxLoadCap?: number | null;
      isOnLeave?: boolean;
    }) =>
      apiFetch(`/users/${userId}/load-cap`, {
        method: "PATCH",
        body: JSON.stringify({
          ...(maxLoadCap !== undefined ? { max_load_cap: maxLoadCap } : {}),
          ...(isOnLeave !== undefined ? { is_on_leave: isOnLeave } : {}),
          reason: "Manager caller availability/cap update",
        }),
      }),
    onSuccess: () => {
      setErrMsg(null);
      setMsg("Consultant availability/load cap updated.");
      queryClient.invalidateQueries();
    },
    onError: (err) => setErrMsg(err instanceof ApiError ? err.message : "Failed to update consultant"),
  });

  const overrideMutation = useMutation({
    mutationFn: () =>
      apiFetch("/leads/assign", {
        method: "POST",
        body: JSON.stringify({
          lead_ids: [overrideLeadId],
          assigned_to_user_id: overrideAssigneeId,
          reason: overrideReason,
        }),
      }),
    onSuccess: () => {
      setErrMsg(null);
      setMsg("Lead assignment overridden and recorded in activity log.");
      setOverrideLeadId("");
      setOverrideReason("");
      queryClient.invalidateQueries();
    },
    onError: (err) => setErrMsg(err instanceof ApiError ? err.message : "Override failed"),
  });

  const queuedLeads = (leadsPage?.items || []).filter(
    (l) => l.assignment_status === "queued_unmatched" || l.assignment_status === "queued_at_cap" || !l.assigned_to_user_id
  );
  const allLeads = leadsPage?.items || [];
  const callers = users.filter((u) => u.role === "employee");

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-[var(--foreground)]">
          Lead Assignment
        </h1>
        <p className="text-sm text-[var(--muted-foreground)]">
          Manage studio caller caps, consultant leave status, auto-assign next lead, and manual overrides.
        </p>
      </div>

      {errMsg && (
        <div role="alert" className="rounded-lg bg-rose-600 px-4 py-2.5 text-xs font-medium text-white shadow-sm">
          {errMsg}
        </div>
      )}
      {msg && (
        <div className="flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2.5 text-xs font-medium text-white shadow-sm">
          <CheckCircle2 className="h-4 w-4" />
          {msg}
        </div>
      )}

      {/* Routing & Queue KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Card className="theme-card-solid flex min-h-[116px] flex-col justify-center border border-blue-800/35 bg-blue-600 text-white hover:-translate-y-0.5">
          <CardContent className="flex flex-col justify-center gap-2 p-4 sm:p-6">
            <CardDescription className="text-xs font-medium text-blue-100/90">
              Active Studios
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {branches.length}
            </CardTitle>
            <p className="text-xs text-blue-100/90">Geo-routing enabled locations</p>
          </CardContent>
        </Card>
        <Card className="theme-card-solid flex min-h-[116px] flex-col justify-center border border-blue-800/35 bg-blue-600 text-white hover:-translate-y-0.5">
          <CardContent className="flex flex-col justify-center gap-2 p-4 sm:p-6">
            <CardDescription className="text-xs font-medium text-blue-100/90">
              Available Consultants
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {callers.filter((c) => !c.is_on_leave).length} / {callers.length}
            </CardTitle>
            <p className="text-xs text-blue-100/90">Active capacity for lead allocation</p>
          </CardContent>
        </Card>
        <Card
          className={
            queuedLeads.length > 0
              ? "theme-card-solid flex min-h-[116px] flex-col justify-center border border-amber-700/35 bg-amber-500 text-slate-900 hover:-translate-y-0.5"
              : "theme-card-solid flex min-h-[116px] flex-col justify-center border border-emerald-800/35 bg-emerald-600 text-white hover:-translate-y-0.5"
          }
        >
          <CardContent className="flex flex-col justify-center gap-2 p-4 sm:p-6">
            <CardDescription
              className={
                queuedLeads.length > 0
                  ? "text-xs font-semibold text-slate-900/80"
                  : "text-xs font-medium text-emerald-100"
              }
            >
              Queued Leads
            </CardDescription>
            <CardTitle
              className={`font-mono-telemetry text-2xl font-bold ${
                queuedLeads.length > 0 ? "text-slate-900" : "text-white"
              }`}
            >
              {queuedLeads.length}
            </CardTitle>
            <p
              className={
                queuedLeads.length > 0
                  ? "text-xs font-medium text-slate-900/80"
                  : "text-xs text-emerald-100"
              }
            >
              {queuedLeads.length > 0 ? "Awaiting branch capacity or match" : "All leads routed cleanly"}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Studio Load Caps */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Sliders className="h-4 w-4 text-blue-700" />
            Studio Default Caller Load Caps
          </CardTitle>
          <CardDescription>
            Workload = open leads + pending follow-ups. Increasing a cap triggers Auto-assign next lead for waiting enquiries.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid grid-cols-1 gap-3 md:grid-cols-3">
          {branches.map((b) => (
            <div key={b.id} className="rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-[var(--foreground)]">{b.name}</span>
                {b.is_default_queue && <Badge variant="info">Default Queue</Badge>}
              </div>
              <div className="text-xs text-[var(--muted-foreground)]">
                Code: {b.code} • Current Cap: {b.default_caller_load_cap ?? 25}
              </div>
              <div className="flex gap-2">
                <Input
                  type="number"
                  min={1}
                  max={500}
                  placeholder={String(b.default_caller_load_cap ?? 25)}
                  value={capInputs[b.id] ?? ""}
                  onChange={(e) => setCapInputs((prev) => ({ ...prev, [b.id]: e.target.value }))}
                  className="h-8 text-xs"
                />
                <Button
                  size="sm"
                  onClick={() => {
                    const val = Number(capInputs[b.id] || b.default_caller_load_cap || 25);
                    branchCapMutation.mutate({ branchId: b.id, cap: val });
                  }}
                >
                  Save Cap
                </Button>
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      {/* Caller Load & Leave Controls */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Users className="h-4 w-4 text-blue-700" />
            Fitness Consultant Workload &amp; Leave Status
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="max-h-[calc(100vh-300px)] overflow-x-auto overflow-y-auto">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 z-10 bg-blue-50 text-slate-700">
                <tr className="border-b border-[var(--border)] text-xs uppercase text-slate-700">
                  <th className="py-2 pr-3">Consultant</th>
                  <th className="py-2 pr-3">Studio</th>
                  <th className="py-2 pr-3">Workload / Cap</th>
                  <th className="py-2 pr-3">Leave Status</th>
                  <th className="py-2">Update Cap</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {callers.map((c) => {
                  const perf = analytics?.employee_performance.find((p) => p.user_id === c.id);
                  return (
                    <tr key={c.id} className="hover:bg-blue-50/60">
                      <td className="py-2.5 pr-3 font-medium text-[var(--foreground)]">
                        {c.full_name}{" "}
                        <span className="font-mono-telemetry text-xs text-[var(--muted-foreground)]">{c.extension}</span>
                      </td>
                      <td className="py-2.5 pr-3 text-xs text-[var(--text-body)]">{c.branch_name}</td>
                      <td className="py-2.5 pr-3 font-mono-telemetry text-xs">
                        {perf ? `${perf.total_workload} / ${perf.effective_load_cap}` : `— / ${c.max_load_cap ?? "Studio"}`}
                      </td>
                      <td className="py-2.5 pr-3">
                        <Button
                          size="sm"
                          variant={c.is_on_leave ? "destructive" : "outline"}
                          onClick={() =>
                            callerCapMutation.mutate({ userId: c.id, isOnLeave: !c.is_on_leave })
                          }
                        >
                          {c.is_on_leave ? "On Leave (Click to Return)" : "Available"}
                        </Button>
                      </td>
                      <td className="py-2.5 flex gap-2">
                        <Input
                          type="number"
                          min={1}
                          max={500}
                          placeholder={String(c.max_load_cap ?? "")}
                          value={callerCaps[c.id] ?? ""}
                          onChange={(e) => setCallerCaps((p) => ({ ...p, [c.id]: e.target.value }))}
                          className="h-8 w-24 text-xs"
                        />
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => {
                            const raw = callerCaps[c.id];
                            if (!raw) return;
                            callerCapMutation.mutate({ userId: c.id, maxLoadCap: Number(raw) });
                          }}
                        >
                          Set
                        </Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      {/* Queued Leads & Manager Override */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-amber-600" />
              Queued / Unassigned Leads ({queuedLeads.length})
            </CardTitle>
            <CardDescription>
              Leads waiting due to unmatched location or studio callers at load cap.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 max-h-72 overflow-y-auto">
            {queuedLeads.length === 0 ? (
              <p className="text-xs text-[var(--muted-foreground)]">No leads currently waiting in queue.</p>
            ) : (
              queuedLeads.map((l) => (
                <div
                  key={l.id}
                  className="flex items-center justify-between rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-3 text-xs"
                >
                  <div>
                    <div className="font-semibold text-[var(--foreground)]">{l.customer_name}</div>
                    <div className="text-[var(--muted-foreground)]">
                      {l.goal || l.customer_company} • {l.branch_name} • {l.assignment_status}
                    </div>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setOverrideLeadId(l.id)}
                  >
                    Select
                  </Button>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Manager Override Reassignment</CardTitle>
            <CardDescription>
              Reassign any studio lead with a mandatory audit reason.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="space-y-1">
              <label htmlFor="ovr-lead" className="text-xs font-medium text-[var(--text-body)]">
                Select Lead
              </label>
              <Select
                id="ovr-lead"
                value={overrideLeadId}
                onChange={(e) => setOverrideLeadId(e.target.value)}
              >
                <option value="">Choose a lead...</option>
                {allLeads.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.customer_name} ({l.branch_name}) — {l.assigned_to_name || "Queued"}
                  </option>
                ))}
              </Select>
            </div>

            <div className="space-y-1">
              <label htmlFor="ovr-user" className="text-xs font-medium text-[var(--text-body)]">
                Assign to Fitness Consultant
              </label>
              <Select
                id="ovr-user"
                value={overrideAssigneeId}
                onChange={(e) => setOverrideAssigneeId(e.target.value)}
              >
                <option value="">Choose consultant...</option>
                {callers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.full_name} ({c.branch_name} • {c.extension})
                  </option>
                ))}
              </Select>
            </div>

            <div className="space-y-1">
              <label htmlFor="ovr-reason" className="text-xs font-medium text-[var(--text-body)]">
                Override Reason (Required for Activity Log)
              </label>
              <Input
                id="ovr-reason"
                placeholder="e.g., Consultant on break; priority trial booking"
                value={overrideReason}
                onChange={(e) => setOverrideReason(e.target.value)}
              />
            </div>

            <Button
              disabled={!overrideLeadId || !overrideAssigneeId || !overrideReason.trim() || overrideMutation.isPending}
              onClick={() => overrideMutation.mutate()}
              className="w-full"
            >
              Override &amp; Audit Assignment
            </Button>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
