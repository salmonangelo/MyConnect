"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PhoneCall, PhoneForwarded, RefreshCw, Sparkles } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch, ApiError } from "@/lib/api-client";
import type {
  AIAgentConfigSummary,
  AIMessageSummary,
  AISessionDetail,
  Lead,
  PaginatedLeads,
} from "@/lib/types";
import { Badge, statusToBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";

interface ExotelCallInitResponse {
  session: AISessionDetail;
  exotel_call_sid: string;
  exotel_status: string;
  from_number: string;
  to_number: string;
  caller_id: string;
}

const POLL_INTERVAL_MS = 2_500;
const MAX_POLL_ATTEMPTS = 48;
const CLOSED_LEAD_STATUSES = new Set(["Joined", "Lost", "Not interested"]);

function maskPhoneNumber(phone: string | undefined | null): string {
  const cleaned = (phone || "").trim();
  if (!cleaned) return "Unavailable";
  if (cleaned.length <= 4) return "••••";
  if (cleaned.length <= 7) {
    return `${cleaned.slice(0, 2)}${"•".repeat(cleaned.length - 4)}${cleaned.slice(-2)}`;
  }
  return `${cleaned.slice(0, 3)}${"•".repeat(cleaned.length - 7)}${cleaned.slice(-4)}`;
}

function isTerminalSessionStatus(status: string | undefined | null): boolean {
  return (
    status === "completed" ||
    status === "handed_over" ||
    status === "opted_out" ||
    status === "failed"
  );
}

function describeLeadEligibility(lead: Lead): {
  eligible: boolean;
  label: string;
  variant: "success" | "warning" | "danger";
} {
  if (lead.do_not_call) {
    return { eligible: false, label: "DNC Blocked", variant: "danger" };
  }
  if (!lead.consent_given) {
    return { eligible: false, label: "No Consent", variant: "warning" };
  }
  return { eligible: true, label: "Eligible", variant: "success" };
}

function sanitizeErrorMessage(err: unknown, fallback: string): string {
  const raw = err instanceof ApiError ? err.message : fallback;
  const cleaned = raw.replace(/\s+/g, " ").trim();
  return cleaned.length > 220 ? `${cleaned.slice(0, 217)}...` : cleaned || fallback;
}

export function ExotelVoiceConsole({ embedded = false }: { embedded?: boolean }) {
  const { user, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const [selectedLeadId, setSelectedLeadId] = useState<string>("");
  const [exotelCallResult, setExotelCallResult] = useState<ExotelCallInitResponse | null>(null);
  const [activeSession, setActiveSession] = useState<AISessionDetail | null>(null);
  const [messages, setMessages] = useState<AIMessageSummary[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);
  const [isPolling, setIsPolling] = useState(false);
  const [pollTimedOut, setPollTimedOut] = useState(false);

  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const canReadConfig = hasPermission("ai:config_read");
  const canTakeover = hasPermission("ai:takeover");
  const canRunAI = hasPermission("ai:sessions_run");
  const canReadAI = hasPermission("ai:sessions_read");

  const { data: leadsPage } = useQuery({
    queryKey: ["leads", "exotel-gemini-voice"],
    queryFn: () => apiFetch<PaginatedLeads>("/leads?page=1&page_size=50"),
    enabled: Boolean(user),
  });

  useQuery({
    queryKey: ["ai", "config"],
    queryFn: () => apiFetch<AIAgentConfigSummary>("/ai/config"),
    enabled: Boolean(user && canReadConfig),
  });

  const leads = leadsPage?.items || [];
  const defaultEligibleLeadId =
    leads.find((l) => l.consent_given && !l.do_not_call && !CLOSED_LEAD_STATUSES.has(l.status))?.id ||
    leads.find((l) => l.consent_given && !l.do_not_call)?.id ||
    leads[0]?.id ||
    "";
  const effectiveLeadId = selectedLeadId || defaultEligibleLeadId;
  const selectedLead: Lead | undefined = leads.find((l) => l.id === effectiveLeadId);
  const selectedEligibility = selectedLead ? describeLeadEligibility(selectedLead) : null;

  const refreshSessionState = useCallback(
    async (sessionId: string, signal?: AbortSignal) => {
      if (!canReadAI) return null;
      const [detail, msgs] = await Promise.all([
        apiFetch<AISessionDetail>(`/ai/sessions/${sessionId}`, { signal }),
        apiFetch<AIMessageSummary[]>(`/ai/sessions/${sessionId}/messages`, { signal }),
      ]);
      if (!mountedRef.current || signal?.aborted) return detail;
      setActiveSession(detail);
      setMessages(msgs);
      return detail;
    },
    [canReadAI]
  );

  const exotelCallMutation = useMutation({
    mutationFn: (leadId: string) =>
      apiFetch<ExotelCallInitResponse>("/ai/voice/exotel/calls", {
        method: "POST",
        body: JSON.stringify({ lead_id: leadId }),
      }),
    onSuccess: (res) => {
      setErrorMsg(null);
      setPollTimedOut(false);
      setExotelCallResult(res);
      setActiveSession(res.session);
      setMessages(res.session.messages || []);
      if (canReadAI) {
        setIsPolling(true);
      }
      setStatusNotice(
        `Exotel + Gemini Live call initiated (${res.exotel_call_sid} • ${res.exotel_status}) via ${res.caller_id}.`
      );
    },
    onError: (err) => {
      setIsPolling(false);
      setErrorMsg(sanitizeErrorMessage(err, "Failed to initiate Exotel + Gemini Live call"));
    },
  });

  const takeoverMutation = useMutation({
    mutationFn: (sessionId: string) =>
      apiFetch<AISessionDetail>(`/ai/sessions/${sessionId}/takeover`, {
        method: "POST",
        body: JSON.stringify({ reason: "Human consultant takeover from Exotel AI console" }),
      }),
    onSuccess: (detail) => {
      setActiveSession(detail);
      setMessages(detail.messages || []);
      setIsPolling(false);
      setStatusNotice("Session handed over to human consultant.");
      queryClient.invalidateQueries({ queryKey: ["leads"] });
    },
    onError: (err) =>
      setErrorMsg(sanitizeErrorMessage(err, "Failed to hand over session to consultant")),
  });

  const handleManualRefresh = async () => {
    if (!activeSession?.id || !canReadAI) return;
    try {
      const updated = await refreshSessionState(activeSession.id);
      if (updated && isTerminalSessionStatus(updated.status)) {
        setIsPolling(false);
        setPollTimedOut(false);
        setStatusNotice(`Exotel call reached status: ${updated.status}.`);
      }
    } catch (err) {
      setErrorMsg(sanitizeErrorMessage(err, "Failed to refresh call session"));
    }
  };

  useEffect(() => {
    const sessionId = activeSession?.id;
    const shouldPoll =
      Boolean(sessionId) &&
      canReadAI &&
      isPolling &&
      !isTerminalSessionStatus(activeSession?.status);
    if (!shouldPoll || !sessionId) return;

    let cancelled = false;
    let attempts = 0;
    let timerId: ReturnType<typeof setTimeout> | null = null;
    const controller = new AbortController();

    const runPoll = async () => {
      if (cancelled || !mountedRef.current) return;
      attempts += 1;
      try {
        const updated = await refreshSessionState(sessionId, controller.signal);
        if (cancelled || !mountedRef.current || !updated) return;
        if (isTerminalSessionStatus(updated.status)) {
          setIsPolling(false);
          setPollTimedOut(false);
          setStatusNotice(`Exotel + Gemini Live call finished (${updated.status}).`);
          queryClient.invalidateQueries({ queryKey: ["leads"] });
          return;
        }
      } catch (err) {
        if (cancelled || controller.signal.aborted || !mountedRef.current) return;
        setIsPolling(false);
        setErrorMsg(sanitizeErrorMessage(err, "Stopped polling after session fetch error"));
        return;
      }

      if (attempts >= MAX_POLL_ATTEMPTS) {
        if (!cancelled && mountedRef.current) {
          setIsPolling(false);
          setPollTimedOut(true);
          setStatusNotice("Polling paused. Click Refresh Status to check for updates.");
        }
        return;
      }

      timerId = setTimeout(runPoll, POLL_INTERVAL_MS);
    };

    timerId = setTimeout(runPoll, POLL_INTERVAL_MS);
    return () => {
      cancelled = true;
      if (timerId !== null) clearTimeout(timerId);
      controller.abort();
    };
  }, [activeSession?.id, activeSession?.status, canReadAI, isPolling, refreshSessionState, queryClient]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        {embedded ? (
          <div>
            <h2 className="flex items-center gap-2 text-lg font-bold tracking-tight text-slate-900">
              <Sparkles className="h-4 w-4 text-blue-600" />
              Exotel + Gemini Live AI Voice
            </h2>
            <p className="text-xs text-slate-600">
              Live Chennai Tamil &amp; English PSTN voice agent powered by Exotel Voicebot + Gemini 4 Live.
            </p>
          </div>
        ) : (
          <div>
            <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight text-slate-900">
              <Sparkles className="h-5 w-5 text-blue-600" />
              Exotel + Gemini Live AI Voice
            </h1>
            <p className="text-sm text-slate-600">
              Live Chennai Tamil &amp; English PSTN voice agent powered by Exotel Voicebot + Gemini 4 Live.
            </p>
          </div>
        )}
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="success">Inbound Number: 04446311143</Badge>
          {activeSession && (
            <Badge variant={statusToBadgeVariant(activeSession.status)}>
              Session: {activeSession.status}
            </Badge>
          )}
        </div>
      </div>

      {errorMsg && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {errorMsg}
        </div>
      )}
      {statusNotice && !errorMsg && (
        <div className="rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-800">
          {statusNotice}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <PhoneCall className="h-4 w-4 text-blue-600" />
              Outbound Exotel Call Controls
            </CardTitle>
            <CardDescription>
              Select a consented lead to place a live Exotel + Gemini Live voice call.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-1.5">
              <label htmlFor="exotel-lead-select" className="text-xs font-medium uppercase text-slate-500">
                Eligible Lead
              </label>
              <Select
                id="exotel-lead-select"
                aria-label="Exotel Lead"
                value={effectiveLeadId}
                onChange={(e) => setSelectedLeadId(e.target.value)}
                disabled={exotelCallMutation.isPending || isPolling}
              >
                {leads.length === 0 ? (
                  <option value="">No leads found</option>
                ) : (
                  leads.map((lead) => (
                    <option key={lead.id} value={lead.id}>
                      {lead.customer_name} ({lead.status}) {lead.do_not_call ? "[DNC]" : lead.consent_given ? "" : "[No Consent]"}
                    </option>
                  ))
                )}
              </Select>
            </div>

            {selectedLead && (
              <div className="space-y-1.5 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-900">{selectedLead.customer_name}</span>
                  <Badge variant={statusToBadgeVariant(selectedLead.status)}>{selectedLead.status}</Badge>
                </div>
                <div>Phone: {maskPhoneNumber(selectedLead.customer_phone_e164)}</div>
                <div>
                  Goal: {selectedLead.goal || "Not captured"} · Branch:{" "}
                  {selectedLead.branch_name || selectedLead.branch_id}
                </div>
                {selectedEligibility && (
                  <Badge variant={selectedEligibility.variant}>
                    Eligibility: {selectedEligibility.label}
                  </Badge>
                )}
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              {canRunAI && (
                <Button
                  type="button"
                  onClick={() => effectiveLeadId && exotelCallMutation.mutate(effectiveLeadId)}
                  disabled={
                    !effectiveLeadId ||
                    Boolean(selectedEligibility && !selectedEligibility.eligible) ||
                    exotelCallMutation.isPending ||
                    activeSession?.status === "active"
                  }
                >
                  <PhoneCall className="mr-1.5 h-4 w-4" />
                  {exotelCallMutation.isPending ? "Calling via Exotel..." : "Call via Exotel + Gemini"}
                </Button>
              )}

              {activeSession && canReadAI && (
                <Button type="button" variant="outline" onClick={handleManualRefresh}>
                  <RefreshCw className={`mr-1.5 h-4 w-4 ${isPolling ? "animate-spin" : ""}`} />
                  Refresh Status
                </Button>
              )}

              {activeSession && activeSession.status === "active" && canTakeover && (
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => takeoverMutation.mutate(activeSession.id)}
                  disabled={takeoverMutation.isPending}
                >
                  <PhoneForwarded className="mr-1.5 h-4 w-4" />
                  Human Takeover
                </Button>
              )}
            </div>

            {exotelCallResult && activeSession && (
              <div className="space-y-1.5 rounded-lg border border-slate-200 bg-white p-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-slate-500">Exotel Call SID</span>
                  <span className="font-mono text-slate-900">{exotelCallResult.exotel_call_sid}</span>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-slate-500">Session ID</span>
                  <span className="font-mono text-slate-900">{activeSession.id}</span>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-slate-500">Exotel Status</span>
                  <Badge variant={statusToBadgeVariant(exotelCallResult.exotel_status)}>
                    {exotelCallResult.exotel_status}
                  </Badge>
                </div>
                {activeSession.summary && (
                  <div className="border-t border-slate-100 pt-1.5 text-slate-700">
                    <span className="font-medium text-slate-500">Summary: </span>
                    {activeSession.summary}
                  </div>
                )}
                {pollTimedOut && (
                  <p className="text-amber-800">Polling paused; click Refresh Status to update.</p>
                )}
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle className="text-base">Live Call Summary &amp; Extracted Lead Form</CardTitle>
            <CardDescription>
              Displays CRM fields and follow-ups automatically extracted by Gemini Live during Exotel calls.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {!exotelCallResult ? (
              <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-6 text-center text-sm text-slate-500">
                Or dial <strong className="text-slate-900">04446311143</strong> from any phone for live
                Tamil / English Gemini 4 Live voice qualification. Inbound recordings &amp; CRM updates save
                automatically to Call History &amp; Leads.
              </div>
            ) : (
              <>
                <div className="max-h-64 space-y-2 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 p-3">
                  {messages.length === 0 ? (
                    <p className="text-sm text-slate-500">Call in progress via Exotel + Gemini Live...</p>
                  ) : (
                    messages.map((m) => (
                      <div
                        key={m.id}
                        className={`rounded-md p-2.5 text-sm ${
                          m.role === "user"
                            ? "ml-6 bg-sky-100 text-sky-950"
                            : "mr-6 border border-slate-200 bg-white text-slate-900"
                        }`}
                      >
                        <div className="mb-1 text-[11px] font-semibold uppercase text-slate-500">
                          {m.role === "user" ? "Caller" : "Gemini Live AI"}
                        </div>
                        <p>{m.content_text}</p>
                      </div>
                    ))
                  )}
                </div>

                {activeSession?.extracted_intent_json && (
                  <div className="rounded-lg border border-slate-200 bg-white p-3">
                    <div className="mb-1 text-xs font-semibold uppercase text-slate-500">
                      Extracted CRM Form ({activeSession.recommended_disposition || "In Progress"})
                    </div>
                    <pre className="overflow-x-auto text-xs text-slate-700">
                      {JSON.stringify(activeSession.extracted_intent_json, null, 2)}
                    </pre>
                  </div>
                )}
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
