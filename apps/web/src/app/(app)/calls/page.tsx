"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Lock, Play, Volume2 } from "lucide-react";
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
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Call History & Inspector
          </h1>
          <p className="text-sm text-slate-500">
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

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardContent className="overflow-x-auto pt-4">
            {isLoading ? (
              <div className="h-48 animate-pulse rounded bg-slate-100" />
            ) : (
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                    <th className="py-2.5 pr-3">Customer / Number</th>
                    <th className="py-2.5 pr-3">Agent</th>
                    <th className="py-2.5 pr-3">Direction</th>
                    <th className="py-2.5 pr-3">State</th>
                    <th className="py-2.5 pr-3">Disposition</th>
                    <th className="py-2.5 text-right">Duration</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(data?.items || []).map((c) => (
                    <tr
                      key={c.id}
                      onClick={() => {
                        setSelectedCallId(c.id);
                        setAudioUrl(null);
                        setRecordingError(null);
                      }}
                      className="cursor-pointer hover:bg-blue-50/40"
                    >
                      <td className="py-2.5 pr-3">
                        <div className="font-medium text-slate-900">
                          {c.customer_name || c.to_e164}
                        </div>
                        <div className="font-mono-telemetry text-[11px] text-slate-500">
                          {c.direction === "incoming" ? c.from_e164 : c.to_e164}
                        </div>
                      </td>
                      <td className="py-2.5 pr-3 text-xs text-slate-600">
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
                          <span className="text-slate-400">{c.disposition_status}</span>
                        )}
                      </td>
                      <td className="font-mono-telemetry py-2.5 text-right text-xs">
                        {formatDuration(c.duration_seconds)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Call Detail</CardTitle>
            <CardDescription>
              {callDetail
                ? `Call SID: ${callDetail.provider_call_id || callDetail.id}`
                : "Select a call row to inspect legs, events, and recording eligibility."}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {callDetail ? (
              <>
                <div className="grid grid-cols-2 gap-2 rounded-md border border-slate-100 bg-slate-50 p-3 text-xs">
                  <div>
                    <span className="text-slate-500">Caller ID:</span>
                    <div className="font-mono-telemetry font-medium">{callDetail.caller_id_e164}</div>
                  </div>
                  <div>
                    <span className="text-slate-500">Started:</span>
                    <div>{formatUtcToLocal(callDetail.started_at)}</div>
                  </div>
                </div>

                {/* Recording Access Panel */}
                <div className="rounded-md border border-slate-200 p-3">
                  <div className="mb-2 flex items-center justify-between text-xs font-semibold text-slate-800">
                    <span className="flex items-center gap-1.5">
                      <Volume2 className="h-4 w-4 text-blue-700" />
                      Call Recording
                    </span>
                    {!canPlayRecordings && <Lock className="h-3.5 w-3.5 text-slate-400" />}
                  </div>

                  {!canPlayRecordings ? (
                    <p className="text-xs text-slate-500">
                      Recording playback is restricted to explicitly authorized administrators.
                    </p>
                  ) : !callDetail.recording_available ? (
                    <p className="text-xs text-slate-500">No recording artifact available.</p>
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

                {/* Legs & Events */}
                <div className="space-y-2">
                  <div className="text-xs font-semibold uppercase text-slate-500">
                    Provider Events ({callDetail.events.length})
                  </div>
                  {callDetail.events.map((ev) => (
                    <div
                      key={ev.id}
                      className="flex items-center justify-between rounded border border-slate-100 bg-slate-50 px-2.5 py-1.5 text-xs"
                    >
                      <span className="font-mono-telemetry">{ev.event_type}</span>
                      <span className="text-slate-400">{formatUtcToLocal(ev.created_at)}</span>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <p className="py-10 text-center text-xs text-slate-500">
                Click any call in the history table to view details.
              </p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
