"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  Dumbbell,
  Flame,
  Loader2,
  Mic,
  PhoneCall,
  PhoneIncoming,
  PhoneOff,
  Send,
  ShieldCheck,
  Square,
  Volume2,
} from "lucide-react";
import { API_BASE_URL } from "@/lib/api-client";
import { BRAND, SLAM_SERVICES } from "@/lib/brand";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

export default function PublicEnquiryPage() {
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [age, setAge] = useState("");
  const [goal, setGoal] = useState<string>(SLAM_SERVICES[0]);
  const [location, setLocation] = useState("600010");
  const [consent, setConsent] = useState(false);
  const [websiteHp, setWebsiteHp] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submittedRef, setSubmittedRef] = useState<string | null>(null);
  const [aiCallTriggered, setAiCallTriggered] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Judge live incoming AI call state
  const [callState, setCallState] = useState<"idle" | "ringing" | "connected" | "ended">("idle");
  const [callSessionId, setCallSessionId] = useState<string | null>(null);
  const [routedInfo, setRoutedInfo] = useState<{ branch?: string | null; caller?: string | null }>({});
  const [callMessages, setCallMessages] = useState<Array<{ role: string; text: string }>>([]);
  const [callExtraction, setCallExtraction] = useState<Record<string, unknown>>({});
  const [callElapsed, setCallElapsed] = useState(0);
  const [isRecording, setIsRecording] = useState(false);
  const [isSendingTurn, setIsSendingTurn] = useState(false);
  const [liveSpeechText, setLiveSpeechText] = useState("");
  const [typedReply, setTypedReply] = useState("");
  const [callError, setCallError] = useState<string | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<BlobPart[]>([]);
  const speechRecRef = useRef<{
    continuous: boolean;
    interimResults: boolean;
    lang: string;
    onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
    onerror: (() => void) | null;
    start: () => void;
    stop: () => void;
  } | null>(null);
  const transcriptRef = useRef("");

  const speakAloud = (text: string) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window) || !text.trim()) return;
    try {
      window.speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text);
      u.lang = "en-IN";
      window.speechSynthesis.speak(u);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    if (callState !== "connected") return;
    const id = setInterval(() => setCallElapsed((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, [callState]);

  const handleAnswerIncomingCall = async () => {
    if (!submittedRef) return;
    setCallError(null);
    try {
      const resp = await fetch(`${API_BASE_URL}/public/enquiries/${submittedRef}/voice/start`, {
        method: "POST",
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.detail || "Unable to connect AI call");
      setCallSessionId(data.session_id);
      setRoutedInfo({ branch: data.branch_name, caller: data.caller_name });
      setCallMessages([{ role: "assistant", text: data.greeting_text }]);
      setCallExtraction(data.extraction || {});
      setCallElapsed(0);
      setCallState("connected");
      speakAloud(data.greeting_text);
    } catch (err) {
      setCallError(err instanceof Error ? err.message : "Failed to connect AI call");
    }
  };

  const sendPublicTurn = async (audioBlob: Blob | null, text: string) => {
    if (!submittedRef || !callSessionId) return;
    setIsSendingTurn(true);
    setCallError(null);
    try {
      const form = new FormData();
      form.append("session_id", callSessionId);
      if (text.trim()) form.append("transcript", text.trim());
      if (audioBlob) form.append("audio", audioBlob, "turn.webm");
      const resp = await fetch(`${API_BASE_URL}/public/enquiries/${submittedRef}/voice/turn`, {
        method: "POST",
        body: form,
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.detail || "Unable to process speech");
      setCallMessages((prev) => [
        ...prev,
        { role: "customer", text: data.user_text },
        { role: "assistant", text: data.reply_text },
      ]);
      setCallExtraction(data.extraction || {});
      speakAloud(data.reply_text);
    } catch (err) {
      setCallError(err instanceof Error ? err.message : "Voice turn failed");
    } finally {
      setIsSendingTurn(false);
      setLiveSpeechText("");
      transcriptRef.current = "";
    }
  };

  const startMic = async () => {
    setCallError(null);
    setLiveSpeechText("");
    transcriptRef.current = "";
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg", "audio/mp4"].find(
        (m) => typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(m)
      );
      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream);
      audioChunksRef.current = [];
      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) audioChunksRef.current.push(ev.data);
      };
      recorder.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(audioChunksRef.current, { type: recorder.mimeType || "audio/webm" });
        void sendPublicTurn(blob, transcriptRef.current);
      };
      mediaRecorderRef.current = recorder;
      recorder.start();

      const win = window as unknown as {
        SpeechRecognition?: new () => NonNullable<typeof speechRecRef.current>;
        webkitSpeechRecognition?: new () => NonNullable<typeof speechRecRef.current>;
      };
      const SpeechRec = win.SpeechRecognition || win.webkitSpeechRecognition;
      if (SpeechRec) {
        const rec = new SpeechRec();
        rec.continuous = true;
        rec.interimResults = true;
        rec.lang = "en-IN";
        rec.onresult = (ev) => {
          let full = "";
          for (let i = 0; i < ev.results.length; i += 1) {
            full += `${ev.results[i][0]?.transcript || ""} `;
          }
          const cleaned = full.trim();
          transcriptRef.current = cleaned;
          setLiveSpeechText(cleaned);
        };
        rec.onerror = () => {};
        rec.start();
        speechRecRef.current = rec;
      }
      setIsRecording(true);
    } catch {
      setCallError("Microphone unavailable or blocked. Type your response below.");
    }
  };

  const stopMic = () => {
    setIsRecording(false);
    if (speechRecRef.current) {
      try {
        speechRecRef.current.stop();
      } catch {
        // ignore
      }
      speechRecRef.current = null;
    }
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    }
  };

  const handleEndCall = async () => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    if (submittedRef && callSessionId) {
      const form = new FormData();
      form.append("session_id", callSessionId);
      await fetch(`${API_BASE_URL}/public/enquiries/${submittedRef}/voice/complete`, {
        method: "POST",
        body: form,
      }).catch(() => {});
    }
    setCallState("ended");
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    if (!name.trim() || !phone.trim()) {
      setErrorMsg("Please enter your name and mobile number.");
      return;
    }
    const parsedAge = Number(age);
    if (!parsedAge || parsedAge < 18 || parsedAge > 100) {
      setErrorMsg("Trial bookings require participants to be 18 or older.");
      return;
    }
    if (!consent) {
      setErrorMsg("Please accept the callback consent checkbox to book your free trial.");
      return;
    }

    setSubmitting(true);
    try {
      const resp = await fetch(`${API_BASE_URL}/public/enquiries`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "ngrok-skip-browser-warning": "true",
        },
        body: JSON.stringify({
          organization_slug: BRAND.defaultWorkspaceSlug,
          name: name.trim(),
          phone: phone.trim(),
          age: parsedAge,
          goal,
          location: location.trim(),
          consent: true,
          website_hp: websiteHp,
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        throw new Error(data.detail || "Unable to submit enquiry right now.");
      }
      setSubmittedRef(String(data.reference_id || "RECEIVED"));
      setAiCallTriggered(Boolean(data.ai_call_triggered));
      setCallState(data.ai_call_triggered ? "idle" : "ringing");
    } catch (err) {
      if (err instanceof TypeError) {
        setErrorMsg(
          `Cannot reach the API server at ${API_BASE_URL}. Confirm the backend is running on this host/port.`
        );
      } else {
        setErrorMsg(err instanceof Error ? err.message : "Unable to submit enquiry.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="flex min-h-[100dvh] flex-col justify-between bg-[var(--background)] text-[var(--text-body)]">
      <header className="border-b border-[var(--border)] bg-white px-4 py-4">
        <div className="mx-auto flex max-w-4xl items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 to-blue-700 text-white shadow-[0_4px_12px_-2px_rgba(37,99,235,0.32)]">
              <Dumbbell className="h-5 w-5" />
            </div>
            <div>
              <div className="text-base font-bold tracking-tight text-[var(--foreground)]">{BRAND.orgName}</div>
              <div className="text-xs text-[var(--muted-foreground)]">Chennai Unisex Fitness &amp; Franchise Network</div>
            </div>
          </div>
          <Link
            href="/login"
            className="rounded-xl border border-[var(--border)] bg-white px-3 py-1.5 text-xs font-medium text-[var(--foreground)] hover:bg-[var(--surface-subtle)]"
          >
            Staff Sign In
          </Link>
        </div>
      </header>

      <section className="mx-auto grid w-full max-w-4xl grid-cols-1 gap-8 px-4 py-10 md:grid-cols-12 md:items-center">
        <div className="space-y-4 md:col-span-6">
          <div className="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-800">
            <Flame className="h-3.5 w-3.5" />
            Expanding Across Chennai
          </div>
          <h1 className="text-3xl font-extrabold tracking-tight text-[var(--foreground)] sm:text-4xl">
            Train Harder. Book a Free Trial Today.
          </h1>
          <p className="text-sm leading-relaxed text-[var(--text-body)]">
            Experience guided Functional Training, Fitness Bootcamp, Body Transformation, Weight Loss,
            or Weight Gain coaching at your nearest Chennai studio — or enquire about owning a SLAM
            franchise.
          </p>
          <div className="grid grid-cols-2 gap-2 pt-2 text-xs text-[var(--foreground)]">
            {SLAM_SERVICES.map((svc) => (
              <div
                key={svc}
                className="rounded-xl border border-[var(--border)] bg-white px-3 py-2 font-medium shadow-[var(--shadow-card)]"
              >
                {svc}
              </div>
            ))}
            <div className="rounded-xl border border-blue-200 bg-blue-50 px-3 py-2 font-semibold text-blue-800">
              Franchise Enquiry
            </div>
          </div>
        </div>

        <Card className="md:col-span-6">
          <CardHeader>
            <CardTitle>Book a Free Trial</CardTitle>
            <CardDescription>
              A Fitness Consultant from your nearest Chennai studio will call you shortly.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {submittedRef ? (
              <div className="space-y-4">
                <div
                  data-testid="enquiry-success"
                  className="space-y-2 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900"
                >
                  <div className="flex items-center gap-2 font-semibold">
                    <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                    Trial Request Received
                  </div>
                  <p className="text-xs text-emerald-800">
                    Reference ID: <span className="font-mono-telemetry font-semibold">{submittedRef}</span>.
                    Thank you, {name}. Our nearest Chennai studio team has received your {goal} enquiry.
                  </p>
                </div>

                {/* Instant Incoming AI Call for Judge / Customer */}
                {aiCallTriggered && (
                  <div className="space-y-2 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-emerald-950">
                    <div className="flex items-center gap-2 text-sm font-semibold">
                      <PhoneCall className="h-4 w-4 text-emerald-700" />
                      Exotel + Gemini Live AI is calling your phone now
                    </div>
                    <p className="text-xs leading-relaxed text-emerald-800">
                      Zero-PII protection active: your name and phone stay inside SLAM CRM, while Gemini Live only sees a random coded session ID and saves your trial preferences back to our studio consultant.
                    </p>
                  </div>
                )}

                {callState === "ringing" && (
                  <div className="space-y-3 rounded-xl border-2 border-emerald-500 bg-slate-900 p-4 text-white shadow-lg">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-3">
                        <div className="flex h-10 w-10 animate-pulse items-center justify-center rounded-full bg-emerald-500 text-white">
                          <PhoneIncoming className="h-5 w-5" />
                        </div>
                        <div>
                          <div className="text-sm font-semibold">Incoming AI Call • SLAM Fitness</div>
                          <div className="text-xs text-slate-300">+91 44 0000 2000 • Instant Qualification</div>
                        </div>
                      </div>
                      <Button
                        type="button"
                        onClick={handleAnswerIncomingCall}
                        className="bg-emerald-500 text-white hover:bg-emerald-600"
                      >
                        <PhoneCall className="h-4 w-4" />
                        Answer Call
                      </Button>
                    </div>
                  </div>
                )}

                {callState === "connected" && (
                  <div className="space-y-3 rounded-xl border-2 border-blue-600 bg-white p-4 shadow-md">
                    <div className="flex items-center justify-between">
                      <div>
                        <div className="text-sm font-semibold text-[var(--foreground)]">
                          Connected • SLAM AI Voice Agent
                        </div>
                        <div className="text-xs text-[var(--muted-foreground)]">
                          {routedInfo.branch ? `Studio: ${routedInfo.branch}` : "Nearest Studio"}
                          {routedInfo.caller ? ` • Assigned Caller: ${routedInfo.caller}` : ""}
                        </div>
                      </div>
                      <span className="font-mono-telemetry rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-800">
                        {String(Math.floor(callElapsed / 60)).padStart(2, "0")}:
                        {String(callElapsed % 60).padStart(2, "0")}
                      </span>
                    </div>

                    {callError && (
                      <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                        {callError}
                      </div>
                    )}

                    <div className="max-h-40 space-y-2 overflow-y-auto rounded-lg border border-[var(--border)] bg-[var(--surface-subtle)] p-3 text-xs">
                      {callMessages.map((m, i) => (
                        <div
                          key={i}
                          className={
                            m.role === "assistant"
                              ? "rounded-lg border border-[var(--border-subtle)] bg-white p-2 text-[var(--foreground)]"
                              : "ml-6 rounded-lg bg-blue-600 p-2 text-white"
                          }
                        >
                          <span className="font-semibold">
                            {m.role === "assistant" ? "AI Agent: " : "You: "}
                          </span>
                          {m.text}
                        </div>
                      ))}
                      {isRecording && (
                        <div className="rounded-lg border border-blue-300 bg-blue-50 p-2 text-blue-900">
                          Listening... {liveSpeechText || "Speak into your microphone"}
                        </div>
                      )}
                    </div>

                    {Object.entries(callExtraction).filter(
                      ([k, v]) =>
                        v !== null &&
                        v !== "" &&
                        !["missing_information", "requires_human"].includes(k) &&
                        !(Array.isArray(v) && v.length === 0)
                    ).length > 0 && (
                      <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                        {Object.entries(callExtraction)
                          .filter(
                            ([k, v]) =>
                              v !== null &&
                              v !== "" &&
                              !["missing_information", "requires_human"].includes(k) &&
                              !(Array.isArray(v) && v.length === 0)
                          )
                          .map(([k, v]) => (
                            <div key={k} className="rounded border border-blue-100 bg-blue-50/50 px-2 py-1">
                              <span className="uppercase text-[var(--muted-foreground)]">
                                {k.replace(/_/g, " ")}:{" "}
                              </span>
                              <span className="font-semibold text-[var(--foreground)]">
                                {typeof v === "boolean" ? (v ? "Yes" : "No") : String(v)}
                              </span>
                            </div>
                          ))}
                      </div>
                    )}

                    <div className="flex flex-wrap items-center gap-2">
                      {!isRecording ? (
                        <Button
                          type="button"
                          onClick={startMic}
                          disabled={isSendingTurn}
                          className="bg-blue-600 text-white hover:bg-blue-700"
                        >
                          {isSendingTurn ? (
                            <>
                              <Loader2 className="h-4 w-4 animate-spin" />
                              Processing...
                            </>
                          ) : (
                            <>
                              <Mic className="h-4 w-4" />
                              Speak
                            </>
                          )}
                        </Button>
                      ) : (
                        <Button
                          type="button"
                          onClick={stopMic}
                          className="bg-red-600 text-white hover:bg-red-700"
                        >
                          <Square className="h-4 w-4" />
                          Stop &amp; Send
                        </Button>
                      )}
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          const last = [...callMessages].reverse().find((m) => m.role === "assistant");
                          if (last) speakAloud(last.text);
                        }}
                      >
                        <Volume2 className="h-4 w-4" />
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        onClick={handleEndCall}
                        className="ml-auto border-red-300 text-red-700 hover:bg-red-50"
                      >
                        <PhoneOff className="h-4 w-4" />
                        End Call
                      </Button>
                    </div>

                    <div className="flex gap-2">
                      <Input
                        value={typedReply}
                        onChange={(e) => setTypedReply(e.target.value)}
                        placeholder="Or type reply (e.g. Morning 7am, satisfaction 5)..."
                        onKeyDown={(e) => {
                          if (e.key === "Enter" && typedReply.trim()) {
                            e.preventDefault();
                            const t = typedReply;
                            setTypedReply("");
                            void sendPublicTurn(null, t);
                          }
                        }}
                        disabled={isSendingTurn || isRecording}
                      />
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => {
                          if (!typedReply.trim()) return;
                          const t = typedReply;
                          setTypedReply("");
                          void sendPublicTurn(null, t);
                        }}
                        disabled={isSendingTurn || isRecording || !typedReply.trim()}
                      >
                        <Send className="h-4 w-4" />
                      </Button>
                    </div>
                  </div>
                )}

                {callState === "ended" && (
                  <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-xs text-blue-900">
                    Call completed &amp; recorded! Staff can now audit the recording and filled form in{" "}
                    <Link href="/login" className="font-semibold underline">
                      Staff Sign In
                    </Link>
                    .
                  </div>
                )}

                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    setSubmittedRef(null);
                    setCallState("idle");
                    setCallMessages([]);
                    setCallExtraction({});
                    setName("");
                    setPhone("");
                    setAge("");
                    setConsent(false);
                  }}
                >
                  Submit Another Enquiry
                </Button>
              </div>
            ) : (
              <form onSubmit={handleSubmit} className="space-y-3.5">
                {errorMsg && (
                  <div
                    role="alert"
                    className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700"
                  >
                    {errorMsg}
                  </div>
                )}

                {/* Honeypot field hidden from human users */}
                <input
                  type="text"
                  name="website_hp"
                  tabIndex={-1}
                  autoComplete="off"
                  value={websiteHp}
                  onChange={(e) => setWebsiteHp(e.target.value)}
                  className="hidden"
                  aria-hidden="true"
                />

                <div className="space-y-1">
                  <label htmlFor="trial-name" className="text-xs font-medium text-[var(--text-body)]">
                    Full Name
                  </label>
                  <Input
                    id="trial-name"
                    placeholder="Karthik Sundaram"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                  />
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="space-y-1">
                    <label htmlFor="trial-phone" className="text-xs font-medium text-[var(--text-body)]">
                      Mobile Number
                    </label>
                    <Input
                      id="trial-phone"
                      placeholder="+91 90001 00000"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="trial-age" className="text-xs font-medium text-[var(--text-body)]">
                      Age (18+)
                    </label>
                    <Input
                      id="trial-age"
                      type="number"
                      min={1}
                      max={100}
                      placeholder="26"
                      value={age}
                      onChange={(e) => setAge(e.target.value)}
                    />
                  </div>
                </div>

                <div className="space-y-1">
                  <label htmlFor="trial-goal" className="text-xs font-medium text-[var(--text-body)]">
                    Fitness Goal / Enquiry Type
                  </label>
                  <Select
                    id="trial-goal"
                    value={goal}
                    onChange={(e) => setGoal(e.target.value)}
                  >
                    {SLAM_SERVICES.map((svc) => (
                      <option key={svc} value={svc}>
                        {svc}
                      </option>
                    ))}
                    <option value="Franchise Enquiry">Franchise Enquiry</option>
                  </Select>
                </div>

                <div className="space-y-1">
                  <label htmlFor="trial-location" className="text-xs font-medium text-[var(--text-body)]">
                    Chennai Area or Pincode
                  </label>
                  <Input
                    id="trial-location"
                    placeholder="Kilpauk / 600010"
                    value={location}
                    onChange={(e) => setLocation(e.target.value)}
                  />
                </div>

                <label className="flex items-start gap-2 text-xs text-[var(--muted-foreground)]">
                  <input
                    id="trial-consent"
                    type="checkbox"
                    checked={consent}
                    onChange={(e) => setConsent(e.target.checked)}
                    className="mt-0.5 h-4 w-4 rounded border-[var(--border-input)] text-blue-700"
                  />
                  <span>
                    I consent to receive a trial-booking call from a Chennai studio consultant (see{" "}
                    <Link href="/privacy" className="underline hover:text-slate-900">
                      Privacy Policy
                    </Link>
                    ).
                  </span>
                </label>

                <Button type="submit" className="w-full" disabled={submitting}>
                  <ShieldCheck className="h-4 w-4" />
                  {submitting ? "Submitting..." : "Book My Free Trial"}
                </Button>
              </form>
            )}
          </CardContent>
        </Card>
      </section>

      <footer className="space-y-1 border-t border-[var(--border)] px-4 py-4 text-center text-xs text-[var(--muted-foreground)]">
        <div>{BRAND.disclaimerFooter}</div>
        <div className="flex items-center justify-center gap-3">
          <Link href="/privacy" className="underline hover:text-slate-900">
            Privacy Policy
          </Link>
          <span>·</span>
          <Link href="/terms" className="underline hover:text-slate-900">
            Terms of Service
          </Link>
        </div>
      </footer>
    </main>
  );
}
