"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bot, Lock, Play, Volume2 } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch, ApiError, getApiRootOrigin } from "@/lib/api-client";
import type { CallDetail, CallRecord } from "@/lib/types";
import { formatDuration, formatUtcToLocal } from "@/lib/utils";
import { Badge, statusToBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";

export default function CallsPage() {
  const { user, hasPermission } = useAuth();
  const [direction, setDirection] = useState("");
  const [status, setStatus] = useState("");
  const [selectedCallId, setSelectedCallId] = useState<string | null>(null);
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
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[var(--foreground)]">
            Call History & Inspector
          </h1>
          <p className="text-sm text-[var(--muted-foreground)]">
            Telephony call lifecycle, provider events, CRM dispositions, and gated audio playback.
          </p>
        </div>

        <div className="flex gap-2">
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
      </div>

      {/* Calls Summary KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="border-blue-700 bg-blue-700 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="text-blue-100/90">Total Calls Logged</CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {data?.total ?? 0}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-blue-100/90">Scoped telephony log</CardContent>
        </Card>
        <Card className="border-emerald-600 bg-emerald-600 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="text-emerald-100">Connected / Completed</CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {(data?.items || []).filter((c) => ["connected", "completed"].includes(c.status)).length}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-emerald-100">Completed conversations in view</CardContent>
        </Card>
        <Card className="border-rose-600 bg-rose-600 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="text-rose-100">Missed / Failed / Busy</CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {(data?.items || []).filter((c) => ["missed", "failed", "busy", "no_answer"].includes(c.status)).length}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-rose-100">Unanswered attempts in view</CardContent>
        </Card>
        <Card className="border-blue-600 bg-blue-600 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="text-blue-100/90">AI Qualified Calls</CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {(data?.items || []).filter((c) => c.is_ai_call).length}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-blue-100/90">Auto-filled &amp; recorded in view</CardContent>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardContent className="pt-4">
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
                      <th className="py-2.5 pr-3">Disposition</th>
                      <th className="py-2.5 text-right">Duration</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {(data?.items || []).map((c) => (
                      <tr
                        key={c.id}
                        onClick={() => {
                          setSelectedCallId(c.id);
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
                        <td className="font-mono-telemetry py-2.5 text-right text-xs">
                          {formatDuration(c.duration_seconds)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-5">
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <CardTitle>Call Detail</CardTitle>
              {callDetail?.is_ai_call && (
                <Badge variant="info" className="gap-1">
                  <Bot className="h-3 w-3" />
                  AI
                </Badge>
              )}
            </div>
            <CardDescription>
              {callDetail
                ? `Call SID: ${callDetail.provider_call_id || callDetail.id}`
                : "Select a call row to inspect legs, events, and recording eligibility."}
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

                {/* Recording Access Panel */}
                <div className="rounded-xl border border-[var(--border)] p-3.5">
                  <div className="mb-2 flex items-center justify-between text-xs font-semibold text-[var(--foreground)]">
                    <span className="flex items-center gap-1.5">
                      <Volume2 className="h-4 w-4 text-blue-700" />
                      Call Recording
                    </span>
                    {!canPlayRecordings && <Lock className="h-3.5 w-3.5 text-[var(--muted-foreground)]" />}
                  </div>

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

                {/* Auto-Filled Disposition & AI Transcript Side Panel */}
                {(callDetail.disposition || callDetail.is_ai_call) && (
                  <div className="space-y-2 rounded-xl border border-blue-200 bg-[var(--surface-subtle)] p-3.5 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-[var(--foreground)]">
                        Disposition Form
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
                      <p className="text-[var(--muted-foreground)]">Disposition status: {callDetail.disposition_status}</p>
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

                {/* Legs & Events */}
                <div className="space-y-2">
                  <div className="text-xs font-semibold uppercase text-[var(--muted-foreground)]">
                    Provider Events ({callDetail.events.length})
                  </div>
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
              </>
            ) : (
              <p className="py-10 text-center text-xs text-[var(--muted-foreground)]">
                Click any call in the history table to view details.
              </p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
