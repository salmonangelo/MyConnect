"use client";

import React from "react";
import {
  ArrowRight,
  Bot,
  Building2,
  CheckCircle2,
  Clock,
  FileText,
  Hotel,
  KeyRound,
  PhoneCall,
  PhoneOff,
  Sparkles,
  Stethoscope,
  UserCheck,
} from "lucide-react";

const SLIDE_CARD =
  "relative flex h-[720px] w-[1280px] flex-col justify-between overflow-hidden rounded-[32px] border border-slate-200/90 bg-white/95 p-10 shadow-[0_24px_60px_-15px_rgba(37,99,235,0.16)]";

export function Slide06StoryPeakInterest() {
  return (
    <section
      id="scene-6"
      className="step"
      data-x="8000"
      data-y="0"
      data-z="-120"
      data-rotate-y="-8"
      data-scale="1"
    >
      <div className={SLIDE_CARD}>
        <div className="flex items-center justify-between">
          <div>
            <span className="text-xs font-bold uppercase tracking-widest text-blue-600">
              06 · Story 2: Peak Interest
            </span>
            <h2 className="mt-1 text-4xl font-extrabold tracking-tight text-slate-900">
              Reach the customer while interest is hot
            </h2>
          </div>
          <span className="rounded-full border border-amber-300 bg-amber-100 px-3.5 py-1 text-xs font-bold text-amber-800">
            Next phase: AI Call
          </span>
        </div>

        <div className="grid grid-cols-11 items-stretch gap-6">
          {/* Before */}
          <div className="col-span-5 flex flex-col justify-between rounded-3xl border border-rose-200 bg-rose-50/50 p-6">
            <span className="w-fit rounded-full bg-rose-600 px-3 py-1 text-xs font-bold text-white">
              Before
            </span>
            <div className="my-4 flex flex-col items-center justify-center space-y-4 rounded-2xl bg-white p-6 text-center shadow-sm">
              <div className="flex items-center gap-4">
                <PhoneOff className="h-12 w-12 text-slate-400" />
                <Clock className="h-12 w-12 text-rose-500" />
              </div>
              <div className="text-lg font-bold text-slate-800">Phone silent. Clock ticking.</div>
              <p className="text-xs text-slate-500">
                The customer waits hours or days for someone to notice the sheet.
              </p>
            </div>
            <div className="text-xs font-semibold text-rose-700">Interest cools down fast.</div>
          </div>

          <div className="col-span-1 flex items-center justify-center">
            <div className="h-full w-px bg-slate-200" />
          </div>

          {/* After */}
          <div className="col-span-5 flex flex-col justify-between rounded-3xl border border-emerald-200 bg-emerald-50/50 p-6">
            <div className="flex items-center justify-between">
              <span className="rounded-full bg-emerald-600 px-3 py-1 text-xs font-bold text-white">
                After
              </span>
              <span className="rounded-full border border-amber-300 bg-amber-100 px-2.5 py-0.5 text-[11px] font-bold text-amber-800">
                Next phase
              </span>
            </div>

            <div className="my-4 space-y-3 rounded-2xl bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between rounded-xl bg-blue-50 px-4 py-2.5">
                <div className="flex items-center gap-2 text-sm font-bold text-blue-800">
                  <Bot className="h-5 w-5 text-blue-600" />
                  Ringing within 1–2 minutes
                </div>
                <PhoneCall className="h-4 w-4 text-emerald-600" />
              </div>
              <div className="space-y-1.5 rounded-xl border border-slate-200 p-3 text-xs">
                <div className="font-bold text-slate-800">Profile card filling live:</div>
                <div className="text-slate-600">• Goal: Weight Loss</div>
                <div className="text-slate-600">• Preferred Time: Evening 7 PM</div>
                <div className="text-slate-600">• Area: Kilpauk</div>
              </div>
            </div>

            <div className="text-xs font-semibold text-emerald-800">
              AI qualifies naturally while the customer is still thinking about joining.
            </div>
          </div>
        </div>

        <div className="border-t border-slate-100 pt-4 text-xs text-slate-400">
          06 · Story 2: Peak Interest · Instant qualification without manual dialing
        </div>
      </div>
    </section>
  );
}

export function Slide07StoryInformedCaller() {
  return (
    <section
      id="scene-7"
      className="step"
      data-x="9600"
      data-y="0"
      data-z="-240"
      data-rotate-y="-14"
      data-scale="1"
    >
      <div className={SLIDE_CARD}>
        <div>
          <span className="text-xs font-bold uppercase tracking-widest text-blue-600">
            07 · Story 3: Informed Caller
          </span>
          <h2 className="mt-1 text-4xl font-extrabold tracking-tight text-slate-900">
            Human consultants start informed, not blind
          </h2>
        </div>

        <div className="grid grid-cols-11 items-stretch gap-6">
          {/* Before */}
          <div className="col-span-5 flex flex-col justify-between rounded-3xl border border-rose-200 bg-rose-50/50 p-6">
            <span className="w-fit rounded-full bg-rose-600 px-3 py-1 text-xs font-bold text-white">
              Before
            </span>
            <div className="my-4 space-y-3 rounded-2xl border border-rose-200 bg-white p-5 shadow-sm">
              <div className="text-xs font-bold uppercase text-slate-400">Blind Lead Card</div>
              <div className="text-lg font-bold text-slate-900">Arjun</div>
              <div className="rounded-lg bg-slate-100 px-3 py-2 text-sm text-slate-500">
                Goal: &ldquo;Fitness&rdquo; (vague)
              </div>
              <p className="text-xs italic text-rose-700">
                Caller repeats basic questions the customer already tried to answer.
              </p>
            </div>
            <div className="text-xs font-semibold text-rose-700">Slow, repetitive cold call.</div>
          </div>

          <div className="col-span-1 flex items-center justify-center">
            <div className="h-full w-px bg-slate-200" />
          </div>

          {/* After */}
          <div className="col-span-5 flex flex-col justify-between rounded-3xl border border-emerald-200 bg-emerald-50/50 p-6">
            <span className="w-fit rounded-full bg-emerald-600 px-3 py-1 text-xs font-bold text-white">
              After
            </span>
            <div className="my-4 space-y-2.5 rounded-2xl border border-emerald-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between">
                <div className="text-xs font-bold uppercase text-emerald-700">Full Lead Card</div>
                <UserCheck className="h-4 w-4 text-emerald-600" />
              </div>
              <div className="text-lg font-bold text-slate-900">Arjun · +91 98•••• ••••</div>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div className="rounded-lg bg-blue-50 px-3 py-2">
                  <span className="text-slate-500">Goal:</span> <strong>Weight Loss</strong>
                </div>
                <div className="rounded-lg bg-blue-50 px-3 py-2">
                  <span className="text-slate-500">Area:</span> <strong>Kilpauk</strong>
                </div>
                <div className="rounded-lg bg-blue-50 px-3 py-2">
                  <span className="text-slate-500">Time:</span> <strong>7 PM Evenings</strong>
                </div>
                <div className="rounded-lg bg-blue-50 px-3 py-2">
                  <span className="text-slate-500">Worries:</span> <strong>Beginner knee pain</strong>
                </div>
              </div>
            </div>
            <div className="text-xs font-semibold text-emerald-800">
              Confident consultant closes the trial booking in 90 seconds.
            </div>
          </div>
        </div>

        <div className="border-t border-slate-100 pt-4 text-xs text-slate-400">
          07 · Story 3: Informed Caller · AI prepares the conversation for the human
        </div>
      </div>
    </section>
  );
}

export function Slide08OverallStructure() {
  const steps = [
    { label: "Form", built: true },
    { label: "Coded ID", built: true },
    { label: "AI Call", built: false, tag: "Next phase" },
    { label: "Nearest branch & lowest-workload caller", built: true },
    { label: "Human call & follow-up", built: true },
    { label: "Branch Admin", built: true },
    { label: "Super Admin", built: true },
  ];

  return (
    <section
      id="scene-8"
      className="step"
      data-x="11200"
      data-y="0"
      data-z="-120"
      data-rotate-y="-8"
      data-scale="1"
    >
      <div className={SLIDE_CARD}>
        <div className="flex items-center justify-between">
          <div>
            <span className="text-xs font-bold uppercase tracking-widest text-blue-600">
              08 · Overall Structure
            </span>
            <h2 className="mt-1 text-4xl font-extrabold tracking-tight text-slate-900">
              Left-to-right connected flow
            </h2>
          </div>
          <div className="flex items-center gap-3 text-xs font-bold">
            <span className="rounded-full bg-emerald-100 px-3 py-1 text-emerald-800">
              Green = Built
            </span>
            <span className="rounded-full bg-amber-100 px-3 py-1 text-amber-800">
              Amber = Next phase / prototype
            </span>
          </div>
        </div>

        <div className="my-auto flex items-center justify-between gap-2">
          {steps.map((s, idx) => (
            <React.Fragment key={s.label}>
              <div
                className={`flex h-52 flex-1 flex-col justify-between rounded-2xl border p-4 shadow-sm ${
                  s.built
                    ? "border-emerald-300 bg-emerald-50/70"
                    : "border-amber-300 bg-amber-50/80"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs font-bold text-slate-500">
                    0{idx + 1}
                  </span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                      s.built
                        ? "bg-emerald-600 text-white"
                        : "bg-amber-500 text-white"
                    }`}
                  >
                    {s.built ? "Built" : s.tag}
                  </span>
                </div>
                <div className="text-sm font-extrabold leading-snug text-slate-900">
                  {s.label}
                </div>
                <CheckCircle2
                  className={`h-4 w-4 ${s.built ? "text-emerald-600" : "text-amber-600"}`}
                />
              </div>
              {idx < steps.length - 1 && (
                <ArrowRight className="h-5 w-5 shrink-0 text-slate-400" />
              )}
            </React.Fragment>
          ))}
        </div>

        <div className="border-t border-slate-100 pt-4 text-xs text-slate-400">
          08 · Overall Structure · Routing, call ownership, and multi-tier oversight already built
        </div>
      </div>
    </section>
  );
}

export function Slide09Novelty() {
  const cards = [
    {
      title: "Smarter answers",
      desc: "Knowledge base to avoid wrong answers on branches, timings, and trials.",
      badge: "Planned",
      badgeClass: "bg-amber-100 text-amber-800 border-amber-300",
      sub: "Next phase",
      icon: Sparkles,
    },
    {
      title: "Messy talk to clean data",
      desc: "Turns a natural Tamil / Tanglish / English conversation into structured CRM notes.",
      badge: "Prototype",
      badgeClass: "bg-amber-100 text-amber-800 border-amber-300",
      sub: "Next phase",
      icon: FileText,
    },
    {
      title: "Always answered",
      desc: "An AI that picks up every call and hands over to a human when needed.",
      badge: "Next phase",
      badgeClass: "bg-amber-100 text-amber-800 border-amber-300",
      sub: "queue and human handover built",
      icon: Bot,
    },
  ];

  return (
    <section
      id="scene-9"
      className="step"
      data-x="12800"
      data-y="0"
      data-z="0"
      data-rotate-y="0"
      data-scale="1"
    >
      <div className={SLIDE_CARD}>
        <div>
          <span className="text-xs font-bold uppercase tracking-widest text-amber-700">
            09 · Novelty
          </span>
          <h2 className="mt-1 text-4xl font-extrabold tracking-tight text-slate-900">
            Built for Indian multi-branch calling
          </h2>
        </div>

        <div className="grid grid-cols-3 gap-7">
          {cards.map((c) => {
            const Icon = c.icon;
            return (
              <div
                key={c.title}
                className="flex flex-col justify-between rounded-3xl border border-amber-200 bg-amber-50/40 p-8 shadow-sm"
              >
                <div className="flex items-center justify-between">
                  <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-amber-100 text-amber-800">
                    <Icon className="h-7 w-7" />
                  </div>
                  <span className={`rounded-full border px-3 py-1 text-xs font-bold ${c.badgeClass}`}>
                    {c.badge}
                  </span>
                </div>
                <div className="mt-6 space-y-3">
                  <h3 className="text-2xl font-extrabold text-slate-900">{c.title}</h3>
                  <p className="text-base leading-relaxed text-slate-600">{c.desc}</p>
                </div>
                <div className="mt-6 rounded-xl border border-amber-200 bg-white px-3.5 py-2 text-xs font-semibold text-amber-900">
                  {c.sub}
                </div>
              </div>
            );
          })}
        </div>

        <div className="border-t border-slate-100 pt-4 text-xs text-slate-400">
          09 · Novelty · Honest distinction between built core and AI voice layer
        </div>
      </div>
    </section>
  );
}

export function Slide10BeyondGyms() {
  const industries = [
    { name: "Hospitals", desc: "OPD appointments, diagnostic callbacks, branch routing", icon: Stethoscope },
    { name: "Hotels", desc: "Reservation enquiries, banquet leads, multi-property desks", icon: Hotel },
    { name: "Rentals", desc: "Vehicle & property viewing bookings, instant callback", icon: KeyRound },
  ];

  return (
    <section
      id="scene-10"
      className="step"
      data-x="14400"
      data-y="0"
      data-z="-120"
      data-rotate-y="8"
      data-scale="1"
    >
      <div className={SLIDE_CARD}>
        <div>
          <span className="text-xs font-bold uppercase tracking-widest text-blue-600">
            10 · Beyond Gyms
          </span>
          <h2 className="mt-1 text-4xl font-extrabold tracking-tight text-slate-900">
            Same engine, new industry
          </h2>
        </div>

        <div className="grid grid-cols-3 gap-8">
          {industries.map((ind) => {
            const Icon = ind.icon;
            return (
              <div
                key={ind.name}
                className="flex flex-col items-center justify-center rounded-3xl border border-slate-200 bg-slate-50/70 p-8 text-center shadow-sm"
              >
                <div className="flex h-24 w-24 items-center justify-center rounded-3xl bg-blue-600 text-white shadow-md">
                  <Icon className="h-12 w-12" />
                </div>
                <h3 className="mt-6 text-2xl font-extrabold text-slate-900">{ind.name}</h3>
                <p className="mt-3 text-sm leading-relaxed text-slate-600">{ind.desc}</p>
              </div>
            );
          })}
        </div>

        <div className="flex items-center justify-center gap-2 rounded-2xl border border-blue-200 bg-blue-50 py-3 text-base font-extrabold text-blue-900">
          <Building2 className="h-5 w-5 text-blue-600" />
          Same engine, new industry
        </div>
      </div>
    </section>
  );
}
