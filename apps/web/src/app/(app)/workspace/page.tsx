"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bot,
  CheckCircle2,
  Clock,
  ExternalLink,
  Loader2,
  Lock,
  PhoneCall,
  PhoneIncoming,
  PhoneOff,
  PhoneOutgoing,
  Play,
  Radio,
  Volume2,
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch, ApiError, getApiRootOrigin } from "@/lib/api-client";
import { useLatestRealtimeEvent } from "@/components/layout/AppShell";
import type { AICallInitiateResponse, AIExtractedFields, CallRecord, Lead, PaginatedLeads } from "@/lib/types";
import { cn, formatDuration, formatUtcToLocal } from "@/lib/utils";
import { Badge, statusToBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/input";

const DISPOSITIONS = [
  { value: "Interested", label: "Interested" },
  { value: "Follow-up Required", label: "Trial booked" },
  { value: "Call Back Later", label: "Call back" },
  { value: "Not Interested", label: "Price concern" },
  { value: "Converted", label: "Joined" },
  { value: "Invalid Number", label: "Wrong number" },
] as const;

export default function CallingWorkspacePage() {
  const { user, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const [selectedLeadId, setSelectedLeadId] = useState<string | null>(null);
  const [activeCall, setActiveCall] = useState<CallRecord | null>(null);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);
  const [aiCallingLeadId, setAiCallingLeadId] = useState<string | null>(null);
  const [aiAutoFilled, setAiAutoFilled] = useState(false);
  const [aiAudioUrl, setAiAudioUrl] = useState<string | null>(null);
  const [aiRecordingError, setAiRecordingError] = useState<string | null>(null);

  // Disposition form state
  const [disposition, setDisposition] = useState<string>("Interested");
  const [satisfactionScore, setSatisfactionScore] = useState<number>(5);
  const [dispSummary, setDispSummary] = useState("");
  const [dispNotes, setDispNotes] = useState("");
  const [scheduleFollowUp, setScheduleFollowUp] = useState(true);
  const [followUpTitle, setFollowUpTitle] = useState("Follow-up on proposal");
  const [followUpDue, setFollowUpDue] = useState(() => {
    const d = new Date(Date.now() + 24 * 60 * 60 * 1000);
    return d.toISOString().slice(0, 16);
  });

  const canPlayRecordings =
    Boolean(user) &&
    (user?.role === "super_admin" || user?.role === "branch_admin") &&
    Boolean(user?.recording_access_authorized) &&
    hasPermission("recordings:read");

  const applyAiExtractedFields = (extracted?: AIExtractedFields | null, leadGoal?: string | null) => {
    if (!extracted) return;
    if (extracted.suggested_disposition) {
      setDisposition(extracted.suggested_disposition);
    }
    if (typeof extracted.interest_level === "number") {
      setSatisfactionScore(extracted.interest_level);
    }
    if (extracted.goal_confirmed) {
      setDispSummary(`Confirmed goal: ${extracted.goal_confirmed}`);
    } else if (leadGoal) {
      setDispSummary(`Confirmed goal: ${leadGoal}`);
    }
    if (extracted.notes) {
      setDispNotes(extracted.notes);
    }
    if (extracted.preferred_callback_time) {
      setScheduleFollowUp(true);
      setFollowUpTitle(`AI Callback — ${extracted.goal_confirmed || leadGoal || "Fitness enquiry"}`);
      const parsed = new Date(extracted.preferred_callback_time);
      if (!Number.isNaN(parsed.getTime())) {
        setFollowUpDue(parsed.toISOString().slice(0, 16));
      }
    }
  };

  const { data: leadsPage, isLoading } = useQuery({
    queryKey: ["leads", "workspace"],
    queryFn: () => apiFetch<PaginatedLeads>("/leads?page=1&page_size=50"),
    enabled: Boolean(user),
  });

  const { data: recentCalls } = useQuery({
    queryKey: ["calls", "workspace"],
    queryFn: () => apiFetch<{ items: CallRecord[] }>("/calls?page=1&page_size=10"),
    enabled: Boolean(user),
  });

  const latestEvent = useLatestRealtimeEvent();

  useEffect(() => {
    if (typeof window === "undefined" || !user) return;
    const callId = new URLSearchParams(window.location.search).get("callId");
    if (!callId) return;
    apiFetch<CallRecord>(`/calls/${callId}`)
      .then((fresh) => {
        setActiveCall(fresh);
        if (fresh.lead_id) setSelectedLeadId(fresh.lead_id);
        if (fresh.is_ai_call) {
          setAiAutoFilled(true);
          applyAiExtractedFields(fresh.ai_extracted_json);
        }
      })
      .catch(() => {});
  }, [user]);

  useEffect(() => {
    if (!latestEvent) return;
    if (latestEvent.event_type === "call.ai_completed" && latestEvent.payload?.call_id) {
      const cid = String(latestEvent.payload.call_id);
      const payloadExtracted = latestEvent.payload.extracted as AIExtractedFields | undefined;
      apiFetch<CallRecord>(`/calls/${cid}`)
        .then((fresh) => {
          setActiveCall(fresh);
          if (fresh.lead_id) setSelectedLeadId(fresh.lead_id);
          setAiAutoFilled(true);
          setAiAudioUrl(null);
          setAiRecordingError(null);
          applyAiExtractedFields(payloadExtracted || fresh.ai_extracted_json);
          setInfoMsg("AI call completed — review and confirm the auto-filled disposition below.");
          queryClient.invalidateQueries({ queryKey: ["leads"] });
          queryClient.invalidateQueries({ queryKey: ["calls"] });
        })
        .catch(() => {});
      return;
    }
    if (latestEvent.event_type.startsWith("call.") && latestEvent.payload?.call_id) {
      const cid = String(latestEvent.payload.call_id);
      const pendingDisp =
        activeCall?.status === "completed" && activeCall?.disposition_status === "pending";
      if (activeCall?.id === cid || (!pendingDisp && latestEvent.event_type === "call.ringing")) {
        apiFetch<CallRecord>(`/calls/${cid}`)
          .then((fresh) => setActiveCall(fresh))
          .catch(() => {});
      }
    }
  }, [latestEvent, activeCall?.id, activeCall?.status, activeCall?.disposition_status, queryClient]);

  // Live timer while call is connected
  useEffect(() => {
    if (!activeCall || activeCall.status !== "connected") {
      return;
    }
    const timer = setInterval(() => {
      setElapsedSec((prev) => prev + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, [activeCall?.id, activeCall?.status]);

  const leads = leadsPage?.items || [];
  const selectedLead: Lead | undefined =
    leads.find((l) => l.id === selectedLeadId) || leads[0];
  const hasPendingDisposition =
    (activeCall?.status === "completed" && activeCall?.disposition_status === "pending") ||
    (recentCalls?.items || []).some(
      (c) => c.status === "completed" && c.disposition_status === "pending"
    );

  const isLeadEligibleForAiCall = (lead: Lead) => {
    if (hasPendingDisposition) return false;
    if (!lead.last_contacted_at) return true;
    const elapsedMs = Date.now() - new Date(lead.last_contacted_at).getTime();
    return Number.isNaN(elapsedMs) || elapsedMs > 24 * 60 * 60 * 1000;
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
      setAiAudioUrl(null);
      setInfoMsg(`Bridging your endpoint (${call.from_e164}) to ${call.to_e164} via ${call.caller_id_e164}`);
      setElapsedSec(0);
      setActiveCall(call);
      queryClient.invalidateQueries({ queryKey: ["calls"] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to initiate call");
    },
  });

  const aiCallMutation = useMutation({
    mutationFn: async (lead: Lead) => {
      setAiCallingLeadId(lead.id);
      setSelectedLeadId(lead.id);
      setErrorMsg(null);
      return apiFetch<AICallInitiateResponse>(`/leads/${lead.id}/ai-call`, {
        method: "POST",
      });
    },
    onSuccess: async (res, lead) => {
      setAiCallingLeadId(null);
      setAiAudioUrl(null);
      setAiRecordingError(null);
      try {
        const fresh = await apiFetch<CallRecord>(`/calls/${res.call_id}`);
        setActiveCall(fresh);
        if (res.call_status === "completed" || fresh.status === "completed") {
          setAiAutoFilled(true);
          applyAiExtractedFields(res.extracted || fresh.ai_extracted_json, lead.goal);
          setInfoMsg(
            res.message || "AI call completed — review and confirm the auto-filled disposition below."
          );
        } else {
          setInfoMsg(`AI Voice call initiated (${res.provider}). Waiting for completion...`);
        }
      } catch {
        setInfoMsg(`AI call initiated (${res.call_id}).`);
      }
      queryClient.invalidateQueries({ queryKey: ["leads"] });
      queryClient.invalidateQueries({ queryKey: ["calls"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
      queryClient.invalidateQueries({ queryKey: ["followups"] });
    },
    onError: (err) => {
      setAiCallingLeadId(null);
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to initiate AI call");
    },
  });

  const handleLoadAiRecording = async (callId: string) => {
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

  const simulateEventMutation = useMutation({
    mutationFn: ({ callId, status, duration }: { callId: string; status: string; duration: number }) =>
      apiFetch<CallRecord>(`/calls/${callId}/simulate-event`, {
        method: "POST",
        body: JSON.stringify({ status, duration_seconds: duration }),
      }),
    onSuccess: (call) => {
      setErrorMsg(null);
      setActiveCall(call);
      if (call.status === "connected") {
        setInfoMsg("Call connected. Timer active.");
      } else if (call.status === "completed") {
        setInfoMsg("Call disconnected. Mandatory disposition required below.");
      } else {
        setInfoMsg(`Call ended with status: ${call.status}`);
      }
      queryClient.invalidateQueries({ queryKey: ["calls"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to update call state");
    },
  });

  const simulateIncomingMutation = useMutation({
    mutationFn: (callerPhone: string) =>
      apiFetch<CallRecord>("/telephony/webhooks/simulator/incoming", {
        method: "POST",
        body: JSON.stringify({ caller_phone: callerPhone }),
      }),
    onSuccess: (call) => {
      setErrorMsg(null);
      setInfoMsg(`Incoming call from ${call.from_e164} routed to your extension.`);
      setElapsedSec(0);
      setActiveCall(call);
      queryClient.invalidateQueries({ queryKey: ["calls"] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to simulate incoming call");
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
          summary: dispSummary || dispNotes || null,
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
    onSuccess: (updated) => {
      setErrorMsg(null);
      setInfoMsg(`Disposition "${disposition}" saved and CRM timeline updated.`);
      setActiveCall(updated);
      setAiAutoFilled(false);
      setDispSummary("");
      setDispNotes("");
      queryClient.invalidateQueries({ queryKey: ["leads"] });
      queryClient.invalidateQueries({ queryKey: ["calls"] });
      queryClient.invalidateQueries({ queryKey: ["followups"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to save disposition");
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-[var(--foreground)] sm:text-2xl">
            Fitness Consultant Calling Desk
          </h1>
          <p className="text-xs text-[var(--muted-foreground)] sm:text-sm">
            Phone-bridge workflow • Extension{" "}
            <span className="font-mono-telemetry font-semibold text-[var(--text-body)]">
              {user?.extension || "Not Assigned"}
            </span>{" "}
            ({user?.phone_e164 || "No endpoint"})
          </p>
        </div>

        {process.env.NEXT_PUBLIC_ENABLE_PRACTICE_CONTROLS === "true" && (
          <Button
            variant="outline"
            size="sm"
            onClick={() =>
              simulateIncomingMutation.mutate(selectedLead?.customer_phone_e164 || "+919000199887")
            }
            disabled={simulateIncomingMutation.isPending}
          >
            <PhoneIncoming className="h-3.5 w-3.5 text-red-600" />
            Test Incoming Call
          </Button>
        )}
      </div>

      {errorMsg && (
        <div role="alert" className="rounded-lg bg-rose-600 px-4 py-2.5 text-xs font-medium text-white shadow-sm">
          {errorMsg}
        </div>
      )}
      {infoMsg && (
        <div className="rounded-lg bg-blue-600 px-4 py-2.5 text-xs font-medium text-white shadow-sm">
          {infoMsg}
        </div>
      )}

      {/* Desk KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Card className="border-blue-700 bg-blue-700 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="text-blue-100/90">Assigned Lead Queue</CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {leads.length}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-blue-100/90">Active leads in workspace</CardContent>
        </Card>
        <Card className="border-blue-600 bg-blue-600 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="text-blue-100/90">AI Call Eligible</CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {leads.filter((l) => isLeadEligibleForAiCall(l)).length}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-blue-100/90">Ready for AI qualification</CardContent>
        </Card>
        <Card
          className={
            hasPendingDisposition
              ? "border-amber-500 bg-amber-500 text-white"
              : "border-emerald-600 bg-emerald-600 text-white"
          }
        >
          <CardHeader className="pb-1">
            <CardDescription className={hasPendingDisposition ? "text-amber-50" : "text-emerald-100"}>
              Dialer Lock State
            </CardDescription>
            <CardTitle className="text-xl font-bold text-white">
              {hasPendingDisposition ? "Disposition Pending" : "Ready to Dial"}
            </CardTitle>
          </CardHeader>
          <CardContent className={hasPendingDisposition ? "text-xs text-amber-50" : "text-xs text-emerald-100"}>
            {hasPendingDisposition
              ? "Save previous call outcome first"
              : "No pending disposition lock"}
          </CardContent>
        </Card>
      </div>

      {/* Active Call Banner & Mandatory Disposition */}
      {activeCall && (
        <Card>
          <CardHeader className="pb-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Radio className="h-4 w-4 text-blue-700" />
                <CardTitle className="text-base">
                  {activeCall.direction === "incoming" ? "Incoming" : "Outgoing"} Call •{" "}
                  <span className="font-mono-telemetry">{activeCall.to_e164}</span>
                </CardTitle>
                <Badge variant={statusToBadgeVariant(activeCall.status)} data-testid="active-call-status">
                  {activeCall.status}
                </Badge>
              </div>
              <div className="font-mono-telemetry flex items-center gap-1.5 text-sm font-semibold text-[var(--foreground)]">
                <Clock className="h-4 w-4 text-[var(--muted-foreground)]" />
                {formatDuration(
                  activeCall.status === "completed" ? activeCall.duration_seconds : elapsedSec
                )}
              </div>
            </div>
            <CardDescription>
              Central Caller ID: <span className="font-mono-telemetry">{activeCall.caller_id_e164}</span> •
              Provider: {activeCall.provider.toUpperCase()}
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-4">
            {/* Practice Call Controls */}
            {process.env.NEXT_PUBLIC_ENABLE_PRACTICE_CONTROLS === "true" &&
              activeCall.provider === "simulator" &&
              ["queued", "ringing", "connected"].includes(activeCall.status) && (
                <div className="flex flex-wrap gap-2 rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5">
                  <span className="w-full text-[11px] font-medium uppercase tracking-wide text-[var(--muted-foreground)]">
                    Practice Call Controls
                  </span>
                  {activeCall.status === "ringing" && (
                    <Button
                      size="sm"
                      variant="success"
                      onClick={() =>
                        simulateEventMutation.mutate({
                          callId: activeCall.id,
                          status: "connected",
                          duration: 0,
                        })
                      }
                    >
                      Mark Answered
                    </Button>
                  )}
                  <Button
                    size="sm"
                    variant="default"
                    onClick={() =>
                      simulateEventMutation.mutate({
                        callId: activeCall.id,
                        status: "completed",
                        duration: Math.max(35, elapsedSec || 35),
                      })
                    }
                  >
                    <PhoneOff className="h-3.5 w-3.5" />
                    End Call (Completed)
                  </Button>
                  {activeCall.status === "ringing" && (
                    <>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() =>
                          simulateEventMutation.mutate({
                            callId: activeCall.id,
                            status: "busy",
                            duration: 0,
                          })
                        }
                      >
                        Busy
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() =>
                          simulateEventMutation.mutate({
                            callId: activeCall.id,
                            status: "no_answer",
                            duration: 0,
                          })
                        }
                      >
                        No Answer
                      </Button>
                    </>
                  )}
                </div>
              )}

            {/* Failed / Busy / No Answer Retry */}
            {["busy", "no_answer", "failed", "missed"].includes(activeCall.status) &&
              selectedLead && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                  <span>
                    Call ended as <strong>{activeCall.status}</strong> (not counted as a connected conversation).
                  </span>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => initiateMutation.mutate(selectedLead.id)}
                  >
                    Retry Call
                  </Button>
                </div>
              )}

            {/* Mandatory / AI Auto-Filled Post-Call Disposition Form */}
            {activeCall.status === "completed" &&
              (activeCall.disposition_status === "pending" ||
                (activeCall.is_ai_call && aiAutoFilled)) && (
              <div
                data-testid="disposition-panel"
                className="space-y-4 rounded-xl border border-blue-200 bg-[var(--surface-subtle)] p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-[var(--foreground)]">
                    {activeCall.is_ai_call
                      ? "AI Post-Call Disposition"
                      : "Mandatory Post-Call Disposition"}
                  </h3>
                  <div className="flex flex-wrap items-center gap-2">
                    {activeCall.is_ai_call && (
                      <Badge variant="info" data-testid="ai-autofill-badge">
                        Auto-filled by AI — review and confirm
                      </Badge>
                    )}
                    {!activeCall.is_ai_call && (
                      <Badge variant="warning">Required before finishing</Badge>
                    )}
                  </div>
                </div>

                {activeCall.is_ai_call && (
                  <div className="rounded-xl border border-[var(--border)] bg-white p-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="flex items-center gap-1.5 font-medium text-[var(--foreground)]">
                        <Volume2 className="h-3.5 w-3.5 text-blue-700" />
                        {canPlayRecordings
                          ? "Call Recording"
                          : activeCall.recording_available
                          ? "Recording saved"
                          : "Recording status: pending"}
                      </span>
                      {canPlayRecordings && activeCall.recording_available ? (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={() => handleLoadAiRecording(activeCall.id)}
                        >
                          <Play className="h-3.5 w-3.5" />
                          Play Recording
                        </Button>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-[11px] text-[var(--muted-foreground)]">
                          <Lock className="h-3 w-3" />
                          Admin access only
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
                )}

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <label htmlFor="disposition-select" className="text-xs font-medium text-[var(--text-body)]">
                      Call Disposition
                    </label>
                    <Select
                      id="disposition-select"
                      value={disposition}
                      onChange={(e) => setDisposition(e.target.value)}
                    >
                      {DISPOSITIONS.map((d) => (
                        <option key={d.value} value={d.value}>
                          {d.label}
                        </option>
                      ))}
                    </Select>
                  </div>

                  <div className="space-y-1.5">
                    <label className="text-xs font-medium text-[var(--text-body)]">
                      Customer Satisfaction Score (1–5)
                    </label>
                    <div className="flex gap-1.5" role="group" aria-label="Satisfaction Score">
                      {[1, 2, 3, 4, 5].map((score) => (
                        <button
                          key={score}
                          type="button"
                          onClick={() => setSatisfactionScore(score)}
                          className={cn(
                            "h-9 w-9 rounded-xl border text-xs font-bold transition",
                            satisfactionScore === score
                              ? "border-blue-600 bg-blue-600 text-white"
                              : "border-[var(--border)] bg-white text-[var(--text-body)] hover:bg-[var(--surface-subtle)]"
                          )}
                        >
                          {score}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <label htmlFor="disp-summary" className="text-xs font-medium text-[var(--text-body)]">
                      Call Summary
                    </label>
                    <Textarea
                      id="disp-summary"
                      placeholder="Concise summary of fitness goal, trial preference, or objection..."
                      value={dispSummary}
                      onChange={(e) => setDispSummary(e.target.value)}
                      className="min-h-[40px]"
                    />
                  </div>

                  <div className="space-y-1.5">
                    <label htmlFor="disp-notes" className="text-xs font-medium text-[var(--text-body)]">
                      Additional Notes
                    </label>
                    <Textarea
                      id="disp-notes"
                      placeholder="Optional internal notes..."
                      value={dispNotes}
                      onChange={(e) => setDispNotes(e.target.value)}
                      className="min-h-[40px]"
                    />
                  </div>
                </div>

                <div className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--card)] p-3.5">
                  <label className="flex items-center gap-2 text-xs font-medium text-[var(--foreground)]">
                    <input
                      type="checkbox"
                      checked={scheduleFollowUp}
                      onChange={(e) => setScheduleFollowUp(e.target.checked)}
                      className="h-4 w-4 rounded border-[var(--border-input)] text-blue-700"
                    />
                    Schedule follow-up reminder
                  </label>

                  {scheduleFollowUp && (
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <div className="space-y-1">
                        <label htmlFor="fu-title" className="text-xs font-medium text-[var(--text-body)]">
                          Follow-up Title
                        </label>
                        <Input
                          id="fu-title"
                          value={followUpTitle}
                          onChange={(e) => setFollowUpTitle(e.target.value)}
                        />
                      </div>
                      <div className="space-y-1">
                        <label htmlFor="fu-due" className="text-xs font-medium text-[var(--text-body)]">
                          Due Date & Time
                        </label>
                        <Input
                          id="fu-due"
                          type="datetime-local"
                          value={followUpDue}
                          onChange={(e) => setFollowUpDue(e.target.value)}
                        />
                      </div>
                    </div>
                  )}
                </div>

                <Button
                  onClick={() => dispositionMutation.mutate()}
                  disabled={dispositionMutation.isPending}
                  className="w-full sm:w-auto"
                >
                  <CheckCircle2 className="h-4 w-4" />
                  {dispositionMutation.isPending ? "Saving..." : "Save Disposition & Update CRM"}
                </Button>
              </div>
            )}

            {activeCall.disposition && (
              <div className="rounded-lg bg-green-600 px-3 py-2 text-xs font-medium text-white shadow-sm">
                Saved disposition: <strong>{activeCall.disposition.disposition}</strong>
                {activeCall.disposition.notes ? ` — ${activeCall.disposition.notes}` : ""}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Split Workspace: Assigned Lead Queue + Selected Customer Focus */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Assigned Lead Queue</CardTitle>
            <CardDescription>
              Tap a lead to inspect details and initiate an authorized bridge call
            </CardDescription>
          </CardHeader>
          <CardContent className="max-h-[480px] space-y-2 overflow-y-auto">
            {isLoading ? (
              <div className="space-y-2">
                {[1, 2, 3].map((i) => (
                  <div key={i} className="h-16 animate-pulse rounded-xl bg-[var(--surface-muted)]" />
                ))}
              </div>
            ) : leads.length === 0 ? (
              <p className="py-6 text-center text-xs text-[var(--muted-foreground)]">
                No leads currently assigned to your queue.
              </p>
            ) : (
              leads.map((lead) => {
                const isSelected = selectedLead?.id === lead.id;
                const eligibleForAi = isLeadEligibleForAiCall(lead);
                const isAiCallingThisLead = aiCallMutation.isPending && aiCallingLeadId === lead.id;
                return (
                  <div
                    key={lead.id}
                    className={cn(
                      "w-full rounded-xl border p-3.5 transition",
                      isSelected
                        ? "border-blue-600 bg-[var(--surface-muted)] ring-1 ring-blue-600"
                        : "border-[var(--border)] bg-[var(--surface-subtle)] hover:bg-[var(--surface-muted)]"
                    )}
                  >
                    <button
                      type="button"
                      onClick={() => setSelectedLeadId(lead.id)}
                      className="w-full text-left"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-semibold text-[var(--foreground)]">
                          {lead.customer_name}
                        </span>
                        <Badge variant={statusToBadgeVariant(lead.status)}>{lead.status}</Badge>
                      </div>
                      <div className="mt-1 flex items-center justify-between text-xs text-[var(--muted-foreground)]">
                        <span className="font-mono-telemetry">{lead.customer_phone_e164}</span>
                        <span className="uppercase">{lead.priority}</span>
                      </div>
                    </button>
                    {eligibleForAi && (
                      <div className="mt-2 flex justify-end border-t border-[var(--border-subtle)] pt-2">
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={aiCallMutation.isPending}
                          onClick={() => aiCallMutation.mutate(lead)}
                        >
                          {isAiCallingThisLead ? (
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
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </CardContent>
        </Card>

        <div className="space-y-5 lg:col-span-7">
          {selectedLead ? (
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <CardTitle className="text-lg">{selectedLead.customer_name}</CardTitle>
                    <CardDescription>
                      {selectedLead.customer_company || "Individual Prospect"} •{" "}
                      {selectedLead.customer_city || selectedLead.branch_name || "Branch Lead"}
                    </CardDescription>
                  </div>
                  <Button asChild variant="outline" size="sm">
                    <Link href={`/customers/${selectedLead.customer_id}`}>
                      Timeline
                      <ExternalLink className="h-3.5 w-3.5" />
                    </Link>
                  </Button>
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] p-3.5">
                    <div className="text-[11px] uppercase text-[var(--muted-foreground)]">Customer Phone</div>
                    <div className="font-mono-telemetry mt-0.5 text-base font-semibold text-[var(--foreground)]">
                      {selectedLead.customer_phone_e164}
                    </div>
                  </div>
                  <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] p-3.5">
                    <div className="text-[11px] uppercase text-[var(--muted-foreground)]">Lead Status & Source</div>
                    <div className="mt-1 flex items-center gap-2">
                      <Badge variant={statusToBadgeVariant(selectedLead.status)}>
                        {selectedLead.status}
                      </Badge>
                      <span className="text-xs text-[var(--text-body)]">{selectedLead.source}</span>
                    </div>
                  </div>
                </div>

                {selectedLead.notes && (
                  <div className="rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5 text-xs text-[var(--text-body)]">
                    {selectedLead.notes}
                  </div>
                )}

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Button
                    size="lg"
                    className="w-full"
                    onClick={() => initiateMutation.mutate(selectedLead.id)}
                    disabled={
                      initiateMutation.isPending ||
                      aiCallMutation.isPending ||
                      hasPendingDisposition
                    }
                  >
                    <PhoneOutgoing className="h-4 w-4" />
                    {initiateMutation.isPending ? "Initiating Bridge..." : "Start Call"}
                  </Button>
                  <Button
                    type="button"
                    size="lg"
                    variant="outline"
                    className="w-full"
                    onClick={() => aiCallMutation.mutate(selectedLead)}
                    disabled={
                      aiCallMutation.isPending ||
                      !isLeadEligibleForAiCall(selectedLead)
                    }
                    title={
                      isLeadEligibleForAiCall(selectedLead)
                        ? "Place outbound AI qualification call"
                        : "Unavailable: called within 24h or disposition pending"
                    }
                  >
                    {aiCallMutation.isPending && aiCallingLeadId === selectedLead.id ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        AI is calling...
                      </>
                    ) : (
                      <>
                        <Bot className="h-4 w-4 text-blue-700" />
                        {isLeadEligibleForAiCall(selectedLead) ? "AI Call" : "AI Call (24h Cooldown)"}
                      </>
                    )}
                  </Button>
                </div>
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardContent className="py-10 text-center text-sm text-[var(--muted-foreground)]">
                Select a lead from your queue to start calling.
              </CardContent>
            </Card>
          )}

          {/* Personal Recent Calls */}
          <Card>
            <CardHeader>
              <CardTitle>Recent Calls</CardTitle>
              <CardDescription>Recordings are restricted to authorized administrators</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              {(recentCalls?.items || []).slice(0, 5).map((c) => (
                <div
                  key={c.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-3.5 py-2.5 text-xs"
                >
                  <div>
                    <span className="font-medium text-[var(--foreground)]">
                      {c.customer_name || c.to_e164}
                    </span>
                    <span className="ml-2 text-[var(--muted-foreground)]">{formatUtcToLocal(c.created_at)}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    {c.is_ai_call && <Badge variant="info">AI</Badge>}
                    <Badge variant={statusToBadgeVariant(c.status)}>{c.status}</Badge>
                    {c.disposition && (
                      <Badge variant="info">{c.disposition.disposition}</Badge>
                    )}
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
