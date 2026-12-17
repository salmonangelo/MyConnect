"use client";

import React, { Suspense, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowUpRight,
  Bot,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Filter,
  Loader2,
  Lock,
  PhoneCall,
  PhoneOff,
  PhoneOutgoing,
  Play,
  Plus,
  Search,
  Sparkles,
  UserPlus,
  UserRound,
  Volume2,
  X,
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch, ApiError, getApiRootOrigin } from "@/lib/api-client";
import { playError, playRingOut, playSuccess } from "@/lib/sound";
import type {
  AIExtractedFields,
  AnalyticsSummary,
  Branch,
  CallDetail,
  CallRecord,
  ExotelCallInitResponse,
  FollowUpItem,
  Lead,
  PaginatedLeads,
  UserSummary,
} from "@/lib/types";
import { cn, formatDuration, formatUtcToLocal } from "@/lib/utils";
import { Badge, statusToBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

const DISPOSITION_OPTIONS = [
  "Interested",
  "Trial Scheduled",
  "Callback Requested",
  "Follow-up",
  "Joined",
  "Not Interested",
  "Wrong Number",
  "No Answer",
];

const LEAD_STATUS_OPTIONS = [
  "New",
  "Assigned",
  "Contacted",
  "Follow-up",
  "Trial scheduled",
  "Joined",
  "Not interested",
  "Lost",
];

const OUTCOME_TO_CALL_STATUS: Record<string, string> = {
  answered: "completed",
  completed: "completed",
  connected: "connected",
  in_progress: "connected",
  "in progress": "connected",
  busy: "busy",
  no_answer: "no_answer",
  "no answer": "no_answer",
  missed: "missed",
  failed: "failed",
  ringing: "ringing",
};

function CallsLeadsCommandCenter() {
  const { user, hasPermission } = useAuth();
  const queryClient = useQueryClient();
  const searchParams = useSearchParams();
  const canAccessLogs = user?.role !== "employee";

  // Global feedback banners
  const [infoMsg, setInfoMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Dialer & Disposition state
  const [selectedLeadId, setSelectedLeadId] = useState<string>("");
  const [activeCall, setActiveCall] = useState<CallRecord | null>(null);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [aiCallingLeadId, setAiCallingLeadId] = useState<string | null>(null);
  const [aiAutoFilled, setAiAutoFilled] = useState(false);

  const [disposition, setDisposition] = useState("Interested");
  const [satisfactionScore, setSatisfactionScore] = useState(5);
  const [dispSummary, setDispSummary] = useState("");
  const [dispNotes, setDispNotes] = useState("");
  const [scheduleFollowUp, setScheduleFollowUp] = useState(false);
  const [followUpTitle, setFollowUpTitle] = useState("Trial follow-up");
  const [followUpDue, setFollowUpDue] = useState(() =>
    new Date(Date.now() + 24 * 3600_000).toISOString().slice(0, 16)
  );

  // Quick Follow-up modal/panel when idle
  const [showQuickFollowUp, setShowQuickFollowUp] = useState(false);
  const [quickFuTitle, setQuickFuTitle] = useState("");
  const [quickFuDue, setQuickFuDue] = useState(() =>
    new Date(Date.now() + 3600_000).toISOString().slice(0, 16)
  );

  // Call Logs filters & Detail drawer
  const [callDirection, setCallDirection] = useState("");
  const [callStatus, setCallStatus] = useState("");
  const [followupFilter, setFollowupFilter] = useState<"" | "overdue" | "today">("");
  const [detailCallId, setDetailCallId] = useState<string | null>(null);
  const [showProviderEvents, setShowProviderEvents] = useState(false);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [recordingError, setRecordingError] = useState<string | null>(null);

  // Leads filters, bulk selection & New Lead drawer
  const [leadSearch, setLeadSearch] = useState("");
  const [leadStatusFilter, setLeadStatusFilter] = useState("");
  const [queuedOnly, setQueuedOnly] = useState(false);
  const [selectedBulkIds, setSelectedBulkIds] = useState<string[]>([]);
  const [bulkAssigneeId, setBulkAssigneeId] = useState("");
  const [showNewLeadDrawer, setShowNewLeadDrawer] = useState(false);
  const [newName, setNewName] = useState("");
  const [newPhone, setNewPhone] = useState("");
  const [newCompany, setNewCompany] = useState("");
  const [newPriority, setNewPriority] = useState("medium");
  const [newBranchId, setNewBranchId] = useState("");

  // Sync URL query params from Dashboard drill-downs
  useEffect(() => {
    const rawStatus = (searchParams.get("status") ?? "").trim().toLowerCase();
    const rawOutcome = (searchParams.get("outcome") ?? "").trim().toLowerCase();
    const rawDir = (searchParams.get("direction") ?? "").trim().toLowerCase();
    const rawFu = (searchParams.get("followup") ?? "").trim().toLowerCase();
    const resolvedStatus =
      OUTCOME_TO_CALL_STATUS[rawStatus] || OUTCOME_TO_CALL_STATUS[rawOutcome] || rawStatus;
    if (resolvedStatus) setCallStatus(resolvedStatus);
    if (rawDir === "incoming" || rawDir === "outgoing") setCallDirection(rawDir);
    if (rawFu === "overdue" || rawFu === "today") setFollowupFilter(rawFu);

    const targetTab = searchParams.get("tab");
    if (targetTab && typeof document !== "undefined") {
      const targetId = targetTab === "leads" ? "leads" : targetTab === "logs" ? "logs" : null;
      if (targetId) {
        setTimeout(() => {
          document.getElementById(targetId)?.scrollIntoView({ behavior: "smooth", block: "start" });
        }, 60);
      }
    }
  }, [searchParams]);

  // Queries
  const { data: leadsPage, isLoading: leadsLoading } = useQuery({
    queryKey: ["leads", "command-center", leadSearch, leadStatusFilter],
    queryFn: () => {
      const p = new URLSearchParams({ page: "1", page_size: "50" });
      if (leadSearch.trim()) p.set("search", leadSearch.trim());
      if (leadStatusFilter) p.set("status", leadStatusFilter);
      return apiFetch<PaginatedLeads>(`/leads?${p.toString()}`);
    },
    enabled: Boolean(user),
  });

  const callParams = new URLSearchParams({ page: "1", page_size: "30" });
  if (callDirection) callParams.set("direction", callDirection);
  if (callStatus) callParams.set("status", callStatus);

  const { data: callsPage, isLoading: callsLoading } = useQuery({
    queryKey: ["calls", "command-center", callDirection, callStatus],
    queryFn: () => apiFetch<{ items: CallRecord[]; total: number }>(`/calls?${callParams.toString()}`),
    enabled: Boolean(user),
  });

  const { data: rawFollowups } = useQuery({
    queryKey: ["followups"],
    queryFn: () => apiFetch<FollowUpItem[]>("/follow-ups"),
    enabled: Boolean(user),
  });

  const { data: analytics } = useQuery({
    queryKey: ["analytics", "calls-leads-ai"],
    queryFn: () => apiFetch<AnalyticsSummary>("/analytics/summary"),
    enabled: Boolean(user && hasPermission("analytics:read")),
  });

  const { data: branches = [] } = useQuery({
    queryKey: ["branches"],
    queryFn: () => apiFetch<Branch[]>("/branches"),
    enabled: Boolean(user && user.role === "super_admin"),
  });

  const { data: users = [] } = useQuery({
    queryKey: ["users", "assignable"],
    queryFn: () => apiFetch<UserSummary[]>("/users"),
    enabled: Boolean(user && hasPermission("leads:assign")),
  });

  const { data: callDetail } = useQuery({
    queryKey: ["call-detail", detailCallId],
    queryFn: () => apiFetch<CallDetail>(`/calls/${detailCallId}`),
    enabled: Boolean(detailCallId),
  });

  // Live timer during connected call
  useEffect(() => {
    if (!activeCall || activeCall.status !== "connected") return;
    const id = setInterval(() => setElapsedSec((prev) => prev + 1), 1000);
    return () => clearInterval(id);
  }, [activeCall]);

  // Derived data
  const leads = useMemo(() => leadsPage?.items || [], [leadsPage?.items]);
  const calls = useMemo(() => callsPage?.items || [], [callsPage?.items]);
  const followups = useMemo(
    () => (Array.isArray(rawFollowups) ? rawFollowups : []),
    [rawFollowups]
  );

  const selectedLead = useMemo(
    () => leads.find((l) => l.id === selectedLeadId) ?? leads[0] ?? null,
    [leads, selectedLeadId]
  );

  const hasPendingDisposition =
    (activeCall?.status === "completed" && activeCall?.disposition_status === "pending") ||
    calls.some((c) => c.status === "completed" && c.disposition_status === "pending");

  const isLeadEligibleForAiCall = (lead: Lead) => {
    if (hasPendingDisposition || lead.do_not_call || !lead.consent_given) return false;
    if (!lead.last_contacted_at) return true;
    const elapsedMs = Date.now() - new Date(lead.last_contacted_at).getTime();
    return Number.isNaN(elapsedMs) || elapsedMs > 24 * 60 * 60 * 1000;
  };

  // Follow-up maps & counters
  const pendingFollowups = followups.filter((f) => f.status === "Pending");
  const nowMs = Date.now();
  const todayStr = new Date().toDateString();
  const isOverdue = (f: FollowUpItem) => new Date(f.due_at).getTime() < nowMs;
  const isToday = (f: FollowUpItem) => new Date(f.due_at).toDateString() === todayStr;
  const overdueCount = pendingFollowups.filter(isOverdue).length;
  const todayCount = pendingFollowups.filter(isToday).length;

  const followupByLeadOrCustomer = useMemo(() => {
    const map = new Map<string, FollowUpItem>();
    for (const f of pendingFollowups) {
      if (f.lead_id && !map.has(f.lead_id)) map.set(f.lead_id, f);
      if (f.customer_id && !map.has(f.customer_id)) map.set(f.customer_id, f);
    }
    return map;
  }, [pendingFollowups]);

  const displayedCalls = calls.filter((c) => {
    if (!followupFilter) return true;
    const fu =
      (c.lead_id ? followupByLeadOrCustomer.get(c.lead_id) : undefined) ||
      (c.customer_id ? followupByLeadOrCustomer.get(c.customer_id) : undefined);
    if (!fu) return false;
    return followupFilter === "overdue" ? isOverdue(fu) : isToday(fu);
  });

  const filteredLeads = leads.filter(
    (l) =>
      !queuedOnly ||
      l.assignment_status === "queued_unmatched" ||
      l.assignment_status === "queued_cap" ||
      !l.assigned_to_user_id
  );

  const selectedLeadFollowUp = selectedLead
    ? followupByLeadOrCustomer.get(selectedLead.id) ||
      followupByLeadOrCustomer.get(selectedLead.customer_id) ||
      null
    : null;

  const canPlayRecordings = Boolean(
    user &&
      (user.role === "super_admin" || user.role === "branch_admin") &&
      user.recording_access_authorized &&
      hasPermission("recordings:read")
  );

  const assignableAgents = users.filter((u) => u.role === "employee" || u.role === "team_leader");

  // Mutations
  const applyAiExtracted = (extracted?: AIExtractedFields | null, fallbackGoal?: string | null) => {
    if (!extracted) return;
    if (extracted.suggested_disposition) setDisposition(extracted.suggested_disposition);
    if (typeof extracted.interest_level === "number") setSatisfactionScore(extracted.interest_level);
    setDispSummary(
      extracted.goal_confirmed
        ? `Confirmed goal: ${extracted.goal_confirmed}`
        : fallbackGoal
          ? `Discussed ${fallbackGoal}`
          : ""
    );
    if (extracted.notes) setDispNotes(extracted.notes);
    if (extracted.preferred_callback_time) {
      const dt = new Date(extracted.preferred_callback_time);
      if (!Number.isNaN(dt.getTime())) {
        setScheduleFollowUp(true);
        setFollowUpDue(dt.toISOString().slice(0, 16));
      }
    }
  };

  const initiateMutation = useMutation({
    mutationFn: (leadId: string) =>
      apiFetch<CallRecord>("/calls/initiate", {
        method: "POST",
        body: JSON.stringify({ lead_id: leadId }),
      }),
    onSuccess: (call) => {
      setErrorMsg(null);
      setAiAutoFilled(false);
      setElapsedSec(0);
      setActiveCall(call);
      setInfoMsg(`Bridging ${call.from_e164} → ${call.to_e164} via ${call.caller_id_e164}`);
      queryClient.invalidateQueries({ queryKey: ["calls"] });
    },
    onError: (err) => {
      playError();
      setErrorMsg(
        err instanceof ApiError && (err.status === 409 || /pending|disposition/i.test(err.message))
          ? "Finish saving the previous call outcome first."
          : err instanceof ApiError
            ? err.message
            : "Failed to initiate call"
      );
    },
  });

  const aiCallMutation = useMutation({
    mutationFn: async (lead: Lead) => {
      setAiCallingLeadId(lead.id);
      setSelectedLeadId(lead.id);
      setErrorMsg(null);
      return apiFetch<ExotelCallInitResponse>("/ai/voice/exotel/calls", {
        method: "POST",
        body: JSON.stringify({ lead_id: lead.id }),
      });
    },
    onSuccess: async (res, lead) => {
      playSuccess();
      setAiCallingLeadId(null);
      if (res.session?.call_id) {
        try {
          const fresh = await apiFetch<CallRecord>(`/calls/${res.session.call_id}`);
          setActiveCall(fresh);
          if (fresh.status === "completed") {
            setAiAutoFilled(true);
            applyAiExtracted(fresh.ai_extracted_json, lead.goal);
          }
        } catch {
          // keep notice
        }
      }
      setInfoMsg(
        `Exotel + Gemini Live call initiated (${res.exotel_call_sid} • ${res.exotel_status}) for ${lead.customer_name}.`
      );
      queryClient.invalidateQueries({ queryKey: ["leads"] });
      queryClient.invalidateQueries({ queryKey: ["calls"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
    onError: (err) => {
      playError();
      setAiCallingLeadId(null);
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to initiate Exotel AI call");
    },
  });

  const endCallMutation = useMutation({
    mutationFn: (callId: string) =>
      apiFetch<CallRecord>(`/calls/${callId}/end`, { method: "POST" }),
    onSuccess: (call) => {
      setActiveCall(call);
      setInfoMsg("Call ended. Submit the outcome below to unlock the next call.");
      queryClient.invalidateQueries({ queryKey: ["calls"] });
    },
    onError: (err) => {
      playError();
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to end call");
    },
  });

  const dispositionMutation = useMutation({
    mutationFn: async () => {
      if (!activeCall) throw new Error("No active call");
      return apiFetch<CallRecord>(`/calls/${activeCall.id}/disposition`, {
        method: "POST",
        body: JSON.stringify({
          disposition,
          satisfaction_score:
            activeCall.status === "completed" && activeCall.duration_seconds > 0
              ? satisfactionScore
              : null,
          summary: dispSummary || null,
          notes: dispNotes || null,
          follow_up: scheduleFollowUp
            ? {
                title: followUpTitle,
                due_at: new Date(followUpDue).toISOString(),
                notes: dispNotes || null,
              }
            : null,
        }),
      });
    },
    onSuccess: () => {
      playSuccess();
      setErrorMsg(null);
      setInfoMsg(`Outcome "${disposition}" saved and CRM timeline updated.`);
      setActiveCall(null);
      setAiAutoFilled(false);
      setDispSummary("");
      setDispNotes("");
      setScheduleFollowUp(false);
      queryClient.invalidateQueries({ queryKey: ["leads"] });
      queryClient.invalidateQueries({ queryKey: ["calls"] });
      queryClient.invalidateQueries({ queryKey: ["followups"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
    onError: (err) => {
      playError();
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to save call outcome");
    },
  });

  const completeFollowupMutation = useMutation({
    mutationFn: (id: string) => apiFetch(`/follow-ups/${id}/complete`, { method: "POST" }),
    onSuccess: () => {
      playSuccess();
      setInfoMsg("Follow-up marked complete.");
      queryClient.invalidateQueries({ queryKey: ["followups"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
    onError: (err) => {
      playError();
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to complete follow-up");
    },
  });

  const createFollowupMutation = useMutation({
    mutationFn: async () => {
      if (!selectedLead) throw new Error("Select a lead first");
      return apiFetch("/follow-ups", {
        method: "POST",
        body: JSON.stringify({
          lead_id: selectedLead.id,
          title: quickFuTitle.trim() || `Follow-up: ${selectedLead.customer_name}`,
          due_at: new Date(quickFuDue).toISOString(),
        }),
      });
    },
    onSuccess: () => {
      playSuccess();
      setShowQuickFollowUp(false);
      setQuickFuTitle("");
      setInfoMsg("Follow-up scheduled.");
      queryClient.invalidateQueries({ queryKey: ["followups"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
    onError: (err) => {
      playError();
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to schedule follow-up");
    },
  });

  const createLeadMutation = useMutation({
    mutationFn: () =>
      apiFetch("/leads", {
        method: "POST",
        body: JSON.stringify({
          full_name: newName.trim(),
          phone: newPhone.trim(),
          company: newCompany.trim() || null,
          branch_id: user?.role === "super_admin" ? newBranchId || branches[0]?.id : null,
          priority: newPriority,
        }),
      }),
    onSuccess: () => {
      playSuccess();
      setShowNewLeadDrawer(false);
      setNewName("");
      setNewPhone("");
      setNewCompany("");
      setInfoMsg("New lead created and routed.");
      queryClient.invalidateQueries({ queryKey: ["leads"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
    onError: (err) => {
      playError();
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to create lead");
    },
  });

  const bulkAssignMutation = useMutation({
    mutationFn: () =>
      apiFetch("/leads/bulk-assign", {
        method: "POST",
        body: JSON.stringify({
          lead_ids: selectedBulkIds,
          assigned_to_user_id: bulkAssigneeId,
        }),
      }),
    onSuccess: () => {
      playSuccess();
      setSelectedBulkIds([]);
      setBulkAssigneeId("");
      setInfoMsg("Selected leads reassigned.");
      queryClient.invalidateQueries({ queryKey: ["leads"] });
    },
    onError: (err) => {
      playError();
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to reassign leads");
    },
  });

  const handleLoadRecording = async (callId: string) => {
    setRecordingError(null);
    setAudioUrl(null);
    try {
      const res = await apiFetch<{ stream_url: string; expires_in_seconds: number }>(
        `/recordings/${callId}/access-url`,
        { method: "POST" }
      );
      setAudioUrl(`${getApiRootOrigin()}${res.stream_url}`);
    } catch (err) {
      setRecordingError(err instanceof ApiError ? err.message : "Recording access denied");
    }
  };

  const aiCallsToday = analytics?.ai_calls_today ?? 0;
  const aiAutoFillPct = Math.round(analytics?.ai_auto_fill_success_rate_pct ?? 0);

  return (
    <div className="w-full space-y-6">
      {/* 1. Command Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-[var(--foreground)]">
            Calls &amp; Leads
          </h1>
          <p className="mt-0.5 text-xs text-[var(--muted-foreground)] sm:text-sm">
            Extension{" "}
            <span className="font-mono-telemetry font-semibold text-[var(--foreground)]">
              {user?.extension || "Central"}
            </span>{" "}
            · Unified dialing, Exotel + Gemini Live AI calls, follow-ups, and lead pipeline
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="success" className="px-3 py-1">
            Exotel Inbound: 04446311143
          </Badge>
          {hasPermission("leads:create") && (
            <Button type="button" onClick={() => setShowNewLeadDrawer(true)}>
              <UserPlus className="h-4 w-4" />
              New Lead
            </Button>
          )}
        </div>
      </div>

      {/* 2. Compact 4-Tile Telemetry Strip */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <button
          type="button"
          onClick={() => document.getElementById("leads")?.scrollIntoView({ behavior: "smooth" })}
          className="theme-card-solid bg-blue-600 p-4 text-left text-white transition hover:-translate-y-0.5"
        >
          <div className="text-xs font-medium text-blue-100">Active Leads</div>
          <div className="font-mono-telemetry mt-1 text-2xl font-bold">{leadsPage?.total ?? leads.length}</div>
        </button>

        <button
          type="button"
          onClick={() => {
            setFollowupFilter("");
            document.getElementById("logs")?.scrollIntoView({ behavior: "smooth" });
          }}
          className="theme-card border p-4 text-left transition hover:-translate-y-0.5"
        >
          <div className="text-xs font-medium text-[var(--muted-foreground)]">Total Call Logs</div>
          <div className="font-mono-telemetry mt-1 text-2xl font-bold text-[var(--foreground)]">
            {callsPage?.total ?? calls.length}
          </div>
        </button>

        <button
          type="button"
          onClick={() => {
            setFollowupFilter(overdueCount > 0 ? "overdue" : "today");
            document.getElementById("logs")?.scrollIntoView({ behavior: "smooth" });
          }}
          className="theme-card border p-4 text-left transition hover:-translate-y-0.5"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-[var(--muted-foreground)]">Follow-ups Due</span>
            {overdueCount > 0 && <Badge variant="danger">{overdueCount} overdue</Badge>}
          </div>
          <div className="font-mono-telemetry mt-1 text-2xl font-bold text-[var(--foreground)]">
            {overdueCount + todayCount}
            <span className="ml-2 font-sans text-xs font-normal text-[var(--muted-foreground)]">
              ({todayCount} today)
            </span>
          </div>
        </button>

        <div className="theme-card border p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-[var(--muted-foreground)]">AI Voice (Exotel)</span>
            <Bot className="h-4 w-4 text-blue-600" />
          </div>
          <div className="font-mono-telemetry mt-1 text-2xl font-bold text-[var(--foreground)]">
            {aiCallsToday}
            <span className="ml-2 font-sans text-xs font-normal text-[var(--muted-foreground)]">
              today · {aiAutoFillPct}% auto-fill
            </span>
          </div>
        </div>
      </div>

      {/* Feedback Alerts */}
      {errorMsg && (
        <div
          role="alert"
          className="flex items-center justify-between rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          <span>{errorMsg}</span>
          <button type="button" onClick={() => setErrorMsg(null)} aria-label="Dismiss error">
            <X className="h-4 w-4" />
          </button>
        </div>
      )}
      {infoMsg && !errorMsg && (
        <div className="flex items-center justify-between rounded-2xl border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-900">
          <span>{infoMsg}</span>
          <button type="button" onClick={() => setInfoMsg(null)} aria-label="Dismiss notice">
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* 3. Unified Call Workspace Card */}
      <Card className="overflow-hidden">
        <CardHeader className="border-b border-[var(--border-subtle)] bg-gradient-to-r from-blue-50/60 to-white px-6 py-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2 text-base font-bold">
                <PhoneCall className="h-4 w-4 text-blue-600" />
                Active Call &amp; Outcome Workspace
              </CardTitle>
              <CardDescription className="text-xs">
                Pick any lead below or from the pipeline to bridge a human call or trigger Exotel + Gemini Live AI.
              </CardDescription>
            </div>
            {activeCall && (
              <div className="flex items-center gap-2">
                <Badge variant={statusToBadgeVariant(activeCall.status)}>{activeCall.status}</Badge>
                {activeCall.status === "connected" && (
                  <span className="font-mono-telemetry inline-flex items-center gap-1.5 rounded-full bg-emerald-100 px-3 py-1 text-xs font-semibold text-emerald-800">
                    <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-600" />
                    {formatDuration(elapsedSec)}
                  </span>
                )}
              </div>
            )}
          </div>
        </CardHeader>

        <CardContent className="grid grid-cols-1 gap-6 p-6 lg:grid-cols-12">
          {/* Left 7 cols: Lead Selector + Call Buttons */}
          <div className="space-y-4 lg:col-span-7">
            <div className="space-y-1.5">
              <label htmlFor="workspace-lead-select" className="text-xs font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
                Target Lead
              </label>
              <Select
                id="workspace-lead-select"
                value={selectedLead?.id || ""}
                onChange={(e) => setSelectedLeadId(e.target.value)}
              >
                {leads.length === 0 ? (
                  <option value="">No leads available</option>
                ) : (
                  leads.map((lead) => (
                    <option key={lead.id} value={lead.id}>
                      {lead.customer_name} • {lead.customer_phone_e164} ({lead.status})
                    </option>
                  ))
                )}
              </Select>
            </div>

            {selectedLead && (
              <div className="grid grid-cols-2 gap-3 rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] p-4 text-xs sm:grid-cols-4">
                <div>
                  <div className="text-[var(--muted-foreground)]">Phone</div>
                  <div className="font-mono-telemetry mt-0.5 font-semibold text-[var(--foreground)]">
                    {selectedLead.customer_phone_e164}
                  </div>
                </div>
                <div>
                  <div className="text-[var(--muted-foreground)]">Studio</div>
                  <div className="mt-0.5 truncate font-semibold text-[var(--foreground)]">
                    {selectedLead.branch_name || "Head Office"}
                  </div>
                </div>
                <div>
                  <div className="text-[var(--muted-foreground)]">Goal</div>
                  <div className="mt-0.5 truncate font-semibold text-[var(--foreground)]">
                    {selectedLead.goal || "Not captured"}
                  </div>
                </div>
                <div>
                  <div className="text-[var(--muted-foreground)]">Status</div>
                  <div className="mt-0.5">
                    <Badge variant={statusToBadgeVariant(selectedLead.status)}>{selectedLead.status}</Badge>
                  </div>
                </div>
              </div>
            )}

            <div className="flex flex-wrap gap-3">
              {selectedLead && (
                <>
                  <Button
                    size="lg"
                    data-sound="ringout"
                    className="flex-1 min-w-[160px]"
                    onClick={() => {
                      playRingOut();
                      initiateMutation.mutate(selectedLead.id);
                    }}
                    disabled={initiateMutation.isPending || aiCallMutation.isPending || hasPendingDisposition}
                  >
                    <PhoneOutgoing className="h-4 w-4" />
                    {initiateMutation.isPending ? "Bridging..." : "Start Call"}
                  </Button>

                  <Button
                    type="button"
                    size="lg"
                    variant="outline"
                    className="flex-1 min-w-[180px] border-blue-200 bg-blue-50/60 text-blue-800 hover:bg-blue-100"
                    onClick={() => aiCallMutation.mutate(selectedLead)}
                    disabled={aiCallMutation.isPending || !isLeadEligibleForAiCall(selectedLead)}
                    title={
                      isLeadEligibleForAiCall(selectedLead)
                        ? "Place live Exotel + Gemini Live AI qualification call"
                        : "Unavailable: DNC, missing consent, 24h cooldown, or pending outcome"
                    }
                  >
                    {aiCallMutation.isPending && aiCallingLeadId === selectedLead.id ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Calling via Exotel...
                      </>
                    ) : (
                      <>
                        <Bot className="h-4 w-4 text-blue-700" />
                        AI Call (Exotel + Gemini)
                      </>
                    )}
                  </Button>

                  {activeCall && activeCall.status !== "completed" && (
                    <Button
                      type="button"
                      size="lg"
                      variant="destructive"
                      onClick={() => endCallMutation.mutate(activeCall.id)}
                      disabled={endCallMutation.isPending}
                    >
                      <PhoneOff className="h-4 w-4" />
                      End Call
                    </Button>
                  )}
                </>
              )}
            </div>
          </div>

          {/* Right 5 cols: Contextual Outcome Form OR Selected Lead Next Action */}
          <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface-subtle)] p-4 lg:col-span-5">
            {activeCall ? (
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-bold text-[var(--foreground)]">
                    Call Outcome
                  </span>
                  {aiAutoFilled && (
                    <Badge variant="info" className="gap-1">
                      <Sparkles className="h-3 w-3" />
                      AI Auto-filled
                    </Badge>
                  )}
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  <div>
                    <label className="mb-1 block text-[11px] font-medium text-[var(--muted-foreground)]">
                      Outcome
                    </label>
                    <Select value={disposition} onChange={(e) => setDisposition(e.target.value)}>
                      {DISPOSITION_OPTIONS.map((opt) => (
                        <option key={opt} value={opt}>
                          {opt}
                        </option>
                      ))}
                    </Select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] font-medium text-[var(--muted-foreground)]">
                      Interest / CSAT (1–5)
                    </label>
                    <Select
                      value={String(satisfactionScore)}
                      onChange={(e) => setSatisfactionScore(Number(e.target.value))}
                    >
                      {[5, 4, 3, 2, 1].map((n) => (
                        <option key={n} value={String(n)}>
                          {n} / 5
                        </option>
                      ))}
                    </Select>
                  </div>
                </div>

                <Input
                  placeholder="Short call summary..."
                  value={dispSummary}
                  onChange={(e) => setDispSummary(e.target.value)}
                />
                <Input
                  placeholder="Notes or trainer instructions..."
                  value={dispNotes}
                  onChange={(e) => setDispNotes(e.target.value)}
                />

                <label className="flex items-center gap-2 text-xs font-medium text-[var(--text-body)]">
                  <input
                    type="checkbox"
                    checked={scheduleFollowUp}
                    onChange={(e) => setScheduleFollowUp(e.target.checked)}
                  />
                  Schedule follow-up callback
                </label>

                {scheduleFollowUp && (
                  <div className="grid grid-cols-2 gap-2">
                    <Input
                      placeholder="Follow-up title"
                      value={followUpTitle}
                      onChange={(e) => setFollowUpTitle(e.target.value)}
                    />
                    <Input
                      type="datetime-local"
                      value={followUpDue}
                      onChange={(e) => setFollowUpDue(e.target.value)}
                    />
                  </div>
                )}

                <Button
                  type="button"
                  className="w-full"
                  disabled={dispositionMutation.isPending}
                  onClick={() => dispositionMutation.mutate()}
                >
                  {dispositionMutation.isPending ? "Saving..." : "Save Call Outcome"}
                </Button>
              </div>
            ) : selectedLead ? (
              <div className="flex h-full flex-col justify-between space-y-4">
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className="flex h-8 w-8 items-center justify-center rounded-full bg-blue-100 text-blue-700">
                        <UserRound className="h-4 w-4" />
                      </span>
                      <div>
                        <div className="text-sm font-bold text-[var(--foreground)]">
                          {selectedLead.customer_name}
                        </div>
                        <div className="text-[11px] text-[var(--muted-foreground)]">
                          Assigned: {selectedLead.assigned_to_name || "Unassigned"} · {selectedLead.source}
                        </div>
                      </div>
                    </div>
                    <Badge variant={statusToBadgeVariant(selectedLead.priority)}>
                      {selectedLead.priority}
                    </Badge>
                  </div>

                  {selectedLeadFollowUp ? (
                    <div className="flex items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                      <div className="flex items-center gap-2">
                        <CalendarClock className="h-4 w-4 shrink-0 text-amber-700" />
                        <span>
                          Follow-up:{" "}
                          <strong>{formatUtcToLocal(selectedLeadFollowUp.due_at)}</strong>
                        </span>
                      </div>
                      {hasPermission("followups:manage") && (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          className="h-7 bg-white px-2 text-[11px]"
                          onClick={() => completeFollowupMutation.mutate(selectedLeadFollowUp.id)}
                        >
                          <CheckCircle2 className="mr-1 h-3 w-3 text-emerald-600" />
                          Done
                        </Button>
                      )}
                    </div>
                  ) : (
                    <p className="text-xs text-[var(--muted-foreground)]">
                      No pending follow-ups for this lead. Start a call or schedule one below.
                    </p>
                  )}

                  {showQuickFollowUp && (
                    <div className="space-y-2 rounded-xl border border-[var(--border)] bg-white p-3">
                      <Input
                        placeholder={`Follow-up: ${selectedLead.customer_name}`}
                        value={quickFuTitle}
                        onChange={(e) => setQuickFuTitle(e.target.value)}
                      />
                      <div className="flex gap-2">
                        <Input
                          type="datetime-local"
                          value={quickFuDue}
                          onChange={(e) => setQuickFuDue(e.target.value)}
                        />
                        <Button
                          type="button"
                          size="sm"
                          disabled={createFollowupMutation.isPending}
                          onClick={() => createFollowupMutation.mutate()}
                        >
                          Save
                        </Button>
                      </div>
                    </div>
                  )}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border)] pt-3">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => setShowQuickFollowUp((v) => !v)}
                  >
                    <Plus className="h-3.5 w-3.5" />
                    {showQuickFollowUp ? "Cancel" : "Schedule Follow-up"}
                  </Button>
                  <Link
                    href={`/customers/${selectedLead.customer_id}`}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-blue-700 hover:underline"
                  >
                    Customer Profile
                    <ArrowUpRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </div>
            ) : (
              <div className="flex h-full items-center justify-center text-xs text-[var(--muted-foreground)]">
                Select a lead to view quick actions.
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      {/* 4. Call Logs & Follow-ups (Above Leads) */}
      {canAccessLogs && (
        <Card id="logs">
          <CardHeader className="flex flex-col gap-3 border-b border-[var(--border-subtle)] pb-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle className="flex flex-wrap items-center gap-2 text-base font-bold">
                <Clock className="h-4 w-4 text-blue-600" />
                <span>Call Logs &amp; Follow-ups ({displayedCalls.length})</span>
                {overdueCount > 0 && <Badge variant="danger">{overdueCount} overdue</Badge>}
                {todayCount > 0 && <Badge variant="warning">{todayCount} today</Badge>}
              </CardTitle>
              <CardDescription className="text-xs">
                Click any call to open AI transcript, extracted fields, and recording playback.
              </CardDescription>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-0.5 text-xs">
                {(
                  [
                    { id: "", label: "All" },
                    { id: "overdue", label: "Overdue" },
                    { id: "today", label: "Today" },
                  ] as const
                ).map((pill) => (
                  <button
                    key={pill.label}
                    type="button"
                    onClick={() => setFollowupFilter(pill.id)}
                    className={cn(
                      "rounded-lg px-2.5 py-1 font-medium transition-colors",
                      followupFilter === pill.id
                        ? "bg-blue-600 text-white shadow-sm"
                        : "text-slate-600 hover:text-slate-900"
                    )}
                  >
                    {pill.label}
                  </button>
                ))}
              </div>

              <Select
                value={callDirection}
                onChange={(e) => setCallDirection(e.target.value)}
                className="w-32"
              >
                <option value="">All Directions</option>
                <option value="outgoing">Outgoing</option>
                <option value="incoming">Incoming</option>
              </Select>

              <Select
                value={callStatus}
                onChange={(e) => setCallStatus(e.target.value)}
                className="w-32"
              >
                <option value="">All States</option>
                {["completed", "connected", "ringing", "missed", "busy", "no_answer", "failed"].map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </Select>
            </div>
          </CardHeader>

          <CardContent className="pt-4">
            {callsLoading ? (
              <div className="h-44 animate-pulse rounded-2xl bg-[var(--surface-muted)]" />
            ) : displayedCalls.length === 0 ? (
              <div className="py-10 text-center text-sm text-[var(--muted-foreground)]">
                No call logs match the current filters.
              </div>
            ) : (
              <div className="max-h-[400px] overflow-x-auto overflow-y-auto rounded-xl border border-[var(--border-subtle)]">
                <table className="w-full text-left text-sm">
                  <thead className="sticky top-0 z-10 bg-blue-50/90 text-slate-700 backdrop-blur">
                    <tr className="border-b border-[var(--border)] text-[11px] uppercase tracking-wider">
                      <th className="px-3 py-2.5">Customer / Number</th>
                      <th className="px-3 py-2.5">Agent</th>
                      <th className="px-3 py-2.5">Direction</th>
                      <th className="px-3 py-2.5">State</th>
                      <th className="px-3 py-2.5">Outcome</th>
                      <th className="px-3 py-2.5">Follow-up</th>
                      <th className="px-3 py-2.5 text-right">Duration</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)] bg-white">
                    {displayedCalls.map((c) => {
                      const fu =
                        (c.lead_id ? followupByLeadOrCustomer.get(c.lead_id) : undefined) ||
                        (c.customer_id ? followupByLeadOrCustomer.get(c.customer_id) : undefined);
                      const fuOverdue = fu ? isOverdue(fu) : false;
                      const fuToday = fu ? isToday(fu) : false;

                      return (
                        <tr
                          key={c.id}
                          onClick={() => {
                            setDetailCallId(c.id);
                            setAudioUrl(null);
                            setRecordingError(null);
                            setShowProviderEvents(false);
                          }}
                          className={cn(
                            "cursor-pointer transition-colors hover:bg-blue-50/60",
                            detailCallId === c.id && "bg-blue-50/80"
                          )}
                        >
                          <td className="px-3 py-2.5">
                            <div className="flex items-center gap-1.5 font-semibold text-[var(--foreground)]">
                              <span>{c.customer_name || c.to_e164}</span>
                              {c.is_ai_call && (
                                <Badge variant="info" className="gap-1 px-1.5 py-0 text-[10px]">
                                  <Bot className="h-3 w-3" />
                                  AI
                                </Badge>
                              )}
                            </div>
                            <div className="font-mono-telemetry text-[11px] text-[var(--muted-foreground)]">
                              {c.direction === "incoming" ? c.from_e164 : c.to_e164} ·{" "}
                              {formatUtcToLocal(c.created_at)}
                            </div>
                          </td>
                          <td className="px-3 py-2.5 text-xs text-[var(--text-body)]">
                            {c.employee_name || "Unassigned"}
                          </td>
                          <td className="px-3 py-2.5">
                            <Badge variant={statusToBadgeVariant(c.direction)}>{c.direction}</Badge>
                          </td>
                          <td className="px-3 py-2.5">
                            <Badge variant={statusToBadgeVariant(c.status)}>{c.status}</Badge>
                          </td>
                          <td className="px-3 py-2.5 text-xs">
                            {c.disposition ? (
                              <Badge variant="info">{c.disposition.disposition}</Badge>
                            ) : (
                              <span className="text-[var(--muted-foreground)]">{c.disposition_status}</span>
                            )}
                          </td>
                          <td className="px-3 py-2.5 text-xs">
                            {fu ? (
                              <div className="flex flex-wrap items-center gap-1.5">
                                <Badge variant={fuOverdue ? "danger" : fuToday ? "warning" : "info"}>
                                  {fuOverdue ? "Overdue" : fuToday ? "Today" : "Scheduled"}
                                </Badge>
                                <span className="text-[11px] text-[var(--muted-foreground)]">
                                  {formatUtcToLocal(fu.due_at)}
                                </span>
                                {hasPermission("followups:manage") && (
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant="outline"
                                    className="h-6 px-2 text-[11px]"
                                    disabled={completeFollowupMutation.isPending}
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      completeFollowupMutation.mutate(fu.id);
                                    }}
                                  >
                                    <CheckCircle2 className="mr-1 h-3 w-3 text-emerald-600" />
                                    Done
                                  </Button>
                                )}
                              </div>
                            ) : (
                              <span className="text-[var(--muted-foreground)]">—</span>
                            )}
                          </td>
                          <td className="font-mono-telemetry px-3 py-2.5 text-right text-xs font-medium">
                            {formatDuration(c.duration_seconds)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* 5. Leads Pipeline Table (Below Call Logs) */}
      <Card id="leads">
        <CardHeader className="flex flex-col gap-3 border-b border-[var(--border-subtle)] pb-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <CardTitle className="text-base font-bold">
              Leads Pipeline ({filteredLeads.length})
            </CardTitle>
            <CardDescription className="text-xs">
              Search, filter, assign consultants, or launch an instant Exotel + Gemini Live AI call.
            </CardDescription>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
              <Input
                value={leadSearch}
                onChange={(e) => setLeadSearch(e.target.value)}
                placeholder="Search name or phone..."
                className="w-52 pl-8"
              />
            </div>

            <Select
              value={leadStatusFilter}
              onChange={(e) => setLeadStatusFilter(e.target.value)}
              className="w-36"
            >
              <option value="">All Statuses</option>
              {LEAD_STATUS_OPTIONS.map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </Select>

            <Button
              type="button"
              size="sm"
              variant={queuedOnly ? "default" : "outline"}
              onClick={() => setQueuedOnly((q) => !q)}
            >
              <Filter className="h-3.5 w-3.5" />
              Queued Only
            </Button>
          </div>
        </CardHeader>

        <CardContent className="space-y-3 pt-4">
          {hasPermission("leads:assign") && selectedBulkIds.length > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-blue-200 bg-blue-50 px-4 py-2.5 text-xs">
              <span className="font-semibold text-blue-900">
                {selectedBulkIds.length} lead(s) selected
              </span>
              <div className="flex items-center gap-2">
                <Select
                  value={bulkAssigneeId}
                  onChange={(e) => setBulkAssigneeId(e.target.value)}
                  className="w-48 bg-white"
                >
                  <option value="">Assign to consultant...</option>
                  {assignableAgents.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.full_name}
                    </option>
                  ))}
                </Select>
                <Button
                  type="button"
                  size="sm"
                  disabled={!bulkAssigneeId || bulkAssignMutation.isPending}
                  onClick={() => bulkAssignMutation.mutate()}
                >
                  Assign
                </Button>
              </div>
            </div>
          )}

          {leadsLoading ? (
            <div className="h-44 animate-pulse rounded-2xl bg-[var(--surface-muted)]" />
          ) : filteredLeads.length === 0 ? (
            <div className="py-10 text-center text-sm text-[var(--muted-foreground)]">
              No leads match your search criteria.
            </div>
          ) : (
            <div className="max-h-[440px] overflow-x-auto overflow-y-auto rounded-xl border border-[var(--border-subtle)]">
              <table className="w-full text-left text-sm">
                <thead className="sticky top-0 z-10 bg-blue-50/90 text-slate-700 backdrop-blur">
                  <tr className="border-b border-[var(--border)] text-[11px] uppercase tracking-wider">
                    {hasPermission("leads:assign") && <th className="w-8 px-3 py-2.5" />}
                    <th className="px-3 py-2.5">Customer</th>
                    <th className="px-3 py-2.5">Phone</th>
                    <th className="px-3 py-2.5">Studio</th>
                    <th className="px-3 py-2.5">Assignee</th>
                    <th className="px-3 py-2.5">Priority</th>
                    <th className="px-3 py-2.5">Status</th>
                    <th className="px-3 py-2.5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)] bg-white">
                  {filteredLeads.map((lead) => (
                    <tr
                      key={lead.id}
                      className={cn(
                        "transition-colors hover:bg-blue-50/60",
                        selectedLead?.id === lead.id && "bg-blue-50/40"
                      )}
                    >
                      {hasPermission("leads:assign") && (
                        <td className="px-3 py-2.5">
                          <input
                            type="checkbox"
                            checked={selectedBulkIds.includes(lead.id)}
                            onChange={() =>
                              setSelectedBulkIds((prev) =>
                                prev.includes(lead.id)
                                  ? prev.filter((id) => id !== lead.id)
                                  : [...prev, lead.id]
                              )
                            }
                            aria-label={`Select ${lead.customer_name}`}
                          />
                        </td>
                      )}
                      <td className="px-3 py-2.5">
                        <Link
                          href={`/customers/${lead.customer_id}`}
                          className="font-semibold text-blue-700 hover:underline"
                        >
                          {lead.customer_name}
                        </Link>
                        {lead.goal && (
                          <div className="text-[11px] text-[var(--muted-foreground)]">{lead.goal}</div>
                        )}
                      </td>
                      <td className="font-mono-telemetry px-3 py-2.5 text-xs">
                        {lead.customer_phone_e164}
                      </td>
                      <td className="px-3 py-2.5 text-xs text-[var(--text-body)]">
                        {lead.branch_name || "—"}
                      </td>
                      <td className="px-3 py-2.5 text-xs text-[var(--text-body)]">
                        {lead.assigned_to_name || "Unassigned"}
                      </td>
                      <td className="px-3 py-2.5">
                        <Badge variant={statusToBadgeVariant(lead.priority)}>{lead.priority}</Badge>
                      </td>
                      <td className="px-3 py-2.5">
                        <Badge variant={statusToBadgeVariant(lead.status)}>{lead.status}</Badge>
                      </td>
                      <td className="px-3 py-2.5 text-right">
                        <div className="inline-flex items-center justify-end gap-1.5">
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={() => {
                              setSelectedLeadId(lead.id);
                              window.scrollTo({ top: 0, behavior: "smooth" });
                            }}
                          >
                            Dial
                          </Button>
                          {hasPermission("calls:initiate") && isLeadEligibleForAiCall(lead) && (
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              className="border-blue-200 bg-blue-50/70 text-blue-800 hover:bg-blue-100"
                              disabled={aiCallMutation.isPending}
                              onClick={() => aiCallMutation.mutate(lead)}
                            >
                              {aiCallMutation.isPending && aiCallingLeadId === lead.id ? (
                                <>
                                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                  Calling...
                                </>
                              ) : (
                                <>
                                  <Bot className="h-3.5 w-3.5 text-blue-700" />
                                  AI Call
                                </>
                              )}
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Slide-over Drawer: Call Detail, AI Transcript & Recording */}
      {detailCallId && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/35 backdrop-blur-[1px]">
          <div className="flex h-full w-full max-w-lg flex-col bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-[var(--border)] px-6 py-4">
              <div className="flex items-center gap-2">
                <h2 className="text-base font-bold text-[var(--foreground)]">Call Details</h2>
                {callDetail?.is_ai_call && (
                  <Badge variant="info" className="gap-1">
                    <Bot className="h-3 w-3" />
                    AI Call
                  </Badge>
                )}
              </div>
              <button
                type="button"
                onClick={() => setDetailCallId(null)}
                aria-label="Close call details"
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 space-y-5 overflow-y-auto p-6">
              {!callDetail ? (
                <div className="h-32 animate-pulse rounded-xl bg-[var(--surface-muted)]" />
              ) : (
                <>
                  <div className="grid grid-cols-2 gap-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] p-4 text-xs">
                    <div>
                      <div className="text-[var(--muted-foreground)]">Customer</div>
                      <div className="mt-0.5 font-semibold text-[var(--foreground)]">
                        {callDetail.customer_name || callDetail.to_e164}
                      </div>
                    </div>
                    <div>
                      <div className="text-[var(--muted-foreground)]">Duration</div>
                      <div className="font-mono-telemetry mt-0.5 font-semibold">
                        {formatDuration(callDetail.duration_seconds)}
                      </div>
                    </div>
                    <div>
                      <div className="text-[var(--muted-foreground)]">State</div>
                      <div className="mt-0.5">
                        <Badge variant={statusToBadgeVariant(callDetail.status)}>
                          {callDetail.status}
                        </Badge>
                      </div>
                    </div>
                    <div>
                      <div className="text-[var(--muted-foreground)]">Outcome</div>
                      <div className="mt-0.5 font-semibold">
                        {callDetail.disposition?.disposition || callDetail.disposition_status}
                      </div>
                    </div>
                  </div>

                  {callDetail.ai_transcript && (
                    <div className="space-y-1.5">
                      <div className="text-xs font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
                        AI Transcript
                      </div>
                      <div className="max-h-48 overflow-y-auto whitespace-pre-wrap rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-3 text-xs leading-relaxed text-[var(--text-body)]">
                        {callDetail.ai_transcript}
                      </div>
                    </div>
                  )}

                  {callDetail.ai_extracted_json && (
                    <div className="space-y-1.5">
                      <div className="text-xs font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
                        Extracted CRM Fields
                      </div>
                      <pre className="overflow-x-auto rounded-xl border border-[var(--border)] bg-slate-50 p-3 text-xs text-slate-700">
                        {JSON.stringify(callDetail.ai_extracted_json, null, 2)}
                      </pre>
                    </div>
                  )}

                  <div className="space-y-2 rounded-xl border border-[var(--border)] p-4">
                    <div className="flex items-center justify-between text-xs font-semibold text-[var(--foreground)]">
                      <span className="flex items-center gap-1.5">
                        <Volume2 className="h-4 w-4 text-blue-600" />
                        Call Recording
                      </span>
                      {!canPlayRecordings && (
                        <span className="inline-flex items-center gap-1 text-[11px] font-normal text-[var(--muted-foreground)]">
                          <Lock className="h-3 w-3" /> Admin only
                        </span>
                      )}
                    </div>
                    {canPlayRecordings && (
                      <>
                        {audioUrl ? (
                          <audio controls src={audioUrl} className="w-full" />
                        ) : (
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={() => handleLoadRecording(callDetail.id)}
                          >
                            <Play className="h-3.5 w-3.5" />
                            Generate 60s Signed Playback Link
                          </Button>
                        )}
                        {recordingError && (
                          <p className="text-xs text-rose-600">{recordingError}</p>
                        )}
                      </>
                    )}
                  </div>

                  <div>
                    <button
                      type="button"
                      onClick={() => setShowProviderEvents((v) => !v)}
                      className="flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-slate-900"
                    >
                      {showProviderEvents ? (
                        <ChevronDown className="h-3.5 w-3.5" />
                      ) : (
                        <ChevronRight className="h-3.5 w-3.5" />
                      )}
                      Provider Events ({callDetail.events?.length ?? 0})
                    </button>
                    {showProviderEvents && (
                      <div className="mt-2 space-y-1.5">
                        {(callDetail.events || []).map((ev) => (
                          <div
                            key={ev.id}
                            className="flex items-center justify-between rounded-lg border border-[var(--border-subtle)] bg-slate-50 px-3 py-1.5 text-[11px]"
                          >
                            <span className="font-mono font-medium">{ev.event_type}</span>
                            <span className="text-[var(--muted-foreground)]">
                              {formatUtcToLocal(ev.created_at)}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Slide-over Drawer: Create New Lead */}
      {showNewLeadDrawer && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/35 backdrop-blur-[1px]">
          <div className="flex h-full w-full max-w-md flex-col bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-[var(--border)] px-6 py-4">
              <h2 className="text-base font-bold text-[var(--foreground)]">Add New Lead</h2>
              <button
                type="button"
                onClick={() => setShowNewLeadDrawer(false)}
                aria-label="Close new lead drawer"
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto p-6">
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-[var(--text-body)]">Customer Name</label>
                <Input
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="e.g. Arjun Krishnan"
                />
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-medium text-[var(--text-body)]">Phone Number</label>
                <Input
                  value={newPhone}
                  onChange={(e) => setNewPhone(e.target.value)}
                  placeholder="+919876543210"
                />
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-medium text-[var(--text-body)]">Goal / Note</label>
                <Input
                  value={newCompany}
                  onChange={(e) => setNewCompany(e.target.value)}
                  placeholder="Weight Loss / Trial Enquiry"
                />
              </div>

              {user?.role === "super_admin" && branches.length > 0 && (
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-[var(--text-body)]">Studio</label>
                  <Select
                    value={newBranchId || branches[0]?.id || ""}
                    onChange={(e) => setNewBranchId(e.target.value)}
                  >
                    {branches.map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.name}
                      </option>
                    ))}
                  </Select>
                </div>
              )}

              <div className="space-y-1.5">
                <label className="text-xs font-medium text-[var(--text-body)]">Priority</label>
                <Select value={newPriority} onChange={(e) => setNewPriority(e.target.value)}>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </Select>
              </div>
            </div>

            <div className="flex items-center justify-end gap-2 border-t border-[var(--border)] px-6 py-4">
              <Button type="button" variant="outline" onClick={() => setShowNewLeadDrawer(false)}>
                Cancel
              </Button>
              <Button
                type="button"
                disabled={!newName.trim() || !newPhone.trim() || createLeadMutation.isPending}
                onClick={() => createLeadMutation.mutate()}
              >
                {createLeadMutation.isPending ? "Creating..." : "Create Lead"}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function CallsLeadsPage() {
  return (
    <Suspense fallback={<div className="theme-card h-80 animate-pulse rounded-3xl border" />}>
      <CallsLeadsCommandCenter />
    </Suspense>
  );
}
