"use client";

import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, CheckCircle2, ChevronDown, ChevronRight, Lock, Play, Volume2, X } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch, ApiError, getApiRootOrigin } from "@/lib/api-client";
import type { CallDetail, CallRecord, FollowUpItem } from "@/lib/types";
import { formatDuration, formatUtcToLocal } from "@/lib/utils";
import { Badge, statusToBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";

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

export default function CallsPage() {
  const { user, hasPermission } = useAuth();
  const queryClient = useQueryClient();
  const [direction, setDirection] = useState("");
  const [status, setStatus] = useState("");
  const [followupFilter, setFollowupFilter] = useState<"" | "overdue" | "today">("");

  useEffect(() => {
    if (typeof window === "undefined") return;
    const sp = new URLSearchParams(window.location.search);
    const rawStatus = (sp.get("status") ?? "").trim().toLowerCase();
    const rawOutcome = (sp.get("outcome") ?? "").trim().toLowerCase();
    const rawDirection = (sp.get("direction") ?? "").trim().toLowerCase();
    const rawFollowup = (sp.get("followup") ?? "").trim().toLowerCase();

    const resolvedStatus =
      OUTCOME_TO_CALL_STATUS[rawStatus] ||
      OUTCOME_TO_CALL_STATUS[rawOutcome] ||
      rawStatus;
    if (resolvedStatus) setStatus(resolvedStatus);
    if (rawDirection === "incoming" || rawDirection === "outgoing") {
      setDirection(rawDirection);
    }
    if (rawFollowup === "overdue" || rawFollowup === "today") {
      setFollowupFilter(rawFollowup);
    }
  }, []);
  const [selectedCallId, setSelectedCallId] = useState<string | null>(null);
  const [showRecordingDetails, setShowRecordingDetails] = useState(false);
  const [showProviderEvents, setShowProviderEvents] = useState(false);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [recordingError, setRecordingError] = useState<string | null>(null);

  const params = new URLSearchParams({ page: "1", page_size: "30" });
  if (direction) params.set("direction", direction);
  if (status) params.set("status", status);

  const { data, isLoading } = useQuery({
    queryKey: ["calls", direction, status],
    queryFn: () => apiFetch<{ items: CallRecord[]; total: number }>(`/calls?${params.toString()}`),
    enabled: Boolean(user),
  });

  const { data: callDetail } = useQuery({
    queryKey: ["call-detail", selectedCallId],
    queryFn: () => apiFetch<CallDetail>(`/calls/${selectedCallId}`),
    enabled: Boolean(selectedCallId),
  });

  const { data: rawFollowups } = useQuery({
    queryKey: ["followups"],
    queryFn: () => apiFetch<FollowUpItem[]>("/follow-ups"),
    enabled: Boolean(user),
  });

  const completeFollowupMutation = useMutation({
    mutationFn: (id: string) => apiFetch(`/follow-ups/${id}/complete`, { method: "POST" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["followups"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
  });

  const followups = Array.isArray(rawFollowups) ? rawFollowups : [];
  const pendingFollowups = followups.filter((f) => f.status === "Pending");
  const nowMs = Date.now();
  const todayStr = new Date().toDateString();

  const isFollowupOverdue = (f: FollowUpItem) => new Date(f.due_at).getTime() < nowMs;
  const isFollowupToday = (f: FollowUpItem) => new Date(f.due_at).toDateString() === todayStr;

  const overdueFollowupsCount = pendingFollowups.filter(isFollowupOverdue).length;
  const todayFollowupsCount = pendingFollowups.filter(isFollowupToday).length;

  const followupByLeadOrCustomer = new Map<string, FollowUpItem>();
  for (const f of pendingFollowups) {
    if (f.lead_id && !followupByLeadOrCustomer.has(f.lead_id)) {
      followupByLeadOrCustomer.set(f.lead_id, f);
    }
    if (f.customer_id && !followupByLeadOrCustomer.has(f.customer_id)) {
      followupByLeadOrCustomer.set(f.customer_id, f);
    }
  }

  const displayedCalls = (data?.items || []).filter((c) => {
    if (!followupFilter) return true;
    const fu =
      (c.lead_id ? followupByLeadOrCustomer.get(c.lead_id) : undefined) ||
      (c.customer_id ? followupByLeadOrCustomer.get(c.customer_id) : undefined);
    if (!fu) return false;
    return followupFilter === "overdue" ? isFollowupOverdue(fu) : isFollowupToday(fu);
  });

  const canPlayRecordings =
    user &&
    (user.role === "super_admin" || user.role === "branch_admin") &&
    user.recording_access_authorized &&
    hasPermission("recordings:read");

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

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[var(--foreground)]">
            Call Logs
          </h1>
          <p className="text-sm text-[var(--muted-foreground)]">
            Call logs, CRM call outcomes, and recording access. Click a row to inspect details.
          </p>
        </div>
      </div>

      {/* Calls Summary KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="theme-card-solid flex min-h-[116px] flex-col justify-center border border-blue-800/35 bg-blue-600 text-white hover:-translate-y-0.5">
          <CardContent className="flex flex-col justify-center gap-2 p-4 sm:p-6">
            <CardDescription className="text-xs font-medium text-blue-100/90">
              Total Calls Logged
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {data?.total ?? 0}
            </CardTitle>
            <p className="text-xs text-blue-100/90">Scoped telephony log</p>
          </CardContent>
        </Card>
        <Card className="theme-card-solid flex min-h-[116px] flex-col justify-center border border-emerald-800/35 bg-emerald-600 text-white hover:-translate-y-0.5">
          <CardContent className="flex flex-col justify-center gap-2 p-4 sm:p-6">
            <CardDescription className="text-xs font-medium text-emerald-100">
              Connected / Completed
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {(data?.items || []).filter((c) => ["connected", "completed"].includes(c.status)).length}
            </CardTitle>
            <p className="text-xs text-emerald-100">Completed conversations in view</p>
          </CardContent>
        </Card>
        <Card className="theme-card-solid flex min-h-[116px] flex-col justify-center border border-rose-800/35 bg-rose-600 text-white hover:-translate-y-0.5">
          <CardContent className="flex flex-col justify-center gap-2 p-4 sm:p-6">
            <CardDescription className="text-xs font-medium text-rose-100">
              Missed / Failed / Busy
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {(data?.items || []).filter((c) => ["missed", "failed", "busy", "no_answer"].includes(c.status)).length}
            </CardTitle>
            <p className="text-xs text-rose-100">Unanswered attempts in view</p>
          </CardContent>
        </Card>
        <Card className="theme-card-solid flex min-h-[116px] flex-col justify-center border border-blue-800/35 bg-blue-600 text-white hover:-translate-y-0.5">
          <CardContent className="flex flex-col justify-center gap-2 p-4 sm:p-6">
            <CardDescription className="text-xs font-medium text-blue-100/90">
              AI Qualified Calls
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {(data?.items || []).filter((c) => c.is_ai_call).length}
            </CardTitle>
            <p className="text-xs text-blue-100/90">Auto-filled &amp; recorded in view</p>
          </CardContent>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className={selectedCallId ? "lg:col-span-7" : "lg:col-span-12"}>
          <CardHeader className="flex flex-col gap-3 pb-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle className="flex flex-wrap items-center gap-2 text-base">
                <span>Call Logs ({displayedCalls.length})</span>
                {overdueFollowupsCount > 0 && (
                  <Badge variant="danger">{overdueFollowupsCount} overdue</Badge>
                )}
                {todayFollowupsCount > 0 && (
                  <Badge variant="warning">{todayFollowupsCount} today</Badge>
                )}
              </CardTitle>
              <CardDescription>
                Call history, follow-ups due today/overdue, recordings, and provider events
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {(status || direction || followupFilter) && (
                <button
                  type="button"
                  onClick={() => {
                    setStatus("");
                    setDirection("");
                    setFollowupFilter("");
                    if (typeof window !== "undefined") {
                      window.history.replaceState(null, "", window.location.pathname);
                    }
                  }}
                  className="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-medium text-blue-700 hover:bg-blue-100"
                >
                  <span>
                    Filter: {[direction, status, followupFilter].filter(Boolean).join(" • ")}
                  </span>
                  <X className="h-3 w-3" />
                </button>
              )}
              <Select
                value={followupFilter}
                onChange={(e) => setFollowupFilter(e.target.value as "" | "overdue" | "today")}
                className="w-40"
              >
                <option value="">All Follow-ups</option>
                <option value="overdue">Overdue Follow-ups</option>
                <option value="today">Follow-ups Today</option>
              </Select>
              <Select value={direction} onChange={(e) => setDirection(e.target.value)} className="w-36">
                <option value="">All Directions</option>
                <option value="outgoing">Outgoing</option>
                <option value="incoming">Incoming</option>
              </Select>
              <Select value={status} onChange={(e) => setStatus(e.target.value)} className="w-36">
                <option value="">All States</option>
                {["completed", "connected", "ringing", "missed", "busy", "no_answer", "failed"].map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </Select>
            </div>
          </CardHeader>
          <CardContent className="pt-2">
            {isLoading ? (
              <div className="h-48 animate-pulse rounded-xl bg-[var(--surface-muted)]" />
            ) : (
              <div className="max-h-[calc(100vh-260px)] overflow-x-auto overflow-y-auto">
                <table className="w-full text-left text-sm">
                  <thead className="sticky top-0 z-10 bg-blue-50 text-slate-700">
                    <tr className="border-b border-[var(--border)] text-xs uppercase text-slate-700">
                      <th className="py-2.5 pr-3">Customer / Number</th>
                      <th className="py-2.5 pr-3">Agent</th>
                      <th className="py-2.5 pr-3">Direction</th>
                      <th className="py-2.5 pr-3">State</th>
                      <th className="py-2.5 pr-3">Call Outcome</th>
                      <th className="py-2.5 pr-3">Follow-up</th>
                      <th className="py-2.5 text-right">Duration</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {displayedCalls.map((c) => {
                      const fu =
                        (c.lead_id ? followupByLeadOrCustomer.get(c.lead_id) : undefined) ||
                        (c.customer_id ? followupByLeadOrCustomer.get(c.customer_id) : undefined);
                      const fuOverdue = fu ? isFollowupOverdue(fu) : false;
                      const fuToday = fu ? isFollowupToday(fu) : false;
                      return (
                      <tr
                        key={c.id}
                        data-sound="click"
                        onClick={() => {
                          setSelectedCallId((prev) => (prev === c.id ? null : c.id));
                          setShowRecordingDetails(false);
                          setShowProviderEvents(false);
                          setAudioUrl(null);
                          setRecordingError(null);
                        }}
                        className="cursor-pointer hover:bg-blue-50/60"
                      >
                        <td className="py-2.5 pr-3">
                          <div className="flex items-center gap-1.5 font-medium text-[var(--foreground)]">
                            <span>{c.customer_name || c.to_e164}</span>
                            {c.is_ai_call && (
                              <Badge variant="info" className="gap-1 px-1.5 py-0 text-[10px]">
                                <Bot className="h-3 w-3" />
                                AI
                              </Badge>
                            )}
                          </div>
                          <div className="font-mono-telemetry text-[11px] text-[var(--muted-foreground)]">
                            {c.direction === "incoming" ? c.from_e164 : c.to_e164}
                          </div>
                        </td>
                        <td className="py-2.5 pr-3 text-xs text-[var(--text-body)]">
                          {c.employee_name || "Unassigned"}
                        </td>
                        <td className="py-2.5 pr-3">
                          <Badge variant={statusToBadgeVariant(c.direction)}>{c.direction}</Badge>
                        </td>
                        <td className="py-2.5 pr-3">
                          <Badge variant={statusToBadgeVariant(c.status)}>{c.status}</Badge>
                        </td>
                        <td className="py-2.5 pr-3 text-xs">
                          {c.disposition ? (
                            <Badge variant="info">{c.disposition.disposition}</Badge>
                          ) : (
                            <span className="text-[var(--muted-foreground)]">{c.disposition_status}</span>
                          )}
                        </td>
                        <td className="py-2.5 pr-3 text-xs">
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
                        <td className="font-mono-telemetry py-2.5 text-right text-xs">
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

        {selectedCallId && (
        <Card className="lg:col-span-5">
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <CardTitle>Call Detail</CardTitle>
                {callDetail?.is_ai_call && (
                  <Badge variant="info" className="gap-1">
                    <Bot className="h-3 w-3" />
                    AI
                  </Badge>
                )}
              </div>
              <button
                type="button"
                aria-label="Close call detail"
                onClick={() => setSelectedCallId(null)}
                className="inline-flex h-7 w-7 items-center justify-center rounded-lg text-[var(--muted-foreground)] hover:bg-blue-50 hover:text-[var(--foreground)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <CardDescription>
              {callDetail
                ? `Call SID: ${callDetail.provider_call_id || callDetail.id}`
                : "Loading call details..."}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {callDetail ? (
              <>
                <div className="grid grid-cols-2 gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] p-3 text-xs">
                  <div>
                    <span className="text-[var(--muted-foreground)]">Caller ID:</span>
                    <div className="font-mono-telemetry font-medium">{callDetail.caller_id_e164}</div>
                  </div>
                  <div>
                    <span className="text-[var(--muted-foreground)]">Started:</span>
                    <div>{formatUtcToLocal(callDetail.started_at)}</div>
                  </div>
                </div>

                {/* Recording Details (Progressive Disclosure) */}
                <div className="rounded-xl border border-[var(--border)] p-3.5">
                  <button
                    type="button"
                    onClick={() => setShowRecordingDetails((v) => !v)}
                    className="flex w-full items-center justify-between text-left text-xs font-semibold text-[var(--foreground)]"
                  >
                    <span className="flex items-center gap-1.5">
                      <Volume2 className="h-4 w-4 text-blue-700" />
                      Call Recording Details
                    </span>
                    <span className="flex items-center gap-1 text-blue-700">
                      {!canPlayRecordings && <Lock className="h-3.5 w-3.5 text-[var(--muted-foreground)]" />}
                      {showRecordingDetails ? (
                        <ChevronDown className="h-4 w-4" />
                      ) : (
                        <ChevronRight className="h-4 w-4" />
                      )}
                    </span>
                  </button>

                  {showRecordingDetails && (
                    <div className="mt-3">
                      {!canPlayRecordings ? (
                        <p className="text-xs text-[var(--muted-foreground)]">
                          {callDetail.recording_available
                            ? "Recording saved. Playback is restricted to explicitly authorized administrators."
                            : "Recording playback is restricted to explicitly authorized administrators."}
                        </p>
                      ) : !callDetail.recording_available ? (
                        <p className="text-xs text-[var(--muted-foreground)]">No recording artifact available.</p>
                      ) : (
                        <div className="space-y-2">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => handleLoadRecording(callDetail.id)}
                          >
                            <Play className="h-3.5 w-3.5" />
                            Generate 60s Signed Playback Link
                          </Button>
                          {recordingError && (
                            <p className="text-xs text-red-600">{recordingError}</p>
                          )}
                          {audioUrl && (
                            <audio controls src={audioUrl} className="mt-2 w-full">
                              Your browser does not support audio playback.
                            </audio>
                          )}
                        </div>
                      )}
                    </div>
                  )}
                </div>

                {/* Auto-Filled Call Outcome & AI Transcript Side Panel */}
                {(callDetail.disposition || callDetail.is_ai_call) && (
                  <div className="space-y-2 rounded-xl border border-blue-200 bg-[var(--surface-subtle)] p-3.5 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-[var(--foreground)]">
                        Call Outcome Form
                      </span>
                      {callDetail.disposition?.is_ai_auto_filled && (
                        <Badge variant="info">Auto-filled by AI</Badge>
                      )}
                    </div>
                    {callDetail.disposition ? (
                      <div className="grid grid-cols-2 gap-2">
                        <div>
                          <span className="text-[var(--muted-foreground)]">Outcome:</span>
                          <div className="font-medium text-[var(--foreground)]">
                            {callDetail.disposition.disposition}
                          </div>
                        </div>
                        <div>
                          <span className="text-[var(--muted-foreground)]">Satisfaction:</span>
                          <div className="font-mono-telemetry font-medium text-[var(--foreground)]">
                            {callDetail.disposition.satisfaction_score !== null &&
                            callDetail.disposition.satisfaction_score !== undefined
                              ? `${callDetail.disposition.satisfaction_score} / 5`
                              : "—"}
                          </div>
                        </div>
                        {callDetail.disposition.followup_at && (
                          <div className="col-span-2">
                            <span className="text-[var(--muted-foreground)]">Callback Time: </span>
                            <span className="font-medium text-[var(--foreground)]">
                              {formatUtcToLocal(callDetail.disposition.followup_at)}
                            </span>
                          </div>
                        )}
                        {callDetail.disposition.summary && (
                          <div className="col-span-2">
                            <span className="text-[var(--muted-foreground)]">Summary: </span>
                            <span className="text-[var(--text-body)]">
                              {callDetail.disposition.summary}
                            </span>
                          </div>
                        )}
                        {callDetail.disposition.notes && (
                          <div className="col-span-2">
                            <span className="text-[var(--muted-foreground)]">Notes: </span>
                            <span className="text-[var(--text-body)]">
                              {callDetail.disposition.notes}
                            </span>
                          </div>
                        )}
                      </div>
                    ) : (
                      <p className="text-[var(--muted-foreground)]">Call outcome status: {callDetail.disposition_status}</p>
                    )}

                    {callDetail.ai_transcript && (
                      <div className="mt-2 rounded-lg border border-[var(--border)] bg-white p-2.5 text-[11px] leading-relaxed text-[var(--text-body)]">
                        <div className="mb-1 font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
                          AI Transcript
                        </div>
                        {callDetail.ai_transcript}
                      </div>
                    )}
                  </div>
                )}

                {/* Provider Events (Progressive Disclosure) */}
                <div className="rounded-xl border border-[var(--border)] p-3.5">
                  <button
                    type="button"
                    onClick={() => setShowProviderEvents((v) => !v)}
                    className="flex w-full items-center justify-between text-left text-xs font-semibold uppercase text-[var(--muted-foreground)]"
                  >
                    <span>Provider Events ({callDetail.events.length})</span>
                    {showProviderEvents ? (
                      <ChevronDown className="h-4 w-4 text-blue-700" />
                    ) : (
                      <ChevronRight className="h-4 w-4 text-blue-700" />
                    )}
                  </button>
                  {showProviderEvents && (
                    <div className="mt-2.5 space-y-2">
                      {callDetail.events.map((ev) => (
                        <div
                          key={ev.id}
                          className="flex items-center justify-between rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-3 py-2 text-xs"
                        >
                          <span className="font-mono-telemetry">{ev.event_type}</span>
                          <span className="text-[var(--muted-foreground)]">{formatUtcToLocal(ev.created_at)}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </>
            ) : (
              <div className="h-32 animate-pulse rounded-xl bg-[var(--surface-muted)]" />
            )}
          </CardContent>
        </Card>
        )}
      </div>
    </div>
  );
}
