"use client";

import React, { useEffect, useState } from "react";
import { AlertCircle, Check, Sparkles, TrendingUp, Zap } from "lucide-react";
import {
  COMPETITOR_MATRIX,
  MARKET_RINGS,
  PRICING_PLANS,
  REVENUE_PROJECTION,
  UNIT_ECONOMICS_SEGMENTS,
} from "./pitch-data";

export function SceneIntelligence() {
  return (
    <div id="scene-9" className="step" data-x="1450" data-y="2900" data-z="0" data-rotate-y="-8" data-scale="1">
      <div className="mx-auto grid w-full max-w-[1280px] grid-cols-1 items-center gap-8 lg:grid-cols-12">
      {/* Left: Narrative */}
      <div className="space-y-5 lg:col-span-5">
        <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3.5 py-1 text-xs font-semibold uppercase tracking-widest text-[#2563EB]">
          <span>09 · Differentiation &amp; Research</span>
        </div>

        <h2 className="text-3xl font-extrabold leading-[1.08] tracking-tight text-slate-900 sm:text-5xl">
          Not just a dialer.{" "}
          <span className="text-[#2563EB]">End-to-end conversation intelligence.</span>
        </h2>

        <p className="text-base leading-relaxed text-slate-600">
          We connect the entire journey — from enquiry to assignment, call to follow-up, and
          follow-up to management visibility — while applying research-backed AI matching.
        </p>

        {/* Mandatory Research Disclaimer from pitch.md Slide 14 */}
        <div className="rounded-2xl border border-amber-200 bg-amber-50/90 p-4 text-xs leading-relaxed text-amber-950">
          <div className="mb-1 flex items-center gap-1.5 font-extrabold uppercase tracking-wider text-amber-800">
            <AlertCircle className="h-4 w-4 shrink-0" />
            Research Citation Disclaimer
          </div>
          These are <strong>research-reported results</strong>, not results measured by SLAM
          Connect. They show the potential of applying intelligent conversation understanding and
          faster answers to business communication.
        </div>
      </div>

      {/* Right: 2 Research Metric Cards + Connected Flow */}
      <div className="space-y-4 lg:col-span-7">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div
            className="rounded-3xl border border-blue-200 bg-white p-6 shadow-lg transition-all duration-500"
          >
            <div className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-3 py-1 text-[11px] font-bold text-[#2563EB]">
              <Sparkles className="h-3.5 w-3.5" />
              Published Research Study
            </div>
            <div className="mt-4 flex items-baseline gap-2">
              <span className="text-2xl font-bold text-slate-400 line-through">72%</span>
              <span className="text-4xl font-extrabold text-[#2563EB]">→ 85%</span>
            </div>
            <div className="mt-2 text-sm font-bold text-slate-900">
              Topic Matching Accuracy
            </div>
            <p className="mt-1 text-xs leading-relaxed text-slate-600">
              AI-based matching identified customer-call topics more accurately than traditional
              keyword-based methods in a reported research study.
            </p>
          </div>

          <div
            className="rounded-3xl border border-emerald-200 bg-white p-6 shadow-lg transition-all delay-150 duration-500"
          >
            <div className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-[11px] font-bold text-emerald-700">
              <Zap className="h-3.5 w-3.5" />
              Production Case Study
            </div>
            <div className="mt-4 text-4xl font-extrabold text-emerald-700">7,391</div>
            <div className="mt-2 text-sm font-bold text-slate-900">
              Unnecessary Knowledge Searches Avoided
            </div>
            <p className="mt-1 text-xs leading-relaxed text-slate-600">
              Reported in 2 days — saving approximately <strong>$133</strong> and{" "}
              <strong>12.3 hours</strong> of waiting time during live support interactions.
            </p>
          </div>
        </div>

        <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-md">
          <div className="text-xs font-extrabold uppercase tracking-wider text-slate-500">
            Why SLAM Connect Connects Everything
          </div>
          <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            {[
              "1. Instant Enquiry Capture",
              "2. Location + Load Routing",
              "3. AI Voice + Human Handover",
              "4. Trackable SLA Follow-Ups",
            ].map((step) => (
              <div
                key={step}
                className="rounded-xl border border-blue-100 bg-blue-50/60 px-3 py-2.5 text-xs font-bold text-slate-800"
              >
                {step}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
    </div>
  );
}

export function SceneBusinessModel({ active }: { active: boolean }) {
  const [drawDonut, setDrawDonut] = useState(false);

  useEffect(() => {
    if (!active) {
      setDrawDonut(false);
      return;
    }
    const t = window.setTimeout(() => setDrawDonut(true), 220);
    return () => window.clearTimeout(t);
  }, [active]);

  const radius = 38;
  const circumference = 2 * Math.PI * radius;
  let cumulative = 0;

  return (
    <div id="scene-10" className="step" data-x="-600" data-y="2900" data-z="-160" data-rotate-y="6" data-scale="1.05">
      <div className="mx-auto w-full max-w-[1280px] space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3.5 py-1 text-xs font-semibold uppercase tracking-widest text-[#2563EB]">
            <span>10 · Business Model &amp; Unit Economics</span>
          </div>
          <h2 className="mt-2 text-2xl font-extrabold tracking-tight text-slate-900 sm:text-3xl">
            Recover lost revenue for{" "}
            <span className="text-[#2563EB]">multi-branch fitness chains</span>
          </h2>
        </div>
        <div className="rounded-full border border-blue-200 bg-white px-3.5 py-1.5 text-xs font-bold text-slate-700 shadow-sm">
          Telephony: <span className="text-[#2563EB]">Cost + 15%</span> · AI Add-on:{" "}
          <span className="text-[#2563EB]">₹1,499/mo</span> · Onboarding: Growth{" "}
          <span className="text-[#2563EB]">₹9,999</span> / Chain{" "}
          <span className="text-[#2563EB]">₹24,999</span>
        </div>
      </div>

      {/* Top Grid: Pricing + Unit Economics Donut + Market/Revenue */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Pricing + Unit Economics (7 cols) */}
        <div className="space-y-4 lg:col-span-7">
          {/* 3 Pricing Tiers */}
          <div className="grid grid-cols-3 gap-3">
            {PRICING_PLANS.map((plan) => (
              <div
                key={plan.name}
                className={`rounded-2xl border p-3.5 shadow-sm ${
                  plan.hot
                    ? "border-[#1955E8] bg-gradient-to-br from-[#2868F0] to-[#1237D8] text-white shadow-blue-600/25"
                    : "border-slate-200 bg-white text-slate-900"
                }`}
              >
                <div className="text-xs font-extrabold">{plan.name}</div>
                <div className="mt-1 text-2xl font-extrabold tracking-tight">
                  {plan.price}
                  <span
                    className={`ml-1 text-[10px] font-semibold ${
                      plan.hot ? "text-blue-100" : "text-slate-500"
                    }`}
                  >
                    /studio/mo
                  </span>
                </div>
                <ul className="mt-2 space-y-1 text-[11px] font-semibold">
                  {plan.features.map((feat) => (
                    <li key={feat} className="flex items-center gap-1.5">
                      <Check
                        className={`h-3 w-3 shrink-0 ${plan.hot ? "text-white" : "text-[#1955E8]"}`}
                      />
                      <span>{feat}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>

          {/* Unit Economics Card */}
          <div className="grid grid-cols-1 items-center gap-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-12">
            <div className="relative mx-auto h-36 w-36 sm:col-span-4">
              <svg viewBox="0 0 100 100" className="h-full w-full -rotate-90">
                {UNIT_ECONOMICS_SEGMENTS.map((seg) => {
                  const len = (seg.value / 4999) * circumference;
                  const offset = -cumulative;
                  cumulative += len;
                  return (
                    <circle
                      key={seg.label}
                      cx="50"
                      cy="50"
                      r={radius}
                      fill="none"
                      stroke={seg.color}
                      strokeWidth="15"
                      strokeDasharray={`${Math.max(len - 1.2, 1)} ${circumference}`}
                      strokeDashoffset={drawDonut ? offset : circumference}
                      style={{ transition: "stroke-dashoffset 0.9s ease-out" }}
                    />
                  );
                })}
              </svg>
              <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
                <span className="text-lg font-extrabold text-[#1955E8]">₹4,999</span>
                <span className="text-[10px] font-semibold text-slate-500">Growth / mo</span>
              </div>
            </div>

            <div className="space-y-2.5 sm:col-span-8">
              <div className="grid grid-cols-3 gap-2 text-center">
                <div className="rounded-xl bg-[#1955E8] p-2 text-white">
                  <div className="text-lg font-extrabold">₹4,999</div>
                  <div className="text-[10px] font-semibold text-blue-100">Revenue</div>
                </div>
                <div className="rounded-xl border border-blue-200 bg-blue-50 p-2">
                  <div className="text-lg font-extrabold text-[#1955E8]">₹3,049</div>
                  <div className="text-[10px] font-semibold text-slate-600">Gross Profit</div>
                </div>
                <div className="rounded-xl border border-blue-200 bg-blue-50 p-2">
                  <div className="text-lg font-extrabold text-[#1955E8]">5.1x</div>
                  <div className="text-[10px] font-semibold text-slate-600">LTV : CAC</div>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2 text-center text-xs">
                <div className="rounded-lg border border-slate-200 bg-slate-50 px-2 py-1.5">
                  <div className="font-extrabold text-slate-900">₹20,000</div>
                  <div className="text-[10px] text-slate-500">CAC</div>
                </div>
                <div className="rounded-lg border border-slate-200 bg-slate-50 px-2 py-1.5">
                  <div className="font-extrabold text-slate-900">6.6 mo</div>
                  <div className="text-[10px] text-slate-500">Payback</div>
                </div>
                <div className="rounded-lg border border-slate-200 bg-slate-50 px-2 py-1.5">
                  <div className="font-extrabold text-slate-900">₹1.02 L</div>
                  <div className="text-[10px] text-slate-500">LTV (3% churn)</div>
                </div>
              </div>

              <div className="flex flex-wrap gap-1.5">
                {UNIT_ECONOMICS_SEGMENTS.map((seg) => (
                  <span
                    key={seg.label}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-bold text-slate-700"
                  >
                    <span
                      className="h-2 w-2 rounded-full"
                      style={{ backgroundColor: seg.color }}
                    />
                    {seg.pct}% {seg.label}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>

        {/* Market & 3-Year Revenue Projection (5 cols) */}
        <div className="space-y-4 lg:col-span-5">
          {/* TAM / SAM / SOM */}
          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="mb-2 text-xs font-extrabold uppercase tracking-wider text-slate-500">
              Market Sizing (TAM / SAM / SOM Estimates)
            </div>
            <div className="grid grid-cols-3 gap-2">
              {MARKET_RINGS.map((m) => (
                <div
                  key={m.key}
                  className="rounded-xl border border-slate-200 bg-slate-50 p-2.5"
                  style={{ borderTop: `4px solid ${m.color}` }}
                >
                  <div className="text-[10px] font-extrabold uppercase text-slate-500">{m.key}</div>
                  <div className="mt-0.5 text-sm font-extrabold text-slate-900">{m.figure}</div>
                  <div className="text-[10px] font-medium text-slate-600">{m.label}</div>
                </div>
              ))}
            </div>
          </div>

          {/* 3-Year Revenue Bars */}
          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="mb-3 flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wider text-slate-500">
                <TrendingUp className="h-3.5 w-3.5 text-[#1955E8]" />
                3-Year Revenue Projection
              </span>
              <span className="rounded-full bg-blue-50 px-2.5 py-0.5 text-[10px] font-bold text-[#1955E8]">
                1,200 studios by Y3
              </span>
            </div>
            <div className="grid h-32 grid-cols-3 items-end gap-4 px-2">
              {REVENUE_PROJECTION.map((r) => (
                <div key={r.year} className="flex h-full flex-col items-center justify-end text-center">
                  <div className="mb-1 text-xs font-extrabold text-slate-900">{r.amount}</div>
                  <div
                    className="w-12 rounded-t-xl bg-gradient-to-t from-[#1955E8] to-[#60A5FA] transition-all duration-700"
                    style={{ height: drawDonut ? `${Math.max(r.heightPct * 0.72, 14)}%` : "8%" }}
                  />
                  <div className="mt-1.5 text-[11px] font-extrabold text-slate-900">{r.year}</div>
                  <div className="text-[10px] font-medium text-slate-500">{r.studios}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Bottom Competitor Comparison */}
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5">
        {COMPETITOR_MATRIX.map((c) => (
          <div
            key={c.name}
            className={`rounded-2xl border p-3 ${
              c.us
                ? "border-[#1955E8] bg-gradient-to-br from-[#2868F0] to-[#1237D8] text-white shadow-md"
                : "border-slate-200 bg-white text-slate-900"
            }`}
          >
            <div className="text-xs font-extrabold">{c.name}</div>
            <div className={`text-[10px] ${c.us ? "text-blue-100" : "text-slate-500"}`}>
              {c.type}
            </div>
            <div className="mt-2 flex gap-1 text-[11px]">
              {["🎯", "📞", "👥", "📊"].map((ic, idx) => (
                <span
                  key={ic}
                  className={`flex h-6 w-6 items-center justify-center rounded-lg ${
                    c.scores[idx]
                      ? c.us
                        ? "bg-white text-slate-900"
                        : "bg-blue-50 text-[#1955E8]"
                      : "bg-slate-100 opacity-30 grayscale"
                  }`}
                >
                  {ic}
                </span>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
    </div>
  );
}
