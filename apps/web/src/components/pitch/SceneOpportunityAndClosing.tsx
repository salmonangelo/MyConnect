"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  ArrowUpRight,
  Building2,
  Car,
  FileText,
  GraduationCap,
  HeartPulse,
  Layers,
  QrCode,
  X,
} from "lucide-react";
import { FUTURE_TARGET_MARKETS } from "./pitch-data";

export function SceneBiggerOpportunity() {
  const [selectedId, setSelectedId] = useState<string>(FUTURE_TARGET_MARKETS[0].id);
  const active = FUTURE_TARGET_MARKETS.find((m) => m.id === selectedId) ?? FUTURE_TARGET_MARKETS[0];

  const leftMarkets = FUTURE_TARGET_MARKETS.filter((m) => m.id === "healthcare" || m.id === "automotive");
  const rightMarkets = FUTURE_TARGET_MARKETS.filter((m) => m.id === "coaching" || m.id === "franchises");

  const iconMap: Record<string, React.ComponentType<{ className?: string }>> = {
    healthcare: HeartPulse,
    coaching: GraduationCap,
    automotive: Car,
    franchises: Building2,
  };

  return (
    <div
      id="scene-9"
      className="step"
      data-x="-450"
      data-y="2350"
      data-z="-700"
      data-rotate-z="-5"
      data-scale="1.08"
    >
      <div className="relative flex h-full w-full flex-col justify-between py-4">
        <div className="flex items-end justify-between">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3.5 py-1 text-xs font-bold uppercase tracking-widest text-blue-700">
              <Layers className="h-3.5 w-3.5" />
              09 · Future Expansion Markets
            </div>
            <h2 className="mt-1.5 text-4xl font-extrabold tracking-tight text-slate-900">
              Built for fitness.{" "}
              <span className="text-[#2563EB]">Repeatable for every multi-branch business.</span>
            </h2>
          </div>

          <span className="rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-[11px] font-semibold text-slate-600 shadow-xs">
            Future Target Markets (Not Existing Customers)
          </span>
        </div>

        {/* Clean 3-Column Hub-and-Spoke Stage (Zero Overlaps) */}
        <div className="relative flex flex-1 items-center overflow-hidden rounded-[2.2rem] border border-slate-200 bg-white/95 px-8 shadow-[0_24px_60px_-15px_rgba(15,23,42,0.12)]">
          <svg
            viewBox="0 0 1100 420"
            className="pointer-events-none absolute inset-0 h-full w-full"
            preserveAspectRatio="none"
          >
            <g stroke="#2563EB" strokeOpacity="0.28" strokeWidth="3" strokeDasharray="8 8" fill="none" className="anim-beam">
              <line x1="550" y1="210" x2="210" y2="115" />
              <line x1="550" y1="210" x2="890" y2="115" />
              <line x1="550" y1="210" x2="210" y2="305" />
              <line x1="550" y1="210" x2="890" y2="305" />
            </g>
          </svg>

          <div className="relative z-10 grid w-full grid-cols-12 items-center gap-6">
            {/* Left Vertical Pair */}
            <div className="col-span-4 flex flex-col gap-6">
              {leftMarkets.map((m) => {
                const Icon = iconMap[m.id] ?? Building2;
                const isSel = m.id === active.id;
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setSelectedId(m.id)}
                    className={`flex items-center gap-3.5 rounded-2xl border p-4 text-left transition ${
                      isSel
                        ? "border-[#2563EB] bg-[#2563EB] text-white shadow-lg shadow-blue-600/25"
                        : "border-slate-200 bg-slate-50 text-slate-900 hover:border-blue-300"
                    }`}
                  >
                    <Icon className={`h-6 w-6 shrink-0 ${isSel ? "text-white" : "text-[#2563EB]"}`} />
                    <div>
                      <div className="text-sm font-extrabold">{m.title}</div>
                      <div className={`text-[11px] ${isSel ? "text-blue-100" : "text-slate-500"}`}>
                        Future Target Market
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>

            {/* Center SaaS Core */}
            <div className="col-span-4 flex flex-col items-center rounded-3xl border-2 border-[#2563EB] bg-blue-50/90 px-6 py-6 text-center shadow-xl">
              <div className="text-[10px] font-black uppercase tracking-widest text-[#2563EB]">
                Core SaaS Engine
              </div>
              <div className="mt-1.5 text-lg font-extrabold text-slate-900">{active.title}</div>
              <div className="mt-2 font-mono text-[11px] font-semibold leading-relaxed text-blue-800">
                {active.workflow}
              </div>
            </div>

            {/* Right Vertical Pair */}
            <div className="col-span-4 flex flex-col gap-6">
              {rightMarkets.map((m) => {
                const Icon = iconMap[m.id] ?? Building2;
                const isSel = m.id === active.id;
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setSelectedId(m.id)}
                    className={`flex items-center gap-3.5 rounded-2xl border p-4 text-left transition ${
                      isSel
                        ? "border-[#2563EB] bg-[#2563EB] text-white shadow-lg shadow-blue-600/25"
                        : "border-slate-200 bg-slate-50 text-slate-900 hover:border-blue-300"
                    }`}
                  >
                    <Icon className={`h-6 w-6 shrink-0 ${isSel ? "text-white" : "text-[#2563EB]"}`} />
                    <div>
                      <div className="text-sm font-extrabold">{m.title}</div>
                      <div className={`text-[11px] ${isSel ? "text-blue-100" : "text-slate-500"}`}>
                        Future Target Market
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export function SceneClosing() {
  const [summaryOpen, setSummaryOpen] = useState(false);

  return (
    <div
      id="scene-10"
      className="step"
      data-x="2450"
      data-y="1550"
      data-z="2600"
      data-scale="3.2"
    >
      <div className="relative flex h-full w-full items-center justify-between overflow-hidden rounded-[2.6rem] border border-slate-200 bg-white/95 p-10 shadow-[0_40px_110px_-20px_rgba(15,23,42,0.22)]">
        <img
          src="/pitch/images/chennai-skyline.png"
          alt="Chennai skyline"
          className="anim-kenburns pointer-events-none absolute inset-0 h-full w-full object-cover opacity-35"
        />
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-r from-white/95 via-white/80 to-white/35" />

        <svg
          aria-hidden="true"
          viewBox="0 0 1100 620"
          className="pointer-events-none absolute inset-0 h-full w-full opacity-40"
          preserveAspectRatio="none"
        >
          <g stroke="#2563EB" strokeWidth="1.8" strokeDasharray="5 7" fill="none" className="anim-beam">
            <path d="M 80 420 Q 380 180 650 290 T 1020 220" />
            <path d="M 180 510 Q 480 340 740 380 T 980 460" />
          </g>
        </svg>

        {/* Left Story Finale */}
        <div className="relative z-10 max-w-2xl space-y-5">
          <div className="flex items-center gap-3">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#2563EB] shadow-lg shadow-blue-600/25">
              <span className="text-lg font-black text-white">SC</span>
            </div>
            <div>
              <div className="text-sm font-black tracking-wide text-slate-900">SLAM CONNECT</div>
              <div className="text-xs font-medium text-slate-500">StartupTN Interactive Pitch</div>
            </div>
          </div>

          <h2 className="text-5xl font-extrabold leading-[1.04] tracking-tight text-slate-900">
            Every lead matters. <br />
            <span className="text-[#2563EB]">Every conversation counts.</span>
          </h2>

          <p className="text-xl font-semibold text-slate-700">
            Turning enquiries into relationships. Turning branches into one connected business.
          </p>

          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              href="/enquiry"
              className="inline-flex h-11 items-center gap-2 rounded-xl bg-[#2563EB] px-5 text-xs font-extrabold text-white shadow-lg shadow-blue-600/30 hover:bg-blue-700"
            >
              Launch Live Enquiry Demo <ArrowUpRight className="h-4 w-4" />
            </Link>
            <Link
              href="/login"
              className="inline-flex h-11 items-center rounded-xl border border-slate-300 bg-white px-5 text-xs font-bold text-slate-800 hover:border-blue-400"
            >
              Open Command Center
            </Link>
            <button
              type="button"
              onClick={() => setSummaryOpen(true)}
              className="inline-flex h-11 items-center gap-1.5 rounded-xl border border-blue-200 bg-blue-50 px-4 text-xs font-bold text-blue-700"
            >
              <FileText className="h-4 w-4" /> Summary
            </button>
          </div>
        </div>

        {/* Right Team + QR Demo Placeholder */}
        <div className="relative z-10 w-[300px] rounded-3xl border border-slate-200 bg-white/95 p-6 text-center shadow-xl backdrop-blur-xl">
          <div className="text-[11px] font-bold uppercase tracking-widest text-[#2563EB]">
            Team SLAM Connect
          </div>
          <div className="my-4 flex flex-col items-center justify-center rounded-2xl border-2 border-dashed border-blue-300 bg-slate-50 p-5">
            <QrCode className="h-20 w-20 text-[#2563EB]" strokeWidth={1.4} />
            <span className="mt-2 text-xs font-extrabold text-slate-900">Live Demo QR Placeholder</span>
          </div>
          <div className="text-[11px] font-medium text-slate-500">
            Chennai · Verified Working Prototype
          </div>
        </div>
      </div>

      {summaryOpen && (
        <div className="fixed inset-0 z-[90] flex items-center justify-center bg-slate-950/60 p-6 backdrop-blur-sm">
          <div className="w-full max-w-2xl rounded-3xl border border-slate-200 bg-white p-7 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <div className="text-lg font-extrabold text-slate-900">
                Executive Summary — SLAM Connect
              </div>
              <button
                type="button"
                onClick={() => setSummaryOpen(false)}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="mt-4 grid grid-cols-2 gap-3 text-xs text-slate-700">
              <div className="rounded-2xl bg-slate-50 p-4">
                <strong className="block text-[#2563EB]">Problem</strong>
                Multi-branch studios lose ad leads across spreadsheets and personal SIMs.
              </div>
              <div className="rounded-2xl bg-slate-50 p-4">
                <strong className="block text-[#2563EB]">Solution</strong>
                Geo-routing + instant Tamil/English AI calls + warm human handover.
              </div>
              <div className="rounded-2xl bg-slate-50 p-4">
                <strong className="block text-[#2563EB]">Accountability</strong>
                Automated disposition, CSAT capture, follow-up SLA &amp; studio analytics.
              </div>
              <div className="rounded-2xl bg-slate-50 p-4">
                <strong className="block text-[#2563EB]">Expansion</strong>
                Extendable to clinics, coaching centres, dealerships &amp; franchises.
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
