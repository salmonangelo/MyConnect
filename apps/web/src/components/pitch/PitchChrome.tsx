"use client";

import React from "react";
import Link from "next/link";
import {
  ChevronLeft,
  ChevronRight,
  Maximize2,
  Minimize2,
  Play,
  Sparkles,
  EyeOff,
  Eye,
} from "lucide-react";
import { PITCH_SCENES } from "./pitch-data";

interface PitchChromeProps {
  activeIndex: number;
  onSelectScene: (index: number) => void;
  isPresentationMode: boolean;
  onTogglePresentationMode: () => void;
  reducedMotion: boolean;
  onToggleReducedMotion: () => void;
  isAutoPlaying: boolean;
  onToggleAutoPlay: () => void;
  elapsedSeconds: number;
}

function formatTimer(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export function PitchChrome({
  activeIndex,
  onSelectScene,
  isPresentationMode,
  onTogglePresentationMode,
  reducedMotion,
  onToggleReducedMotion,
  isAutoPlaying,
  onToggleAutoPlay,
  elapsedSeconds,
}: PitchChromeProps) {
  const current = PITCH_SCENES[activeIndex] ?? PITCH_SCENES[0];
  const progressPct = ((activeIndex + 1) / PITCH_SCENES.length) * 100;

  if (isPresentationMode) {
    return (
      <button
        type="button"
        onClick={onTogglePresentationMode}
        title="Exit presentation mode (Esc or F)"
        className="fixed right-4 top-4 z-50 inline-flex items-center gap-1.5 rounded-full border border-slate-200/80 bg-white/80 px-3 py-1.5 text-xs font-semibold text-slate-700 opacity-0 shadow-sm backdrop-blur-md transition-opacity hover:opacity-100 focus:opacity-100"
      >
        <Minimize2 className="h-3.5 w-3.5 text-[#2563EB]" />
        <span>Exit (Esc)</span>
      </button>
    );
  }

  return (
    <>
      {/* Top Light Glass HUD */}
      <header className="fixed inset-x-0 top-0 z-50 border-b border-slate-200/80 bg-white/85 backdrop-blur-xl">
        <div className="mx-auto flex h-14 max-w-[1440px] items-center justify-between px-4 sm:px-8">
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#2563EB] shadow-sm shadow-blue-600/25">
              <span className="text-xs font-extrabold tracking-tight text-white">MC</span>
            </div>
            <div className="flex items-baseline gap-2">
              <span className="text-sm font-extrabold tracking-wide text-slate-900">MyConnect</span>
              <span className="hidden text-xs font-medium text-slate-500 sm:inline">
                · The Orchestrators
              </span>
            </div>
          </div>

          <div className="hidden items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3.5 py-1 text-xs md:flex">
            <span className="font-mono font-bold text-[#2563EB]">{current.number}</span>
            <span className="text-slate-400">/</span>
            <span className="text-slate-500">{String(PITCH_SCENES.length).padStart(2, "0")}</span>
            <span className="mx-1 text-slate-300">|</span>
            <span className="font-semibold text-slate-800">{current.shortTitle}</span>
            <span className="ml-1 rounded-full bg-white px-2 py-0.5 text-[10px] font-medium text-slate-500 shadow-xs">
              {current.act}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <span
              className="hidden rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 font-mono text-xs text-slate-600 lg:inline-flex"
              title="Presentation Pace Timer (Target: 5–7 min)"
            >
              {formatTimer(elapsedSeconds)}
            </span>

            <button
              type="button"
              onClick={onToggleAutoPlay}
              className={`inline-flex h-8 items-center gap-1.5 rounded-lg border px-2.5 text-xs font-bold transition ${
                isAutoPlaying
                  ? "border-blue-600 bg-blue-50 text-blue-700"
                  : "border-slate-200 bg-white text-slate-700 hover:border-blue-300 hover:text-blue-700"
              }`}
              title="Auto-Play Cinema Film Mode"
            >
              <Play className={`h-3 w-3 ${isAutoPlaying ? "fill-current" : ""}`} />
              <span>{isAutoPlaying ? "Playing" : "Auto Cinema"}</span>
            </button>

            <button
              type="button"
              onClick={onToggleReducedMotion}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 transition hover:border-blue-300"
              title={reducedMotion ? "Enable animations" : "Reduce motion"}
            >
              {reducedMotion ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
              <span className="hidden xl:inline">{reducedMotion ? "Static" : "Motion"}</span>
            </button>

            <button
              type="button"
              onClick={onTogglePresentationMode}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 transition hover:border-blue-300"
              title="Toggle Fullscreen Presentation Mode"
            >
              {isPresentationMode ? (
                <Minimize2 className="h-3.5 w-3.5 text-[#2563EB]" />
              ) : (
                <Maximize2 className="h-3.5 w-3.5" />
              )}
              <span className="hidden sm:inline">
                {isPresentationMode ? "Exit Stage" : "Present"}
              </span>
            </button>

            <Link
              href="/enquiry"
              className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[#2563EB] px-3 text-xs font-bold text-white shadow-sm shadow-blue-600/25 transition hover:bg-blue-700"
            >
              <Play className="h-3 w-3 fill-current" />
              <span>Live Product</span>
            </Link>
          </div>
        </div>
        <div className="h-[2.5px] w-full bg-slate-100">
          <div
            className="h-full bg-gradient-to-r from-[#2563EB] via-[#0EA5E9] to-[#10B981] transition-all duration-500"
            style={{ width: `${progressPct}%` }}
          />
        </div>
      </header>

      {/* Bottom Floating Navigation Dock */}
      <nav
        aria-label="Scene navigation"
        className="fixed bottom-4 left-1/2 z-50 flex -translate-x-1/2 items-center gap-2 rounded-2xl border border-slate-200/90 bg-white/92 px-3 py-2 shadow-[0_12px_35px_-8px_rgba(15,23,42,0.18)] backdrop-blur-xl"
      >
        <button
          type="button"
          onClick={() => onSelectScene(Math.max(0, activeIndex - 1))}
          disabled={activeIndex === 0}
          className="inline-flex h-8 w-8 items-center justify-center rounded-xl border border-slate-200 bg-slate-50 text-slate-700 transition hover:border-blue-300 disabled:opacity-35"
          aria-label="Previous scene"
        >
          <ChevronLeft className="h-4 w-4" />
        </button>

        <div className="flex items-center gap-1.5 px-1">
          {PITCH_SCENES.map((scene, idx) => {
            const active = idx === activeIndex;
            return (
              <button
                key={scene.id}
                type="button"
                onClick={() => onSelectScene(idx)}
                title={`${scene.number}. ${scene.shortTitle}`}
                aria-label={`Jump to scene ${scene.number}: ${scene.shortTitle}`}
                className={`group relative flex h-7 items-center justify-center rounded-full transition-all ${
                  active
                    ? "bg-[#2563EB] px-3 text-[11px] font-bold text-white shadow-sm shadow-blue-600/25"
                    : "w-2.5 bg-slate-300 hover:bg-slate-400"
                }`}
              >
                {active ? `${scene.number} · ${scene.shortTitle}` : null}
              </button>
            );
          })}
        </div>

        <button
          type="button"
          onClick={() => onSelectScene(Math.min(PITCH_SCENES.length - 1, activeIndex + 1))}
          disabled={activeIndex === PITCH_SCENES.length - 1}
          className="inline-flex h-8 w-8 items-center justify-center rounded-xl border border-slate-200 bg-slate-50 text-slate-700 transition hover:border-blue-300 disabled:opacity-35"
          aria-label="Next scene"
        >
          <ChevronRight className="h-4 w-4" />
        </button>

        <span className="hidden items-center gap-1 border-l border-slate-200 pl-2 text-[10px] font-medium text-slate-500 md:inline-flex">
          <Sparkles className="h-3 w-3 text-[#2563EB]" />
          Scroll or Keys ← →
        </span>
      </nav>
    </>
  );
}
