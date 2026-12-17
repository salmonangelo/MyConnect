"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, CheckCircle2, FileSpreadsheet, Loader2, Lock, MoreVertical, Play, Plus, Search, SlidersHorizontal, Upload, UserCheck, Volume2 } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch, ApiError, getApiRootOrigin } from "@/lib/api-client";
import { useLatestRealtimeEvent } from "@/components/layout/AppShell";
import { playError, playSuccess } from "@/lib/sound";
import type { AICallInitiateResponse, AIExtractedFields, Branch, CallRecord, Lead, PaginatedLeads, UserSummary } from "@/lib/types";
import { Badge, statusToBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

interface ImportPreview {
  filename: string;
  total_rows: number;
  valid_count: number;
  duplicate_count: number;
  error_count: number;
  import_token: string;
  detected_headers: string[];
  suggested_mapping: Record<string, string>;
  preview_rows: Array<{
    row_number: number;
    full_name: string | null;
    phone_e164: string | null;
    phone_raw: string | null;
    status: string;
    error: string | null;
  }>;
}

export default function LeadsPage() {
  const { user, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [branchFilter, setBranchFilter] = useState("");
  const [studioQuery, setStudioQuery] = useState("");
  const [queuedOnly, setQueuedOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [selectedLeadIds, setSelectedLeadIds] = useState<string[]>([]);
  const [assignUserId, setAssignUserId] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Create Lead & Progressive Disclosure UI state
  const [showCreate, setShowCreate] = useState(false);
  const [showMoreFilters, setShowMoreFilters] = useState(false);
  const [showActionsMenu, setShowActionsMenu] = useState(false);
  const [newName, setNewName] = useState("");
  const [newPhone, setNewPhone] = useState("");
  const [newCompany, setNewCompany] = useState("");
  const [newBranchId, setNewBranchId] = useState("");
  const [newPriority, setNewPriority] = useState("medium");

  // CSV Import Wizard state
  const [showImport, setShowImport] = useState(false);
  const [importPreview, setImportPreview] = useState<ImportPreview | null>(null);
  const [importBranchId, setImportBranchId] = useState("");
  const [importResultMsg, setImportResultMsg] = useState<string | null>(null);

  // AI Call + Auto-filled Disposition Review state
  const [aiCallingLeadId, setAiCallingLeadId] = useState<string | null>(null);
  const [aiReviewCall, setAiReviewCall] = useState<CallRecord | null>(null);
  const [aiDisposition, setAiDisposition] = useState("Interested");
  const [aiCsat, setAiCsat] = useState<number>(4);
  const [aiNotes, setAiNotes] = useState("");
  const [aiSummary, setAiSummary] = useState("");
  const [aiFollowUpDue, setAiFollowUpDue] = useState("");
  const [aiAudioUrl, setAiAudioUrl] = useState<string | null>(null);
  const [aiRecordingError, setAiRecordingError] = useState<string | null>(null);

  const canPlayRecordings =
    Boolean(user) &&
    (user?.role === "super_admin" || user?.role === "branch_admin") &&
    Boolean(user?.recording_access_authorized) &&
    hasPermission("recordings:read");

  const queryParams = new URLSearchParams({ page: String(page), page_size: "20" });
  if (search) queryParams.set("search", search);
  if (statusFilter) queryParams.set("status", statusFilter);
  if (branchFilter) queryParams.set("branch_id", branchFilter);

  const { data: leadsPage, isLoading } = useQuery({
    queryKey: ["leads", search, statusFilter, branchFilter, page],
    queryFn: () => apiFetch<PaginatedLeads>(`/leads?${queryParams.toString()}`),
    enabled: Boolean(user),
  });

  const { data: branches = [] } = useQuery({
    queryKey: ["branches"],
    queryFn: () => apiFetch<Branch[]>("/branches"),
    enabled: Boolean(user),
  });

  useEffect(() => {
    if (typeof window === "undefined") return;
    const sp = new URLSearchParams(window.location.search);
    const urlStatus = sp.get("status") ?? "";
    const urlBranchId = sp.get("branch_id") ?? "";
    const urlStudio = sp.get("studio") ?? "";
    const urlQueued = sp.get("queued") === "true";

    if (urlStatus) {
      setStatusFilter(urlStatus);
      setShowMoreFilters(true);
      setPage(1);
    }
    if (urlBranchId) {
      setBranchFilter(urlBranchId);
      setShowMoreFilters(true);
      setPage(1);
    }
    if (urlStudio) {
      setStudioQuery(urlStudio);
    }
    if (urlQueued) {
      setQueuedOnly(true);
    }
  }, []);

  useEffect(() => {
    if (!studioQuery || branchFilter || branches.length === 0) return;
    const matched = branches.find(
      (b) => b.name.toLowerCase() === studioQuery.toLowerCase()
    );
    if (matched) {
      setBranchFilter(matched.id);
      setShowMoreFilters(true);
    }
  }, [studioQuery, branchFilter, branches]);

  const { data: users = [] } = useQuery({
    queryKey: ["users"],
    queryFn: () => apiFetch<UserSummary[]>("/users"),
    enabled: Boolean(user && hasPermission("leads:assign")),
  });

  const { data: recentCalls } = useQuery({
    queryKey: ["calls", "leads-guard"],
    queryFn: () => apiFetch<{ items: CallRecord[] }>("/calls?page=1&page_size=20"),
    enabled: Boolean(user && hasPermission("calls:read")),
  });

  const hasPendingDisposition = (recentCalls?.items || []).some(
    (c) => c.status === "completed" && c.disposition_status === "pending"
  );

  const isLeadEligibleForAiCall = (lead: Lead) => {
    if (hasPendingDisposition) return false;
    if (!lead.last_contacted_at) return true;
    const elapsedMs = Date.now() - new Date(lead.last_contacted_at).getTime();
    return Number.isNaN(elapsedMs) || elapsedMs > 24 * 60 * 60 * 1000;
  };

  const openAiDispositionReview = (call: CallRecord, extracted?: AIExtractedFields | null) => {
    setAiReviewCall(call);
    setAiAudioUrl(null);
    setAiRecordingError(null);
    const data = extracted || call.ai_extracted_json;
    if (data?.suggested_disposition) setAiDisposition(data.suggested_disposition);
    else if (call.disposition?.disposition) setAiDisposition(call.disposition.disposition);
    if (typeof data?.interest_level === "number") setAiCsat(data.interest_level);
    else if (call.disposition?.satisfaction_score) setAiCsat(call.disposition.satisfaction_score);
    setAiSummary(data?.goal_confirmed ? `Confirmed goal: ${data.goal_confirmed}` : call.disposition?.summary || "");
    setAiNotes(data?.notes || call.disposition?.notes || "");
    const rawCb = data?.preferred_callback_time || call.disposition?.followup_at;
    if (rawCb) {
      const dt = new Date(rawCb);
      setAiFollowUpDue(!Number.isNaN(dt.getTime()) ? dt.toISOString().slice(0, 16) : "");
    } else {
      setAiFollowUpDue("");
    }
  };

  const latestEvent = useLatestRealtimeEvent();
  useEffect(() => {
    if (
      !latestEvent ||
      (latestEvent.event_type !== "call.ai_completed" &&
        latestEvent.event_type !== "disposition.auto_filled") ||
      !latestEvent.payload?.call_id
    ) {
      return;
    }
    const cid = String(latestEvent.payload.call_id);
    const extracted = latestEvent.payload.extracted as AIExtractedFields | undefined;
    apiFetch<CallRecord>(`/calls/${cid}`)
      .then((call) => {
        openAiDispositionReview(call, extracted);
        setFeedback("AI call completed — call outcome auto-filled for review.");
        queryClient.invalidateQueries({ queryKey: ["leads"] });
        queryClient.invalidateQueries({ queryKey: ["calls"] });
      })
      .catch(() => {});
  }, [latestEvent, queryClient]);

  const aiCallMutation = useMutation({
    mutationFn: async (lead: Lead) => {
      setAiCallingLeadId(lead.id);
      setErrorMsg(null);
      return apiFetch<import("@/lib/types").ExotelCallInitResponse>("/ai/voice/exotel/calls", {
        method: "POST",
        body: JSON.stringify({ lead_id: lead.id }),
      });
    },
    onSuccess: async (res) => {
      playSuccess();
      setAiCallingLeadId(null);
      if (res.session?.call_id) {
        try {
          const call = await apiFetch<CallRecord>(`/calls/${res.session.call_id}`);
          openAiDispositionReview(call, call.ai_extracted_json ?? undefined);
          setFeedback(
            `Exotel + Gemini Live call initiated (${res.exotel_call_sid} • ${res.exotel_status}).`
          );
        } catch {
          setFeedback(
            `Exotel + Gemini Live call initiated (${res.exotel_call_sid} • ${res.exotel_status}).`
          );
        }
      } else {
        setFeedback(
          `Exotel + Gemini Live call initiated (${res.exotel_call_sid} • ${res.exotel_status}).`
        );
      }
      queryClient.invalidateQueries({ queryKey: ["leads"] });
      queryClient.invalidateQueries({ queryKey: ["calls"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
    onError: (err) => {
      playError();
      setAiCallingLeadId(null);
      if (err instanceof ApiError && (err.status === 409 || /pending|disposition/i.test(err.message))) {
        setErrorMsg("Finish the previous call first");
      } else {
        setErrorMsg(err instanceof ApiError ? err.message : "Failed to initiate Exotel AI call");
      }
    },
  });

  const confirmAiDispositionMutation = useMutation({
    mutationFn: async () => {
      if (!aiReviewCall) throw new Error("No AI call selected");
      return apiFetch<CallRecord>(`/calls/${aiReviewCall.id}/disposition`, {
        method: "POST",
        body: JSON.stringify({
          disposition: aiDisposition,
          satisfaction_score: aiReviewCall.duration_seconds > 0 ? aiCsat : null,
          summary: aiSummary || null,
          notes: aiNotes || null,
          follow_up: aiFollowUpDue
            ? {
                title: aiSummary || "AI Follow-up Callback",
                due_at: new Date(aiFollowUpDue).toISOString(),
                notes: aiNotes || null,
              }
            : null,
        }),
      });
    },
    onSuccess: () => {
      playSuccess();
      setFeedback(`AI call outcome "${aiDisposition}" confirmed and CRM updated.`);
      setAiReviewCall(null);
      queryClient.invalidateQueries({ queryKey: ["leads"] });
      queryClient.invalidateQueries({ queryKey: ["calls"] });
      queryClient.invalidateQueries({ queryKey: ["followups"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
    onError: (err) => {
      playError();
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to confirm call outcome");
    },
  });

  const handlePlayAiRecording = async (callId: string) => {
    setAiRecordingError(null);
    setAiAudioUrl(null);
    try {
      const res = await apiFetch<{ stream_url: string; expires_in_seconds: number }>(
        `/recordings/${callId}/access-url`,
        { method: "POST" }
      );
      setAiAudioUrl(`${getApiRootOrigin()}${res.stream_url}`);
    } catch (err) {
      setAiRecordingError(err instanceof ApiError ? err.message : "Recording access denied");
    }
  };

  const assignableAgents = users.filter((u) => u.role === "employee" || u.role === "team_leader");

  const createLeadMutation = useMutation({
    mutationFn: () =>
      apiFetch("/leads", {
        method: "POST",
        body: JSON.stringify({
          full_name: newName,
          phone: newPhone,
          company: newCompany || null,
          branch_id: user?.role === "super_admin" ? newBranchId || branches[0]?.id : null,
          priority: newPriority,
        }),
      }),
    onSuccess: () => {
      setShowCreate(false);
      setNewName("");
      setNewPhone("");
      setNewCompany("");
      setFeedback("Lead created successfully.");
      setErrorMsg(null);
      queryClient.invalidateQueries({ queryKey: ["leads"] });
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Failed to create lead"),
  });

  const assignMutation = useMutation({
    mutationFn: () =>
      apiFetch<Lead[]>("/leads/assign", {
        method: "POST",
        body: JSON.stringify({
          lead_ids: selectedLeadIds,
          assigned_to_user_id: assignUserId,
        }),
      }),
    onSuccess: (updated) => {
      setFeedback(`Assigned ${updated.length} lead(s).`);
      setErrorMsg(null);
      setSelectedLeadIds([]);
      queryClient.invalidateQueries({ queryKey: ["leads"] });
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Failed to assign leads"),
  });

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setErrorMsg(null);
    setImportResultMsg(null);
    const formData = new FormData();
    formData.append("file", file);
    try {
      const preview = await apiFetch<ImportPreview>("/leads/imports/preview", {
        method: "POST",
        body: formData,
      });
      setImportPreview(preview);
    } catch (err) {
      playError();
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to preview CSV/Excel");
    }
  };

  const confirmImportMutation = useMutation({
    mutationFn: () => {
      if (!importPreview) throw new Error("No preview loaded");
      return apiFetch<{
        created_count: number;
        duplicate_count: number;
        error_count: number;
      }>("/leads/imports/confirm", {
        method: "POST",
        body: JSON.stringify({
          import_token: importPreview.import_token,
          branch_id: user?.role === "super_admin" ? importBranchId || branches[0]?.id : null,
          skip_duplicates: true,
        }),
      });
    },
    onSuccess: (res) => {
      playSuccess();
      setImportResultMsg(
        `Import complete: ${res.created_count} created, ${res.duplicate_count} duplicates skipped, ${res.error_count} errors.`
      );
      setImportPreview(null);
      queryClient.invalidateQueries({ queryKey: ["leads"] });
    },
    onError: (err) => {
      playError();
      setErrorMsg(err instanceof ApiError ? err.message : "Import failed");
    },
  });

  const toggleLead = (id: string) => {
    setSelectedLeadIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[var(--foreground)]">Leads</h1>
          <p className="text-sm text-[var(--muted-foreground)]">
            Centralized customer records with branch-scoped lead ownership.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {hasPermission("leads:import") && (
            <Button size="sm" onClick={() => setShowImport((v) => !v)}>
              <Upload className="h-3.5 w-3.5" />
              Import Leads
            </Button>
          )}
        </div>
      </div>

      {errorMsg && (
        <div role="alert" className="rounded-lg bg-rose-600 px-4 py-2 text-xs font-medium text-white shadow-sm">
          {errorMsg}
        </div>
      )}
      {hasPendingDisposition && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs font-medium text-amber-900"
        >
          <span>Finish the previous call first before starting a new call.</span>
          <Link href="/workspace" className="font-semibold text-blue-700 hover:underline">
            Open Call Outcome Form
          </Link>
        </div>
      )}
      {feedback && (
        <div className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-medium text-white shadow-sm">
          {feedback}
        </div>
      )}

      {/* Leads Summary KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="theme-card-solid flex min-h-[116px] flex-col justify-center border border-blue-800/35 bg-blue-600 text-white hover:-translate-y-0.5">
          <CardContent className="flex flex-col justify-center gap-2 p-4 sm:p-6">
            <CardDescription className="text-xs font-medium text-blue-100/90">
              Total Leads in Scope
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {leadsPage?.total ?? 0}
            </CardTitle>
            <p className="text-xs text-blue-100/90">
              Showing {(leadsPage?.items || []).length} on page {page}
            </p>
          </CardContent>
        </Card>
        <Card className="theme-card-solid flex min-h-[116px] flex-col justify-center border border-emerald-800/35 bg-emerald-600 text-white hover:-translate-y-0.5">
          <CardContent className="flex flex-col justify-center gap-2 p-4 sm:p-6">
            <CardDescription className="text-xs font-medium text-emerald-100">
              Interested &amp; Joined
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {(leadsPage?.items || []).filter((l) => ["Interested", "Converted", "Joined"].includes(l.status)).length}
            </CardTitle>
            <p className="text-xs text-emerald-100">Positive stage leads on current page</p>
          </CardContent>
        </Card>
        <Card className="theme-card-solid flex min-h-[116px] flex-col justify-center border border-amber-700/35 bg-amber-500 text-slate-900 hover:-translate-y-0.5">
          <CardContent className="flex flex-col justify-center gap-2 p-4 sm:p-6">
            <CardDescription className="text-xs font-semibold text-slate-900/80">
              Follow-up &amp; New
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-slate-900">
              {(leadsPage?.items || []).filter((l) => ["New", "Assigned", "Follow-up", "Trial booked"].includes(l.status)).length}
            </CardTitle>
            <p className="text-xs font-medium text-slate-900/80">Active leads awaiting callback</p>
          </CardContent>
        </Card>
        <Card className="theme-card-solid flex min-h-[116px] flex-col justify-center border border-blue-800/35 bg-blue-600 text-white hover:-translate-y-0.5">
          <CardContent className="flex flex-col justify-center gap-2 p-4 sm:p-6">
            <CardDescription className="text-xs font-medium text-blue-100/90">
              AI Call Eligible
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {(leadsPage?.items || []).filter((l) => isLeadEligibleForAiCall(l)).length}
            </CardTitle>
            <p className="text-xs text-blue-100/90">Ready for automated qualification</p>
          </CardContent>
        </Card>
      </div>

      {/* AI Call Auto-Filled Disposition Review Panel */}
      {aiReviewCall && (
        <Card>
          <CardHeader className="pb-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Bot className="h-4 w-4 text-blue-700" />
                  AI Call Outcome Review • {aiReviewCall.customer_name || aiReviewCall.to_e164}
                </CardTitle>
                <CardDescription>
                  Call ID: <span className="font-mono-telemetry">{aiReviewCall.id}</span>
                </CardDescription>
              </div>
              <Badge variant="info" data-testid="ai-autofill-badge">
                Auto-filled by AI — review and confirm
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="space-y-1">
                <label className="text-xs font-medium text-[var(--text-body)]">Call Outcome</label>
                <Select value={aiDisposition} onChange={(e) => setAiDisposition(e.target.value)}>
                  {["Interested", "Follow-up Required", "Call Back Later", "Not Interested", "Converted", "Invalid Number"].map((opt) => (
                    <option key={opt} value={opt}>{opt}</option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1">
                <label className="text-xs font-medium text-[var(--text-body)]">Satisfaction / Interest (1–5)</label>
                <Select value={String(aiCsat)} onChange={(e) => setAiCsat(Number(e.target.value))}>
                  {[1, 2, 3, 4, 5].map((n) => (
                    <option key={n} value={n}>{n}</option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1">
                <label className="text-xs font-medium text-[var(--text-body)]">Preferred Callback</label>
                <Input
                  type="datetime-local"
                  value={aiFollowUpDue}
                  onChange={(e) => setAiFollowUpDue(e.target.value)}
                />
              </div>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <label className="text-xs font-medium text-[var(--text-body)]">Goal Summary</label>
                <Input value={aiSummary} onChange={(e) => setAiSummary(e.target.value)} />
              </div>
              <div className="space-y-1">
                <label className="text-xs font-medium text-[var(--text-body)]">Extracted Notes</label>
                <Input value={aiNotes} onChange={(e) => setAiNotes(e.target.value)} />
              </div>
            </div>

            <div className="rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 font-medium text-[var(--foreground)]">
                  <Volume2 className="h-3.5 w-3.5 text-blue-700" />
                  {canPlayRecordings ? "AI Call Recording" : "Recording saved"}
                </span>
                {canPlayRecordings && aiReviewCall.recording_available ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => handlePlayAiRecording(aiReviewCall.id)}
                  >
                    <Play className="h-3.5 w-3.5" />
                    Play Recording
                  </Button>
                ) : (
                  <span className="inline-flex items-center gap-1 text-[11px] text-[var(--muted-foreground)]">
                    <Lock className="h-3 w-3" />
                    Recording restricted to admins
                  </span>
                )}
              </div>
              {canPlayRecordings && aiRecordingError && (
                <p className="mt-1.5 text-xs text-red-600">{aiRecordingError}</p>
              )}
              {canPlayRecordings && aiAudioUrl && (
                <audio controls src={aiAudioUrl} className="mt-2 w-full">
                  Your browser does not support audio playback.
                </audio>
              )}
            </div>

            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                onClick={() => confirmAiDispositionMutation.mutate()}
                disabled={confirmAiDispositionMutation.isPending}
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                {confirmAiDispositionMutation.isPending ? "Saving..." : "Confirm & Save Call Outcome"}
              </Button>
              <Button size="sm" variant="outline" onClick={() => setAiReviewCall(null)}>
                Close
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* CSV Import Panel */}
      {showImport && hasPermission("leads:import") && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <FileSpreadsheet className="h-4 w-4 text-blue-700" />
              Bulk Lead Import (CSV / Excel)
            </CardTitle>
            <CardDescription>
              Automatic E.164 normalization, duplicate checks, and spreadsheet formula-injection sanitization.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {importResultMsg && (
              <div className="rounded-lg bg-green-600 p-3 text-xs font-medium text-white shadow-sm">
                {importResultMsg}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-3">
              <input
                type="file"
                accept=".csv,.xlsx"
                aria-label="Upload CSV or Excel file"
                onChange={handleFileUpload}
                className="text-xs text-[var(--text-body)] file:mr-3 file:rounded-xl file:border file:border-[var(--border-input)] file:bg-[var(--surface-subtle)] file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-[var(--foreground)]"
              />
              {user?.role === "super_admin" && branches.length > 0 && (
                <Select
                  value={importBranchId || branches[0]?.id || ""}
                  onChange={(e) => setImportBranchId(e.target.value)}
                  className="w-48"
                >
                  {branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      Branch: {b.name}
                    </option>
                  ))}
                </Select>
              )}
            </div>

            {importPreview && (
              <div className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span>
                    <strong>{importPreview.filename}</strong> ({importPreview.total_rows} rows)
                  </span>
                  <div className="flex gap-2">
                    <Badge variant="success">{importPreview.valid_count} valid</Badge>
                    <Badge variant="warning">{importPreview.duplicate_count} duplicates</Badge>
                    <Badge variant="danger">{importPreview.error_count} errors</Badge>
                  </div>
                </div>
                <div className="max-h-48 overflow-x-auto overflow-y-auto rounded-xl border border-[var(--border)] bg-[var(--card)]">
                  <table className="w-full text-left text-xs">
                    <thead className="sticky top-0 z-10 bg-blue-50 text-slate-700">
                      <tr>
                        <th className="p-2">#</th>
                        <th className="p-2">Name</th>
                        <th className="p-2">Phone</th>
                        <th className="p-2">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-subtle)]">
                      {importPreview.preview_rows.slice(0, 8).map((r) => (
                        <tr key={r.row_number}>
                          <td className="p-2">{r.row_number}</td>
                          <td className="p-2">{r.full_name || "—"}</td>
                          <td className="font-mono-telemetry p-2">{r.phone_e164 || r.phone_raw}</td>
                          <td className="p-2">
                            <Badge variant={statusToBadgeVariant(r.status === "valid" ? "ok" : r.status)}>
                              {r.error ? `${r.status}: ${r.error}` : r.status}
                            </Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <Button
                  size="sm"
                  onClick={() => confirmImportMutation.mutate()}
                  disabled={confirmImportMutation.isPending}
                >
                  {confirmImportMutation.isPending ? "Importing..." : "Confirm Import"}
                </Button>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Create Lead Panel */}
      {showCreate && (
        <Card>
          <CardHeader>
            <CardTitle>Create New Lead</CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <Input
              placeholder="Customer full name"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
            />
            <Input
              placeholder="+919876543210"
              value={newPhone}
              onChange={(e) => setNewPhone(e.target.value)}
            />
            <Input
              placeholder="Company (optional)"
              value={newCompany}
              onChange={(e) => setNewCompany(e.target.value)}
            />
            {user?.role === "super_admin" && (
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
            )}
            <div className="flex gap-2">
              <Select value={newPriority} onChange={(e) => setNewPriority(e.target.value)}>
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="urgent">Urgent</option>
              </Select>
              <Button onClick={() => createLeadMutation.mutate()} disabled={createLeadMutation.isPending}>
                Save
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Search & Progressive Filters */}
      <Card>
        <CardContent className="space-y-3 p-4 sm:p-6">
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative min-w-[220px] flex-1">
              <Search className="absolute left-3 top-3 h-4 w-4 text-[var(--muted-foreground)]" />
              <Input
                placeholder="Search name, phone, company..."
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                className="pl-9"
              />
            </div>

            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setShowMoreFilters((v) => !v)}
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              {showMoreFilters ? "Hide filters" : "More filters"}
              {(statusFilter || branchFilter) && (
                <Badge variant="info" className="ml-1 px-1.5 py-0 text-[10px]">
                  {[statusFilter, branchFilter].filter(Boolean).length}
                </Badge>
              )}
            </Button>

            {hasPermission("leads:create") && (
              <div className="relative">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setShowActionsMenu((v) => !v)}
                  aria-label="More lead actions"
                >
                  <MoreVertical className="h-3.5 w-3.5" />
                  Actions
                </Button>
                {showActionsMenu && (
                  <div className="theme-popover absolute right-0 z-30 mt-1.5 w-44 rounded-xl border border-blue-200 bg-white p-1.5">
                    <button
                      type="button"
                      onClick={() => {
                        setShowCreate((v) => !v);
                        setShowActionsMenu(false);
                      }}
                      className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-xs font-medium text-[var(--foreground)] hover:bg-blue-50"
                    >
                      <Plus className="h-3.5 w-3.5 text-blue-700" />
                      {showCreate ? "Hide New Lead Form" : "New Lead"}
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>

          {showMoreFilters && (
            <div className="flex flex-wrap items-center gap-3 border-t border-[var(--border-subtle)] pt-3">
              <Select
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(1);
                }}
                className="w-40"
              >
                <option value="">All Statuses</option>
                {[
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
                ].map(
                  (s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  )
                )}
                {statusFilter &&
                  ![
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
                  ].includes(statusFilter) && (
                    <option value={statusFilter}>{statusFilter}</option>
                  )}
              </Select>

              {user?.role === "super_admin" && (
                <Select
                  value={branchFilter}
                  onChange={(e) => {
                    setBranchFilter(e.target.value);
                    setPage(1);
                  }}
                  className="w-44"
                >
                  <option value="">All Branches</option>
                  {branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                    </option>
                  ))}
                </Select>
              )}

              {(statusFilter || branchFilter || queuedOnly) && (
                <button
                  type="button"
                  onClick={() => {
                    setStatusFilter("");
                    setBranchFilter("");
                    setStudioQuery("");
                    setQueuedOnly(false);
                    setPage(1);
                  }}
                  className="text-xs font-medium text-blue-700 hover:underline"
                >
                  Clear filters
                </button>
              )}
            </div>
          )}

          {(statusFilter || branchFilter || studioQuery || queuedOnly) && (
            <div className="flex flex-wrap items-center gap-2 pt-1 text-xs">
              {statusFilter && (
                <Badge variant="info">Status: {statusFilter}</Badge>
              )}
              {(branchFilter || studioQuery) && (
                <Badge variant="info">
                  Studio: {branches.find((b) => b.id === branchFilter)?.name || studioQuery || branchFilter}
                </Badge>
              )}
              {queuedOnly && (
                <Badge variant="warning">Queued leads</Badge>
              )}
              <button
                type="button"
                onClick={() => {
                  setStatusFilter("");
                  setBranchFilter("");
                  setStudioQuery("");
                  setQueuedOnly(false);
                  setPage(1);
                }}
                className="font-medium text-blue-700 hover:underline"
              >
                Reset
              </button>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Bulk Assignment Bar */}
      {selectedLeadIds.length > 0 && hasPermission("leads:assign") && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-blue-200 bg-[var(--surface-muted)] p-3.5 shadow-[var(--shadow-card)]">
          <span className="text-xs font-medium text-[var(--foreground)]">
            {selectedLeadIds.length} lead(s) selected
          </span>
          <div className="flex items-center gap-2">
            <Select
              value={assignUserId}
              onChange={(e) => setAssignUserId(e.target.value)}
              className="w-56 bg-[var(--card)]"
            >
              <option value="">Select assignee...</option>
              {assignableAgents.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.full_name} ({a.extension || a.role})
                </option>
              ))}
            </Select>
            <Button
              size="sm"
              disabled={!assignUserId || assignMutation.isPending}
              onClick={() => assignMutation.mutate()}
            >
              <UserCheck className="h-3.5 w-3.5" />
              Assign
            </Button>
          </div>
        </div>
      )}

      {/* Leads Data Table */}
      <Card>
        <CardContent className="p-4 sm:p-6">
          {isLoading ? (
            <div className="space-y-2 py-4">
              {[1, 2, 3, 4].map((i) => (
                <div key={i} className="h-10 animate-pulse rounded-xl bg-[var(--surface-muted)]" />
              ))}
            </div>
          ) : (
            <div className="max-h-[calc(100vh-320px)] overflow-x-auto overflow-y-auto">
              <table className="w-full text-left text-sm">
                <thead className="sticky top-0 z-10 bg-blue-50 text-slate-700">
                  <tr className="border-b border-[var(--border)] text-xs uppercase text-slate-700">
                    {hasPermission("leads:assign") && <th className="py-2.5 pr-3 w-8"></th>}
                    <th className="py-2.5 pr-4">Customer</th>
                    <th className="py-2.5 pr-4">Phone</th>
                    <th className="py-2.5 pr-4">Branch</th>
                    <th className="py-2.5 pr-4">Assignee</th>
                    <th className="py-2.5 pr-4">Priority</th>
                    <th className="py-2.5 pr-4">Status</th>
                    <th className="py-2.5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {(leadsPage?.items || [])
                    .filter((l) =>
                      !queuedOnly ||
                      l.assignment_status === "queued_unmatched" ||
                      l.assignment_status === "queued_cap" ||
                      !l.assigned_to_user_id
                    )
                    .map((lead) => (
                    <tr key={lead.id} className="hover:bg-blue-50/60">
                      {hasPermission("leads:assign") && (
                        <td className="py-2.5 pr-3">
                          <input
                            type="checkbox"
                            checked={selectedLeadIds.includes(lead.id)}
                            onChange={() => toggleLead(lead.id)}
                            aria-label={`Select ${lead.customer_name}`}
                          />
                        </td>
                      )}
                      <td className="py-2.5 pr-4">
                        <Link
                          href={`/customers/${lead.customer_id}`}
                          className="font-medium text-blue-700 hover:underline"
                        >
                          {lead.customer_name}
                        </Link>
                        {lead.customer_company && (
                          <div className="text-xs text-[var(--muted-foreground)]">{lead.customer_company}</div>
                        )}
                      </td>
                      <td className="font-mono-telemetry py-2.5 pr-4 text-xs">
                        {lead.customer_phone_e164}
                      </td>
                      <td className="py-2.5 pr-4 text-xs text-[var(--text-body)]">{lead.branch_name || "—"}</td>
                      <td className="py-2.5 pr-4 text-xs text-[var(--text-body)]">
                        {lead.assigned_to_name || "Unassigned"}
                      </td>
                      <td className="py-2.5 pr-4">
                        <Badge variant={statusToBadgeVariant(lead.priority)}>{lead.priority}</Badge>
                      </td>
                      <td className="py-2.5 pr-4">
                        <Badge variant={statusToBadgeVariant(lead.status)}>{lead.status}</Badge>
                      </td>
                      <td className="py-2.5 text-right">
                        <div className="inline-flex items-center justify-end gap-2">
                          {hasPermission("calls:initiate") && isLeadEligibleForAiCall(lead) && (
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              disabled={aiCallMutation.isPending}
                              onClick={() => aiCallMutation.mutate(lead)}
                            >
                              {aiCallMutation.isPending && aiCallingLeadId === lead.id ? (
                                <>
                                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                  AI is calling...
                                </>
                              ) : (
                                <>
                                  <Bot className="h-3.5 w-3.5 text-blue-700" />
                                  AI Call
                                </>
                              )}
                            </Button>
                          )}
                          <Link
                            href={`/customers/${lead.customer_id}`}
                            className="text-xs font-medium text-[var(--text-body)] hover:text-blue-700"
                          >
                            Timeline
                          </Link>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* Pagination */}
          {leadsPage && leadsPage.total > leadsPage.page_size && (
            <div className="mt-4 flex items-center justify-between border-t border-[var(--border-subtle)] pt-3 text-xs text-[var(--text-body)]">
              <span>
                Showing page {leadsPage.page} ({leadsPage.total} total leads)
              </span>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page * leadsPage.page_size >= leadsPage.total}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
