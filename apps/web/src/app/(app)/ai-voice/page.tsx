"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Mic, MicOff, PhoneForwarded, Play, Radio, ShieldAlert, Volume2 } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch, ApiError } from "@/lib/api-client";
import type {
  AIAgentConfigSummary,
  AIBrowserVoiceSessionStart,
  AIMessageSummary,
  AISessionDetail,
  AIVoiceTurnResult,
  Lead,
  PaginatedLeads,
} from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";

interface TurnMetrics {
  stt: number;
  llm: number;
  tts: number;
}

const MAX_RECORDING_MS = 30_000;

const SUPPORTED_AUDIO_MIME_EXTENSIONS: ReadonlyArray<{ baseMime: string; ext: string }> = [
  { baseMime: "audio/webm", ext: "webm" },
  { baseMime: "audio/ogg", ext: "ogg" },
  { baseMime: "audio/mp4", ext: "mp4" },
  { baseMime: "audio/x-m4a", ext: "m4a" },
  { baseMime: "audio/wav", ext: "wav" },
  { baseMime: "audio/x-wav", ext: "wav" },
  { baseMime: "audio/wave", ext: "wav" },
  { baseMime: "audio/aac", ext: "aac" },
  { baseMime: "audio/mpeg", ext: "mp3" },
  { baseMime: "audio/mp3", ext: "mp3" },
  { baseMime: "audio/flac", ext: "flac" },
];

const PREFERRED_RECORDER_MIME_TYPES: ReadonlyArray<string> = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/ogg;codecs=opus",
  "audio/ogg",
  "audio/mp4",
  "audio/wav",
];

function resolveSupportedAudioExtension(rawMimeType: string | undefined | null): string | null {
  const baseMime = (rawMimeType || "").split(";")[0].trim().toLowerCase();
  if (!baseMime) return null;
  const matched = SUPPORTED_AUDIO_MIME_EXTENSIONS.find((item) => item.baseMime === baseMime);
  return matched ? matched.ext : null;
}

function decodeBase64ToBlob(b64: string, mimeType: string): Blob {
  const cleaned = b64.trim();
  const binary = window.atob(cleaned);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return new Blob([bytes], { type: mimeType || "audio/wav" });
}

export default function AIVoiceDemoPage() {
  const { user, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const [selectedLeadId, setSelectedLeadId] = useState<string>("");
  const [activeSession, setActiveSession] = useState<AISessionDetail | null>(null);
  const [messages, setMessages] = useState<AIMessageSummary[]>([]);
  const [audioBlobUrl, setAudioBlobUrl] = useState<string | null>(null);
  const [lastMetrics, setLastMetrics] = useState<TurnMetrics | null>(null);
  const [isRecording, setIsRecording] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioObjectUrlRef = useRef<string | null>(null);
  const maxDurationTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const mountedRef = useRef(true);
  const discardRecordingRef = useRef(false);
  const activeSessionRef = useRef<AISessionDetail | null>(null);

  useEffect(() => {
    activeSessionRef.current = activeSession;
  }, [activeSession]);

  const { data: leadsPage } = useQuery({
    queryKey: ["leads", "ai-voice-demo"],
    queryFn: () => apiFetch<PaginatedLeads>("/leads?page=1&page_size=50"),
    enabled: Boolean(user),
  });

  const canReadConfig = hasPermission("ai:config_read");
  const canWriteConfig = hasPermission("ai:config_write");
  const canTakeover = hasPermission("ai:takeover");

  const { data: aiConfig } = useQuery({
    queryKey: ["ai", "config"],
    queryFn: () => apiFetch<AIAgentConfigSummary>("/ai/config"),
    enabled: Boolean(user && canReadConfig),
  });

  const leads = leadsPage?.items || [];
  const effectiveLeadId = selectedLeadId || leads.find((l) => l.consent_given && !l.do_not_call)?.id || leads[0]?.id || "";
  const selectedLead: Lead | undefined = leads.find((l) => l.id === effectiveLeadId);

  const clearMaxDurationTimer = useCallback(() => {
    if (maxDurationTimerRef.current !== null) {
      clearTimeout(maxDurationTimerRef.current);
      maxDurationTimerRef.current = null;
    }
  }, []);

  const revokeAudioUrl = useCallback(() => {
    if (audioObjectUrlRef.current) {
      URL.revokeObjectURL(audioObjectUrlRef.current);
      audioObjectUrlRef.current = null;
    }
  }, []);

  const abortActiveRecording = useCallback(() => {
    discardRecordingRef.current = true;
    clearMaxDurationTimer();
    const recorder = mediaRecorderRef.current;
    if (recorder && recorder.state !== "inactive") {
      recorder.ondataavailable = null;
      recorder.onstop = null;
      try {
        recorder.stop();
      } catch {
        // Ignore stop errors during cleanup/abort
      }
    }
    mediaRecorderRef.current = null;
    chunksRef.current = [];
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (mountedRef.current) {
      setIsRecording(false);
    }
  }, [clearMaxDurationTimer]);

  useEffect(() => {
    if (!activeSession || activeSession.status !== "active") {
      abortActiveRecording();
    }
  }, [activeSession, abortActiveRecording]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      abortActiveRecording();
      revokeAudioUrl();
    };
  }, [abortActiveRecording, revokeAudioUrl]);

  useEffect(() => {
    const el = audioRef.current;
    if (!el || !audioBlobUrl) return;
    const playPromise = el.play();
    if (playPromise && typeof playPromise.catch === "function") {
      playPromise.catch((err: unknown) => {
        if (!mountedRef.current) return;
        const detail =
          err instanceof Error && err.name === "NotAllowedError"
            ? "Browser blocked automatic audio playback. Press Play on the audio control below to listen."
            : err instanceof Error && err.message
              ? `Audio playback failed: ${err.message}`
              : "Audio playback failed. Press Play on the audio control below to listen.";
        setErrorMsg(detail);
      });
    }
  }, [audioBlobUrl]);

  const playBase64Audio = (b64: string, mimeType: string) => {
    if (!b64 || !b64.trim()) {
      revokeAudioUrl();
      setAudioBlobUrl(null);
      setErrorMsg("Assistant response did not include playable audio.");
      return;
    }
    try {
      const blob = decodeBase64ToBlob(b64, mimeType || "audio/wav");
      const nextUrl = URL.createObjectURL(blob);
      revokeAudioUrl();
      audioObjectUrlRef.current = nextUrl;
      setAudioBlobUrl(nextUrl);
    } catch {
      revokeAudioUrl();
      setAudioBlobUrl(null);
      setErrorMsg("Unable to decode assistant audio response.");
    }
  };

  const enableBrowserVoiceMutation = useMutation({
    mutationFn: () =>
      apiFetch<AIAgentConfigSummary>("/ai/config", {
        method: "PUT",
        body: JSON.stringify({
          is_enabled: true,
          browser_voice_enabled: true,
        }),
      }),
    onSuccess: () => {
      setErrorMsg(null);
      setStatusMsg("AI browser voice channel enabled for your organization.");
      queryClient.invalidateQueries({ queryKey: ["ai", "config"] });
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Failed to update AI config"),
  });

  const startSessionMutation = useMutation({
    mutationFn: (leadId: string) =>
      apiFetch<AIBrowserVoiceSessionStart>("/ai/voice/sessions", {
        method: "POST",
        body: JSON.stringify({ lead_id: leadId }),
      }),
    onSuccess: (res) => {
      abortActiveRecording();
      setErrorMsg(null);
      setActiveSession(res.session);
      setMessages(res.session.messages || []);
      setLastMetrics({ stt: 0, llm: 0, tts: res.tts_latency_ms });
      setStatusMsg("Browser voice session active. Record a spoken reply when ready.");
      playBase64Audio(res.audio_base64, res.audio_mime_type);
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Could not start voice session"),
  });

  const sendAudioTurnMutation = useMutation({
    mutationFn: ({
      sessionId,
      blob,
      filename,
    }: {
      sessionId: string;
      blob: Blob;
      filename: string;
    }) => {
      const form = new FormData();
      form.append("audio", blob, filename);
      form.append("idempotency_key", crypto.randomUUID());
      return apiFetch<AIVoiceTurnResult>(`/ai/voice/sessions/${sessionId}/audio-turn`, {
        method: "POST",
        body: form,
      });
    },
    onSuccess: (res) => {
      setErrorMsg(null);
      setActiveSession((prev) => (prev ? { ...prev, ...res.session } : null));
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
      setLastMetrics({
        stt: res.stt_latency_ms,
        llm: res.llm_latency_ms,
        tts: res.tts_latency_ms,
      });
      setStatusMsg(
        res.session.status === "blocked_dnc"
          ? "Session ended: Customer opted out (Do-Not-Call)."
          : res.session.status === "awaiting_human"
            ? "Escalated to human specialist."
            : "Turn processed and audio synthesized."
      );
      playBase64Audio(res.audio_base64, res.audio_mime_type);
      queryClient.invalidateQueries({ queryKey: ["leads"] });
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Failed to process audio turn"),
  });

  const takeoverMutation = useMutation({
    mutationFn: (sessionId: string) =>
      apiFetch<AISessionDetail>(`/ai/sessions/${sessionId}/takeover`, {
        method: "POST",
        body: JSON.stringify({
          reason: "Operator took over browser voice session",
          note: "Manual takeover from AI Voice Demo UI",
        }),
      }),
    onSuccess: (updated) => {
      abortActiveRecording();
      setErrorMsg(null);
      setActiveSession(updated);
      setMessages(updated.messages || []);
      setStatusMsg("Session handed off to human operator.");
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Takeover failed"),
  });

  const stopRecording = useCallback(() => {
    clearMaxDurationTimer();
    const recorder = mediaRecorderRef.current;
    if (recorder && recorder.state !== "inactive") {
      recorder.stop();
    }
    setIsRecording(false);
  }, [clearMaxDurationTimer]);

  const startRecording = async () => {
    if (!activeSession || activeSession.status !== "active") return;
    setErrorMsg(null);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setErrorMsg("Microphone capture is unavailable in this browser context (requires HTTPS or localhost).");
      return;
    }

    let selectedMime: string | undefined;
    if (typeof MediaRecorder.isTypeSupported === "function") {
      selectedMime = PREFERRED_RECORDER_MIME_TYPES.find((candidate) =>
        MediaRecorder.isTypeSupported(candidate)
      );
      if (!selectedMime) {
        setErrorMsg(
          "No supported audio recording format is available in this browser (requires WebM, OGG, MP4, or WAV)."
        );
        return;
      }
    }

    const sessionIdAtStart = activeSession.id;
    discardRecordingRef.current = false;

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!mountedRef.current || discardRecordingRef.current) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      streamRef.current = stream;
      chunksRef.current = [];

      const recorder = selectedMime
        ? new MediaRecorder(stream, { mimeType: selectedMime })
        : new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      recorder.onstop = () => {
        clearMaxDurationTimer();
        stream.getTracks().forEach((t) => t.stop());
        if (streamRef.current === stream) {
          streamRef.current = null;
        }
        if (mediaRecorderRef.current === recorder) {
          mediaRecorderRef.current = null;
        }
        const chunks = chunksRef.current;
        chunksRef.current = [];

        if (!mountedRef.current || discardRecordingRef.current) {
          return;
        }
        setIsRecording(false);

        if (chunks.length === 0) {
          return;
        }

        const chunkMime = chunks.find((c) => Boolean(c.type))?.type;
        const actualMime = (recorder.mimeType || chunkMime || selectedMime || "").trim();
        const ext = resolveSupportedAudioExtension(actualMime);
        if (!ext) {
          setErrorMsg(
            actualMime
              ? `Browser recorded an unsupported audio format (${actualMime}).`
              : "Browser did not report a supported audio format, so nothing was uploaded."
          );
          return;
        }

        const blob = new Blob(chunks, { type: actualMime });
        const latestSession = activeSessionRef.current;
        if (
          blob.size > 0 &&
          latestSession &&
          latestSession.id === sessionIdAtStart &&
          latestSession.status === "active"
        ) {
          sendAudioTurnMutation.mutate({
            sessionId: sessionIdAtStart,
            blob,
            filename: `turn.${ext}`,
          });
        }
      };

      recorder.start();
      setIsRecording(true);
      setStatusMsg("Recording microphone audio (max 30 seconds)... click Stop & Send when finished.");
      clearMaxDurationTimer();
      maxDurationTimerRef.current = setTimeout(() => {
        if (!mountedRef.current || discardRecordingRef.current) return;
        const currentRecorder = mediaRecorderRef.current;
        if (currentRecorder && currentRecorder.state !== "inactive") {
          setStatusMsg("30-second maximum recording limit reached. Sending audio...");
          stopRecording();
        }
      }, MAX_RECORDING_MS);
    } catch {
      clearMaxDurationTimer();
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
      }
      setErrorMsg("Microphone permission was denied or no input device is available.");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            AI Voice Conversation Prototype
          </h1>
          <p className="text-sm text-slate-600">
            Browser microphone prototype (Audio → STT → AI Conversation Engine → TTS). Not a live PSTN/Exotel telephone call.
          </p>
        </div>
        {activeSession && <Badge variant="info">Channel: {activeSession.channel} · {activeSession.status}</Badge>}
      </div>

      {aiConfig && (!aiConfig.is_enabled || !aiConfig.browser_voice_enabled) && (
        <Card className="border-amber-200 bg-amber-50">
          <CardContent className="flex flex-col gap-3 pt-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-center gap-2 text-sm text-amber-900">
              <ShieldAlert className="h-4 w-4 shrink-0" />
              <span>
                Browser voice is currently disabled in organization AI guardrails (`is_enabled={String(aiConfig.is_enabled)}`, `browser_voice_enabled={String(aiConfig.browser_voice_enabled)}`).
              </span>
            </div>
            {canWriteConfig && (
              <Button
                size="sm"
                onClick={() => enableBrowserVoiceMutation.mutate()}
                disabled={enableBrowserVoiceMutation.isPending}
              >
                Enable Browser Voice
              </Button>
            )}
          </CardContent>
        </Card>
      )}

      {errorMsg && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {errorMsg}
        </div>
      )}
      {statusMsg && !errorMsg && (
        <div className="rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-800">
          {statusMsg}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Radio className="h-4 w-4 text-sky-600" />
              Session Controls
            </CardTitle>
            <CardDescription>Select a consented lead and speak via your browser microphone.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-xs font-medium uppercase text-slate-500">Lead</label>
              <Select
                value={effectiveLeadId}
                onChange={(e) => setSelectedLeadId(e.target.value)}
                disabled={Boolean(activeSession && activeSession.status === "active")}
              >
                {leads.map((lead) => (
                  <option key={lead.id} value={lead.id}>
                    {lead.customer_name} ({lead.status}) {lead.do_not_call ? "[DNC]" : lead.consent_given ? "" : "[No Consent]"}
                  </option>
                ))}
              </Select>
            </div>

            {selectedLead && (
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700 space-y-1">
                <div>Phone: {selectedLead.customer_phone_e164}</div>
                <div>Goal: {selectedLead.goal || "Not captured"} · Branch: {selectedLead.branch_name || selectedLead.branch_id}</div>
                <div>Consent: {selectedLead.consent_given ? "Yes" : "No"} · DNC: {selectedLead.do_not_call ? "Yes" : "No"}</div>
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              <Button
                onClick={() => effectiveLeadId && startSessionMutation.mutate(effectiveLeadId)}
                disabled={!effectiveLeadId || startSessionMutation.isPending || Boolean(activeSession && activeSession.status === "active")}
              >
                <Play className="mr-1.5 h-4 w-4" />
                Start Voice Session
              </Button>

              {activeSession && activeSession.status === "active" && !isRecording && (
                <Button
                  variant="secondary"
                  onClick={startRecording}
                  disabled={sendAudioTurnMutation.isPending}
                >
                  <Mic className="mr-1.5 h-4 w-4" />
                  {sendAudioTurnMutation.isPending ? "Processing Audio..." : "Record Reply"}
                </Button>
              )}

              {activeSession && isRecording && (
                <Button variant="destructive" onClick={stopRecording}>
                  <MicOff className="mr-1.5 h-4 w-4" />
                  Stop &amp; Send
                </Button>
              )}

              {activeSession && canTakeover && (activeSession.status === "active" || activeSession.status === "awaiting_human") && (
                <Button
                  variant="outline"
                  onClick={() => takeoverMutation.mutate(activeSession.id)}
                  disabled={takeoverMutation.isPending}
                >
                  <PhoneForwarded className="mr-1.5 h-4 w-4" />
                  Human Takeover
                </Button>
              )}
            </div>

            <div className="space-y-1.5 pt-2">
              <div className="flex items-center gap-1.5 text-xs font-medium text-slate-600">
                <Volume2 className="h-3.5 w-3.5" />
                Assistant Audio Output
              </div>
              <audio
                ref={audioRef}
                controls
                src={audioBlobUrl || undefined}
                onError={() => setErrorMsg("Unable to play assistant audio in this browser.")}
                className="w-full"
              />
            </div>

            {lastMetrics && (
              <div className="flex flex-wrap gap-2 pt-1 text-xs">
                <Badge variant="neutral">STT: {lastMetrics.stt} ms</Badge>
                <Badge variant="neutral">LLM: {lastMetrics.llm} ms</Badge>
                <Badge variant="neutral">TTS: {lastMetrics.tts} ms</Badge>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle className="text-base">Voice Transcript &amp; Extracted Qualification</CardTitle>
            <CardDescription>
              Persisted in `ai_call_sessions` (`channel=&quot;browser_voice&quot;`) and `ai_messages`.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="max-h-72 space-y-2 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 p-3">
              {messages.length === 0 ? (
                <p className="text-sm text-slate-500">Start a browser voice session to hear and view the greeting.</p>
              ) : (
                messages.map((m) => (
                  <div
                    key={m.id}
                    className={`rounded-md p-2.5 text-sm ${
                      m.role === "user"
                        ? "ml-6 bg-sky-100 text-sky-950"
                        : "mr-6 bg-white border border-slate-200 text-slate-900"
                    }`}
                  >
                    <div className="mb-1 flex items-center justify-between text-[11px] font-semibold uppercase text-slate-500">
                      <span>{m.role}</span>
                      <span>
                        {[
                          m.stt_latency_ms ? `STT ${m.stt_latency_ms}ms` : null,
                          m.llm_latency_ms ? `LLM ${m.llm_latency_ms}ms` : null,
                          m.tts_latency_ms ? `TTS ${m.tts_latency_ms}ms` : null,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </span>
                    </div>
                    <p>{m.content_text}</p>
                  </div>
                ))
              )}
            </div>

            {activeSession?.extracted_intent_json && (
              <div className="rounded-lg border border-slate-200 bg-white p-3">
                <div className="mb-1 text-xs font-semibold uppercase text-slate-500">
                  Extracted Lead Qualification ({activeSession.recommended_disposition || "Pending"})
                </div>
                <pre className="overflow-x-auto text-xs text-slate-700">
                  {JSON.stringify(activeSession.extracted_intent_json, null, 2)}
                </pre>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
