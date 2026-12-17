"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Bot, CheckCircle2, Headphones, Mic, Pause, PhoneCall, Play, UserCheck } from "lucide-react";
import { ILLUSTRATIVE_VOICE_DIALOGUE } from "./pitch-data";

export function SceneAIVoiceAgent() {
  const [isPlaying, setIsPlaying] = useState(true);
  const [turnIdx, setTurnIdx] = useState(0);

  useEffect(() => {
    if (!isPlaying) return;
    const id = window.setInterval(() => {
      setTurnIdx((p) => (p + 1) % ILLUSTRATIVE_VOICE_DIALOGUE.length);
    }, 2800);
    return () => window.clearInterval(id);
  }, [isPlaying]);

  const currentTurn = ILLUSTRATIVE_VOICE_DIALOGUE[turnIdx];
  const bars = [26, 48, 82, 54, 96, 62, 88, 42, 92, 68, 52, 86, 44, 72, 34, 60];

  return (
    <div
      id="scene-5"
      className="step"
      data-x="5800"
      data-y="1450"
      data-z="250"
      data-rotate-y="18"
      data-scale="1"
    >
      <div className="relative flex h-full w-full flex-col items-center justify-between overflow-hidden rounded-[2.5rem] border border-slate-200 bg-white p-8 text-center shadow-[0_28px_70px_-15px_rgba(15,23,42,0.14)]">
        <div
          aria-hidden="true"
          className="anim-blob pointer-events-none absolute left-1/2 top-1/2 h-[380px] w-[380px] -translate-x-1/2 -translate-y-1/2 bg-blue-400/18 blur-[95px]"
        />

        {/* Top Headline */}
        <div className="relative z-10 flex w-full items-center justify-between">
          <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3.5 py-1 text-xs font-bold uppercase tracking-widest text-blue-700">
            <Mic className="h-3.5 w-3.5" />
            05 · Live Multilingual AI Voice
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setIsPlaying((p) => !p)}
              className="inline-flex h-9 items-center gap-1.5 rounded-full bg-[#2563EB] px-4 text-xs font-extrabold text-white shadow-md shadow-blue-600/25 hover:bg-blue-700"
            >
              {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5 fill-current" />}
              {isPlaying ? "Pause Voice" : "Play Voice"}
            </button>
            <Link
              href="/ai-voice"
              className="inline-flex h-9 items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-4 text-xs font-bold text-slate-800 hover:border-blue-300"
            >
              <PhoneCall className="h-3.5 w-3.5 text-[#2563EB]" />
              Live Console
            </Link>
          </div>
        </div>

        {/* Center Voice Orb + Waveform */}
        <div className="relative z-10 flex flex-col items-center gap-5">
          <div className="relative flex items-center justify-center">
            <span
              aria-hidden="true"
              className="anim-pulse-ring absolute h-44 w-44 rounded-full border-2 border-blue-500/35"
            />
            <span
              aria-hidden="true"
              className="anim-orbit absolute h-48 w-48 rounded-full border border-dashed border-emerald-500/40"
            />
            <img
              src="/pitch/images/ai-assistant-avatar.png"
              alt="SLAM AI Voice Avatar"
              className="relative h-32 w-32 rounded-full object-cover shadow-xl ring-4 ring-[#2563EB]"
            />
          </div>

          {/* Fluid Equalizer */}
          <div className="flex h-12 items-center gap-1.5">
            {bars.map((h, i) => (
              <span
                key={i}
                className="w-1.5 origin-center rounded-full bg-gradient-to-t from-[#2563EB] to-[#10B981]"
                style={{
                  height: `${h}%`,
                  animation: isPlaying
                    ? `pitchWaveBar ${0.7 + (i % 5) * 0.16}s ease-in-out ${i * 60}ms infinite`
                    : "none",
                }}
              />
            ))}
          </div>
        </div>

        {/* Floating Cinema Subtitle Card */}
        <div className="relative z-10 w-full max-w-3xl space-y-3">
          <div className="rounded-3xl border border-slate-200 bg-slate-50/95 px-7 py-5 shadow-md">
            <div className="mb-1 flex items-center justify-center gap-2 text-xs font-bold uppercase tracking-wider text-[#2563EB]">
              {currentTurn.speaker === "ai" ? (
                <Bot className="h-3.5 w-3.5" />
              ) : (
                <span className="h-2 w-2 rounded-full bg-emerald-500" />
              )}
              <span>
                {currentTurn.speakerLabel} · {currentTurn.languageTag} (Illustrative)
              </span>
            </div>
            <div className="text-2xl font-extrabold leading-snug text-slate-900">
              &ldquo;{currentTurn.text}&rdquo;
            </div>
            <div className="mt-1 text-xs font-medium text-slate-500">
              {currentTurn.englishMeaning}
            </div>
          </div>

          <div className="flex items-center justify-center gap-2">
            {ILLUSTRATIVE_VOICE_DIALOGUE.map((t, idx) => (
              <button
                key={t.id}
                type="button"
                onClick={() => {
                  setIsPlaying(false);
                  setTurnIdx(idx);
                }}
                className={`h-2 rounded-full transition-all ${
                  idx === turnIdx ? "w-8 bg-[#2563EB]" : "w-2.5 bg-slate-300"
                }`}
                aria-label={`Subtitle turn ${idx + 1}`}
              />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

export function SceneHumanTakeover() {
  const [transferred, setTransferred] = useState(true);

  return (
    <div
      id="scene-6"
      className="step"
      data-x="5800"
      data-y="3150"
      data-z="-300"
      data-rotate-z="-8"
      data-scale="1"
    >
      <div className="relative flex h-full w-full flex-col justify-between py-4">
        <div className="flex items-end justify-between">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3.5 py-1 text-xs font-bold uppercase tracking-widest text-blue-700">
              <Headphones className="h-3.5 w-3.5" />
              06 · Human Takeover
            </div>
            <h2 className="mt-2 text-4xl font-extrabold tracking-tight text-slate-900 xl:text-5xl">
              AI handles the scale.{" "}
              <span className="text-[#2563EB]">Humans build the relationship.</span>
            </h2>
          </div>

          <button
            type="button"
            onClick={() => setTransferred((v) => !v)}
            className="rounded-full border border-blue-200 bg-white px-5 py-2.5 text-xs font-bold text-[#2563EB] shadow-sm transition hover:bg-[#2563EB] hover:text-white"
          >
            {transferred ? "Replay Handover" : "Trigger Handover →"}
          </button>
        </div>

        {/* Clean 3-Column Handover Stage */}
        <div className="relative flex flex-1 items-center justify-between gap-6">
          <svg
            viewBox="0 0 1100 320"
            className="pointer-events-none absolute inset-0 h-full w-full"
            preserveAspectRatio="none"
          >
            <path
              d="M 240 160 C 430 45, 670 275, 860 160"
              fill="none"
              stroke={transferred ? "#2563EB" : "#CBD5E1"}
              strokeOpacity="0.45"
              strokeWidth="4"
              strokeDasharray="10 8"
              className="anim-beam"
            />
          </svg>

          <div className="relative z-10 flex w-[270px] flex-col items-center rounded-[2rem] border border-slate-200 bg-white/95 p-6 text-center shadow-xl">
            <img
              src="/pitch/images/ai-assistant-avatar.png"
              alt="AI Assistant"
              className="h-24 w-24 rounded-full object-cover ring-4 ring-blue-100"
            />
            <div className="mt-3 text-base font-extrabold text-slate-900">AI Responder</div>
            <div className="mt-1 rounded-full bg-blue-50 px-3 py-0.5 text-[11px] font-bold text-blue-700">
              Qualified in Tamil
            </div>
          </div>

          <div
            className={`relative z-10 w-[340px] rounded-[2rem] border bg-white p-5 transition-all duration-500 ${
              transferred
                ? "scale-105 border-blue-500 shadow-[0_24px_60px_-10px_rgba(37,99,235,0.22)]"
                : "border-slate-200 shadow-lg"
            }`}
          >
            <div className="mb-3 flex items-center justify-between text-[11px] font-bold uppercase tracking-wider text-[#2563EB]">
              <span>Instant Context Sync</span>
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            </div>
            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-2.5">
                <span className="block text-[10px] text-slate-500">Lead</span>
                <strong className="text-slate-900">Arjun K.</strong>
              </div>
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-2.5">
                <span className="block text-[10px] text-slate-500">Branch</span>
                <strong className="text-[#2563EB]">Kilpauk</strong>
              </div>
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-2.5">
                <span className="block text-[10px] text-slate-500">Goal</span>
                <strong className="text-slate-900">Weight Loss</strong>
              </div>
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-2.5">
                <span className="block text-[10px] text-slate-500">Slot</span>
                <strong className="text-slate-900">Morning</strong>
              </div>
            </div>
          </div>

          <div
            className={`relative z-10 flex w-[270px] flex-col items-center rounded-[2rem] border bg-white p-6 text-center transition-all duration-500 ${
              transferred
                ? "border-emerald-500 shadow-[0_24px_60px_-10px_rgba(16,185,129,0.22)]"
                : "border-slate-200 shadow-lg"
            }`}
          >
            <img
              src="/pitch/images/human-consultant.png"
              alt="Human Consultant Aravind"
              className="h-24 w-24 rounded-full object-cover ring-4 ring-emerald-100"
            />
            <div className="mt-3 flex items-center gap-1.5 text-base font-extrabold text-slate-900">
              <UserCheck className="h-4 w-4 text-emerald-600" /> Aravind K.
            </div>
            <div className="mt-1 rounded-full bg-emerald-50 px-3 py-0.5 text-[11px] font-bold text-emerald-700">
              Kilpauk Studio Consultant
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
