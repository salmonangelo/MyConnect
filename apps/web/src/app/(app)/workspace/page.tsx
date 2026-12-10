"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Clock,
  ExternalLink,
  PhoneCall,
  PhoneIncoming,
  PhoneOff,
  PhoneOutgoing,
  Radio,
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch, ApiError } from "@/lib/api-client";
import { useLatestRealtimeEvent } from "@/components/layout/AppShell";
import type { CallRecord, Lead, PaginatedLeads } from "@/lib/types";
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
  const { user } = useAuth();
  const queryClient = useQueryClient();

  const [selectedLeadId, setSelectedLeadId] = useState<string | null>(null);
  const [activeCall, setActiveCall] = useState<CallRecord | null>(null);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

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
    if (!latestEvent) return;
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
  }, [latestEvent, activeCall?.id, activeCall?.status, activeCall?.disposition_status]);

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

  const initiateMutation = useMutation({
    mutationFn: (leadId: string) =>
      apiFetch<CallRecord>("/calls/initiate", {
        method: "POST",
        body: JSON.stringify({ lead_id: leadId }),
      }),
    onSuccess: (call) => {
      setErrorMsg(null);
      setInfoMsg(`Bridging your endpoint (${call.from_e164}) to ${call.to_e164} via ${call.caller_id_e164}`);
      setElapsedSec(0);
      setActiveCall(call);
      queryClient.invalidateQueries({ queryKey: ["calls"] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to initiate call");
    },
  });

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
        <div role="alert" className="rounded-md border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700">
          {errorMsg}
        </div>
      )}
      {infoMsg && (
        <div className="rounded-md border border-blue-200 bg-blue-50 px-4 py-2.5 text-xs text-blue-800">
          {infoMsg}
        </div>
      )}

      {/* Active Call Banner & Mandatory Disposition */}
      {activeCall && (
        <Card className="border-blue-200 bg-white">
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

            {/* Mandatory Post-Call Disposition Form */}
            {activeCall.status === "completed" && activeCall.disposition_status === "pending" && (
              <div
                data-testid="disposition-panel"
                className="space-y-4 rounded-xl border border-blue-200 bg-[var(--surface-subtle)] p-4"
              >
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-[var(--foreground)]">
                    Mandatory Post-Call Disposition
                  </h3>
                  <Badge variant="warning">Required before finishing</Badge>
                </div>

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
              <div className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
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
                return (
                  <button
                    key={lead.id}
                    type="button"
                    onClick={() => setSelectedLeadId(lead.id)}
                    className={cn(
                      "w-full rounded-xl border p-3.5 text-left transition",
                      isSelected
                        ? "border-blue-600 bg-[var(--surface-muted)] ring-1 ring-blue-600"
                        : "border-[var(--border)] bg-[var(--surface-subtle)] hover:bg-[var(--surface-muted)]"
                    )}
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

                <Button
                  size="lg"
                  className="w-full"
                  onClick={() => initiateMutation.mutate(selectedLead.id)}
                  disabled={
                    initiateMutation.isPending ||
                    (activeCall?.status === "completed" && activeCall?.disposition_status === "pending")
                  }
                >
                  <PhoneOutgoing className="h-4 w-4" />
                  {initiateMutation.isPending ? "Initiating Bridge..." : "Start Call"}
                </Button>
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
