"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bot,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  PhoneCall,
  Plus,
  Sparkles,
  UserRound,
} from "lucide-react";
import WorkspacePage from "@/app/(app)/workspace/page";
import LeadsPage from "@/app/(app)/leads/page";
import { useAuth } from "@/lib/auth-context";
import { apiFetch, ApiError } from "@/lib/api-client";
import { playError, playSuccess } from "@/lib/sound";
import type { AnalyticsSummary, CallRecord, FollowUpItem, PaginatedLeads } from "@/lib/types";
import { cn, formatUtcToLocal } from "@/lib/utils";
import { Badge, statusToBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

type CallsLeadsTab = "workspace" | "leads";

const TABS: Array<{ id: CallsLeadsTab; label: string }> = [
  { id: "workspace", label: "Call Workspace" },
  { id: "leads", label: "Leads" },
];

function normalizeTab(raw: string | null): CallsLeadsTab {
  return raw === "leads" ? "leads" : "workspace";
}

function CallsLeadsContent() {
  const { user, hasPermission } = useAuth();
  const queryClient = useQueryClient();
  const searchParams = useSearchParams();
  const [activeTab, setActiveTab] = useState<CallsLeadsTab>(() =>
    normalizeTab(searchParams.get("tab"))
  );

  // Synced lead selection from Workspace dropdown (#workspace-lead-select)
  const [selectedLeadId, setSelectedLeadId] = useState<string | null>(null);

  // Follow-ups state
  const [showSchedule, setShowSchedule] = useState(false);
  const [showCompleted, setShowCompleted] = useState(false);
  const [overdueOnly, setOverdueOnly] = useState(
    () => searchParams.get("followup") === "overdue"
  );
  const [leadId, setLeadId] = useState("");
  const [title, setTitle] = useState("");
  const [dueAt, setDueAt] = useState(() =>
    new Date(Date.now() + 3600_000).toISOString().slice(0, 16)
  );
  const [fuError, setFuError] = useState<string | null>(null);

  useEffect(() => {
    setActiveTab(normalizeTab(searchParams.get("tab")));
    setOverdueOnly(searchParams.get("followup") === "overdue");
  }, [searchParams]);

  const handleSelectTab = (tab: CallsLeadsTab) => {
    setActiveTab(tab);
    if (typeof window !== "undefined") {
      const nextUrl = tab === "workspace" ? "/calls-leads" : "/calls-leads?tab=leads";
      window.history.replaceState(null, "", nextUrl);
    }
  };

  const { data: followups = [], isLoading: fuLoading } = useQuery({
    queryKey: ["followups"],
    queryFn: () => apiFetch<FollowUpItem[]>("/follow-ups"),
    enabled: Boolean(user),
  });

  const { data: workspaceLeadsPage } = useQuery({
    queryKey: ["leads", "workspace"],
    queryFn: () => apiFetch<PaginatedLeads>("/leads?page=1&page_size=50"),
    enabled: Boolean(user),
  });

  const { data: recentCallsPage } = useQuery({
    queryKey: ["calls", "workspace"],
    queryFn: () => apiFetch<{ items: CallRecord[] }>("/calls?page=1&page_size=10"),
    enabled: Boolean(user),
  });

  const canReadAnalytics = Boolean(user) && hasPermission("analytics:read");
  const { data: analyticsSummary } = useQuery({
    queryKey: ["analytics", "summary", "workspace-pill"],
    queryFn: () => apiFetch<AnalyticsSummary>("/analytics/summary"),
    enabled: canReadAnalytics,
  });

  const createFollowUpMutation = useMutation({
    mutationFn: () =>
      apiFetch("/follow-ups", {
        method: "POST",
        body: JSON.stringify({
          lead_id: leadId || workspaceLeadsPage?.items[0]?.id,
          title,
          due_at: new Date(dueAt).toISOString(),
        }),
      }),
    onSuccess: () => {
      playSuccess();
      setShowSchedule(false);
      setTitle("");
      setFuError(null);
      queryClient.invalidateQueries({ queryKey: ["followups"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
    onError: (err) => {
      playError();
      setFuError(err instanceof ApiError ? err.message : "Failed to schedule follow-up");
    },
  });

  const completeFollowUpMutation = useMutation({
    mutationFn: (id: string) => apiFetch(`/follow-ups/${id}/complete`, { method: "POST" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["followups"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
  });

  const workspaceLeads = workspaceLeadsPage?.items || [];
  const recentCalls = recentCallsPage?.items || [];
  const pendingLeadId =
    recentCalls.find((c) => c.status === "completed" && c.disposition_status === "pending")
      ?.lead_id ?? null;
  const snapshotLead =
    workspaceLeads.find((l) => l.id === selectedLeadId) ||
    (pendingLeadId ? workspaceLeads.find((l) => l.id === pendingLeadId) : undefined) ||
    workspaceLeads[0];

  const latestLeadCall = snapshotLead
    ? recentCalls.find((c) => c.lead_id === snapshotLead.id)
    : undefined;
  const hasAiAutoFillForLead = Boolean(
    latestLeadCall?.is_ai_call || latestLeadCall?.disposition?.is_ai_auto_filled
  );

  const recentAiCalls = recentCalls.filter((c) => c.is_ai_call);
  const recentAiAutoFilledCount = recentAiCalls.filter(
    (c) => c.disposition_status === "completed" || c.disposition?.is_ai_auto_filled
  ).length;
  const aiCallsTodayCount =
    analyticsSummary?.ai_calls_today ?? recentAiCalls.length;
  const aiAutoFillPct =
    analyticsSummary?.ai_auto_fill_success_rate_pct ??
    (recentAiCalls.length > 0
      ? Math.round((recentAiAutoFilledCount / recentAiCalls.length) * 100)
      : 0);

  const activeFollowups = followups.filter(
    (f) =>
      f.status !== "Completed" &&
      f.status !== "Cancelled" &&
      (!overdueOnly || f.status === "Overdue")
  );
  const visibleActiveFollowups = activeFollowups.slice(0, 8);
  const completedFollowups = followups.filter(
    (f) => f.status === "Completed" || f.status === "Cancelled"
  );
  const overdueCount = followups.filter((f) => f.status === "Overdue").length;

  const openScheduleForLead = (targetLeadId?: string) => {
    if (targetLeadId) {
      setLeadId(targetLeadId);
    }
    setShowSchedule(true);
    setFuError(null);
  };

  const renderFollowUpsCard = (compactWorkspaceMode: boolean) => (
    <Card id="follow-ups">
      <CardHeader className="sticky top-0 z-10 flex flex-row flex-wrap items-center justify-between gap-2 rounded-t-3xl bg-white p-5 pb-3 sm:p-6 sm:pb-3">
        <div className="flex items-center gap-2">
          <CalendarClock className="h-4 w-4 shrink-0 text-blue-700" />
          <CardTitle className="text-base font-bold">
            {compactWorkspaceMode ? "Follow-ups Today / Overdue" : "Follow-ups"}
          </CardTitle>
          <Badge variant={overdueCount > 0 ? "danger" : "neutral"}>
            {overdueCount} overdue
          </Badge>
          {overdueOnly && (
            <button
              type="button"
              onClick={() => setOverdueOnly(false)}
              className="inline-flex items-center gap-1 rounded-full border border-rose-200 bg-rose-50 px-2.5 py-0.5 text-[11px] font-medium text-rose-700 hover:bg-rose-100"
            >
              Overdue filter • Show all
            </button>
          )}
        </div>

        <Button
          type="button"
          size="sm"
          variant={compactWorkspaceMode ? "outline" : "default"}
          onClick={() => setShowSchedule((v) => !v)}
        >
          <Plus className="h-3.5 w-3.5" />
          {compactWorkspaceMode ? "View all / Schedule" : "Schedule Follow-up"}
        </Button>
      </CardHeader>

      <CardContent className="space-y-3 p-5 pt-2 sm:p-6 sm:pt-2">
        {fuError && (
          <div role="alert" className="rounded-lg bg-rose-600 px-3.5 py-2 text-xs font-medium text-white">
            {fuError}
          </div>
        )}

        {showSchedule && (
          <div
            className={cn(
              "grid grid-cols-1 gap-2.5 rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5",
              compactWorkspaceMode ? "sm:grid-cols-1" : "sm:grid-cols-4"
            )}
          >
            <Select
              value={leadId || snapshotLead?.id || workspaceLeads[0]?.id || ""}
              onChange={(e) => setLeadId(e.target.value)}
            >
              {workspaceLeads.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.customer_name} ({l.customer_phone_e164})
                </option>
              ))}
            </Select>
            <Input
              placeholder="Follow-up subject"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
            <Input
              type="datetime-local"
              value={dueAt}
              onChange={(e) => setDueAt(e.target.value)}
            />
            <Button
              type="button"
              onClick={() => createFollowUpMutation.mutate()}
              disabled={createFollowUpMutation.isPending}
            >
              {createFollowUpMutation.isPending ? "Saving..." : "Save Follow-up"}
            </Button>
          </div>
        )}

        {fuLoading ? (
          <div className="h-24 animate-pulse rounded-xl bg-[var(--surface-muted)]" />
        ) : visibleActiveFollowups.length === 0 ? (
          <p className="py-3 text-center text-xs text-[var(--muted-foreground)]">
            No pending or overdue follow-ups.
          </p>
        ) : (
          <div
            className={cn(
              "space-y-2",
              compactWorkspaceMode && "max-h-[260px] overflow-y-auto pr-1"
            )}
          >
            {(compactWorkspaceMode ? visibleActiveFollowups : activeFollowups.slice(0, 5)).map((f) => (
              <div
                key={f.id}
                className={cn(
                  "flex flex-wrap items-center justify-between gap-2 rounded-xl border px-3.5 py-2.5 text-xs",
                  f.status === "Overdue"
                    ? "border-rose-200 bg-rose-50/70"
                    : "border-[var(--border-subtle)] bg-[var(--surface-subtle)]"
                )}
              >
                <div className="min-w-0 flex-1 space-y-0.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="truncate font-semibold text-[var(--foreground)]">
                      {f.customer_name || f.title}
                    </span>
                    {f.customer_phone_e164 && (
                      <span className="font-mono-telemetry text-[11px] text-[var(--muted-foreground)]">
                        • {f.customer_phone_e164}
                      </span>
                    )}
                  </div>
                  <p className="truncate text-[11px] text-[var(--muted-foreground)]">
                    {f.title} • {formatUtcToLocal(f.due_at)}
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <Badge variant={statusToBadgeVariant(f.status)}>{f.status}</Badge>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={completeFollowUpMutation.isPending}
                    onClick={() => completeFollowUpMutation.mutate(f.id)}
                  >
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                    Done
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}

        {completedFollowups.length > 0 && (
          <div className="border-t border-[var(--border-subtle)] pt-3">
            <button
              type="button"
              onClick={() => setShowCompleted((v) => !v)}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-blue-700 hover:underline"
            >
              {showCompleted ? (
                <ChevronDown className="h-4 w-4" />
              ) : (
                <ChevronRight className="h-4 w-4" />
              )}
              Completed follow-ups ({completedFollowups.length})
            </button>

            {showCompleted && (
              <div className="mt-2.5 max-h-[160px] space-y-2 overflow-y-auto pr-1">
                {completedFollowups.slice(0, 5).map((f) => (
                  <div
                    key={f.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border-subtle)] bg-white px-3.5 py-2 text-xs"
                  >
                    <div className="min-w-0">
                      <span className="font-medium text-[var(--foreground)]">
                        {f.customer_name || f.title}
                      </span>
                      <span className="ml-2 text-[var(--muted-foreground)]">
                        {f.title} • {formatUtcToLocal(f.due_at)}
                      </span>
                    </div>
                    <Badge variant={statusToBadgeVariant(f.status)}>{f.status}</Badge>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );

  return (
    <div className="w-full space-y-6">
      {/* Header Row: Title (Left) + Tabs (Right) */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] pb-4">
        <h1 className="text-2xl font-bold tracking-tight text-[var(--foreground)]">
          Calls &amp; Leads
        </h1>

        <div
          role="tablist"
          aria-label="Calls & Leads sections"
          className="flex flex-wrap items-center gap-2"
        >
          {TABS.map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={isActive}
                onClick={() => handleSelectTab(tab.id)}
                className={cn(
                  "rounded-xl px-4 py-2 text-sm font-medium transition-colors",
                  isActive
                    ? "bg-blue-600 text-white"
                    : "bg-transparent text-slate-700 hover:bg-blue-50"
                )}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
      </div>

      {activeTab === "workspace" ? (
        <div className="grid w-full grid-cols-1 items-start gap-6 lg:grid-cols-12">
          {/* Left (~58%): Active Dialer + Mandatory Disposition + Compact Lead Snapshot */}
          <div
            className="min-w-0 space-y-6 lg:col-span-7"
            onChangeCapture={(e) => {
              const target = e.target as HTMLElement | null;
              if (target instanceof HTMLSelectElement && target.id === "workspace-lead-select") {
                setSelectedLeadId(target.value || null);
              }
            }}
          >
            <WorkspacePage />

            {/* Compact Selected Lead Snapshot to balance left column */}
            <Card>
              <CardHeader className="flex flex-row items-start justify-between gap-2 p-5 pb-3 sm:p-6 sm:pb-3">
                <div>
                  <CardTitle className="text-base font-bold">Selected Lead Snapshot</CardTitle>
                  <CardDescription className="text-xs">
                    Quick lead context &amp; next best action
                  </CardDescription>
                </div>
                {snapshotLead && hasAiAutoFillForLead && (
                  <Badge variant="info" className="gap-1">
                    <Sparkles className="h-3 w-3" />
                    AI Auto-fill
                  </Badge>
                )}
              </CardHeader>

              <CardContent className="space-y-3 p-5 pt-2 sm:p-6 sm:pt-2">
                {!snapshotLead ? (
                  <div className="flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-[var(--border)] bg-[var(--surface-subtle)] px-4 py-5 text-center">
                    <UserRound className="h-5 w-5 text-blue-500/70" />
                    <p className="text-xs font-medium text-[var(--muted-foreground)]">
                      Select a lead to see details
                    </p>
                  </div>
                ) : (
                  <>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-bold text-[var(--foreground)]">
                          {snapshotLead.customer_name}
                        </span>
                        <span className="font-mono-telemetry text-xs text-[var(--muted-foreground)]">
                          {snapshotLead.customer_phone_e164}
                        </span>
                      </div>
                      <Badge variant={statusToBadgeVariant(snapshotLead.status)}>
                        {snapshotLead.status}
                      </Badge>
                    </div>

                    <div className="grid grid-cols-2 gap-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] p-3.5 text-xs sm:grid-cols-4">
                      <div>
                        <span className="block text-[11px] text-[var(--muted-foreground)]">
                          Source
                        </span>
                        <span className="font-medium capitalize text-[var(--foreground)]">
                          {snapshotLead.source || "—"}
                        </span>
                      </div>
                      <div>
                        <span className="block text-[11px] text-[var(--muted-foreground)]">
                          Assigned Agent
                        </span>
                        <span className="font-medium text-[var(--foreground)]">
                          {snapshotLead.assigned_to_name || "Unassigned"}
                        </span>
                      </div>
                      <div>
                        <span className="block text-[11px] text-[var(--muted-foreground)]">
                          Last Call Time
                        </span>
                        <span className="font-medium text-[var(--foreground)]">
                          {formatUtcToLocal(
                            latestLeadCall?.created_at ||
                              snapshotLead.last_contacted_at ||
                              snapshotLead.first_called_at
                          )}
                        </span>
                      </div>
                      <div>
                        <span className="block text-[11px] text-[var(--muted-foreground)]">
                          Goal / Studio
                        </span>
                        <span className="font-medium text-[var(--foreground)]">
                          {snapshotLead.goal || snapshotLead.branch_name || "—"}
                        </span>
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => handleSelectTab("leads")}
                      >
                        Open in Leads
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        onClick={() => openScheduleForLead(snapshotLead.id)}
                      >
                        Schedule Follow-up
                      </Button>
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          </div>

          {/* Right (~42%): Scrollable Follow-ups Today / Overdue + Recent Calls (Last 3) */}
          <div className="flex min-w-0 flex-col gap-6 lg:col-span-5">
            <div className="flex flex-wrap items-center justify-between gap-2 lg:min-h-[52px]">
              <span className="text-xs font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
                Workspace Activity
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-medium text-blue-700">
                <Bot className="h-3.5 w-3.5" />
                AI Calling: {aiCallsTodayCount} today • {aiAutoFillPct}% auto-fill
              </span>
            </div>

            {renderFollowUpsCard(true)}

            {/* Recent Calls (Last 3) */}
            <Card>
              <CardHeader className="flex flex-row items-center justify-between gap-2 p-5 pb-3 sm:p-6 sm:pb-3">
                <div className="flex items-center gap-2">
                  <PhoneCall className="h-4 w-4 text-blue-700" />
                  <CardTitle className="text-base font-bold">Recent Calls (Last 3)</CardTitle>
                </div>
                <span className="text-xs font-medium text-[var(--muted-foreground)]">
                  Last 3
                </span>
              </CardHeader>
              <CardContent className="space-y-2 p-5 pt-2 sm:p-6 sm:pt-2">
                {recentCalls.length === 0 ? (
                  <p className="py-2 text-xs text-[var(--muted-foreground)]">
                    No calls logged yet in this session.
                  </p>
                ) : (
                  recentCalls.slice(0, 3).map((call) => (
                    <div
                      key={call.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-3.5 py-2.5 text-xs"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="truncate font-semibold text-[var(--foreground)]">
                          {call.customer_name || call.to_e164}
                        </div>
                        <div className="font-mono-telemetry text-[11px] text-[var(--muted-foreground)]">
                          {call.to_e164} • {formatUtcToLocal(call.created_at)}
                        </div>
                      </div>
                      <div className="flex shrink-0 items-center gap-1.5">
                        {call.is_ai_call && <Badge variant="info">AI</Badge>}
                        <Badge variant={statusToBadgeVariant(call.status)}>{call.status}</Badge>
                      </div>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      ) : (
        <div className="w-full space-y-6">
          <LeadsPage />
          {renderFollowUpsCard(false)}
        </div>
      )}
    </div>
  );
}

export default function CallsLeadsPage() {
  return (
    <Suspense fallback={<div className="theme-card h-80 animate-pulse rounded-3xl border" />}>
      <CallsLeadsContent />
    </Suspense>
  );
}
