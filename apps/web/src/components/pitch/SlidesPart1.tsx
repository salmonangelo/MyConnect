"use client";

import React from "react";
import {
  AlertTriangle,
  Clock,
  FileSpreadsheet,
  Filter,
  Frown,
  PhoneCall,
  Smile,
  TrendingUp,
  UserRound,
  Users,
} from "lucide-react";

const SLIDE_CARD =
  "relative flex h-[720px] w-[1280px] flex-col justify-between overflow-hidden rounded-[32px] border border-slate-200/90 bg-white/95 p-10 shadow-[0_24px_60px_-15px_rgba(37,99,235,0.16)]";

export function Slide01Hook() {
  return (
    <section
      id="scene-1"
      className="step"
      data-x="0"
      data-y="0"
      data-z="0"
      data-scale="1"
    >
      <div className={SLIDE_CARD}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3 rounded-2xl border border-dashed border-blue-300 bg-blue-50/70 px-4 py-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600 text-sm font-black text-white">
              LOGO
            </div>
            <div>
              <div className="text-xs font-bold uppercase tracking-wider text-blue-700">
                LOGO_PLACEHOLDER
              </div>
              <div className="text-xs text-slate-500">Team: The Orchestrators</div>
            </div>
          </div>
          <span className="rounded-full border border-slate-200 bg-slate-50 px-3.5 py-1 text-xs font-semibold text-slate-600">
            01 · Hook
          </span>
        </div>

        <div className="grid grid-cols-12 items-center gap-8">
          <div className="col-span-7 space-y-5">
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3.5 py-1 text-xs font-bold text-blue-700">
              The Orchestrators
            </div>
            <h1 className="text-6xl font-black tracking-tight text-slate-900">
              MyConnect
            </h1>
            <p className="text-3xl font-bold leading-snug text-blue-700">
              Every enquiry answered. Every lead owned.
            </p>
            <p className="max-w-xl text-base leading-relaxed text-slate-600">
              A centralized multi-branch telecalling &amp; AI qualification platform built so
              no customer enquiry ever goes unanswered.
            </p>
          </div>

          <div className="col-span-5">
            <div className="relative overflow-hidden rounded-3xl border border-slate-200 bg-gradient-to-br from-blue-50 to-emerald-50 p-3 shadow-lg">
              <img
                src="/pitch/images/arjun-customer.png"
                alt="Customer smiling at a ringing phone"
                className="h-[390px] w-full rounded-2xl object-cover"
              />
              <div className="mt-3 flex items-center justify-between rounded-xl bg-white px-4 py-2.5 shadow-sm">
                <div className="flex items-center gap-2 text-xs font-bold text-emerald-700">
                  <span className="h-2.5 w-2.5 animate-ping rounded-full bg-emerald-500" />
                  Ringing in seconds...
                </div>
                <PhoneCall className="h-4 w-4 text-blue-600" />
              </div>
            </div>
          </div>
        </div>

        <div className="flex items-center justify-between border-t border-slate-100 pt-4 text-xs text-slate-400">
          <span>MyConnect · StartupTN Pitch</span>
          <span>Use ← → or scroll to advance</span>
        </div>
      </div>
    </section>
  );
}

export function Slide02Crew() {
  const members = [
    { name: "Salman Angelo", role: "ROLE_1" },
    { name: "Pavithran", role: "ROLE_2" },
    { name: "Srinithi", role: "ROLE_3" },
    { name: "Kirbhashini", role: "ROLE_4" },
  ];

  return (
    <section
      id="scene-2"
      className="step"
      data-x="1600"
      data-y="0"
      data-z="-120"
      data-rotate-y="8"
      data-scale="1"
    >
      <div className={SLIDE_CARD}>
        <div className="flex items-center justify-between">
          <div>
            <span className="text-xs font-bold uppercase tracking-widest text-blue-600">
              02 · Crew
            </span>
            <h2 className="mt-1 text-4xl font-extrabold tracking-tight text-slate-900">
              The Orchestrators
            </h2>
          </div>
          <span className="rounded-full border border-slate-200 bg-slate-50 px-3.5 py-1 text-xs font-semibold text-slate-600">
            Team Members
          </span>
        </div>

        <div className="grid grid-cols-4 gap-6">
          {members.map((m) => (
            <div
              key={m.name}
              className="flex flex-col items-center rounded-3xl border border-slate-200 bg-slate-50/70 p-6 text-center shadow-sm"
            >
              <div className="flex h-44 w-full flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-300 bg-white text-slate-400">
                <UserRound className="h-14 w-14 text-slate-300" />
                <span className="mt-2 text-[11px] font-semibold uppercase tracking-wider">
                  Portrait Placeholder
                </span>
              </div>
              <h3 className="mt-5 text-xl font-bold text-slate-900">{m.name}</h3>
              <span className="mt-2 rounded-full border border-blue-200 bg-blue-50 px-3 py-1 font-mono text-xs font-semibold text-blue-700">
                {m.role}
              </span>
            </div>
          ))}
        </div>

        <div className="border-t border-slate-100 pt-4 text-xs text-slate-400">
          02 · Crew · Replace ROLE_1..ROLE_4 &amp; portrait placeholders before final export
        </div>
      </div>
    </section>
  );
}

export function Slide03Problem() {
  const problems = [
    {
      title: "Scattered forms and sheets",
      desc: "Website enquiries, WhatsApp messages, and walk-in papers live in disconnected spreadsheets across branches.",
      icon: FileSpreadsheet,
      tint: "border-amber-200 bg-amber-50/70 text-amber-700",
    },
    {
      title: "Leads fall out",
      desc: "Without centralized tracking and automatic follow-up timers, hot trial enquiries leak out of the funnel.",
      icon: Filter,
      tint: "border-rose-200 bg-rose-50/70 text-rose-700",
    },
    {
      title: "Overload and idle",
      desc: "One consultant is buried under stacks of pending callbacks while another branch consultant sits idle.",
      icon: Users,
      tint: "border-blue-200 bg-blue-50/70 text-blue-700",
    },
  ];

  return (
    <section
      id="scene-3"
      className="step"
      data-x="3200"
      data-y="0"
      data-z="-240"
      data-rotate-y="14"
      data-scale="1"
    >
      <div className={SLIDE_CARD}>
        <div>
          <span className="text-xs font-bold uppercase tracking-widest text-rose-600">
            03 · The Problem
          </span>
          <h2 className="mt-1 text-4xl font-extrabold tracking-tight text-slate-900">
            Why multi-branch enquiries break today
          </h2>
        </div>

        <div className="grid grid-cols-3 gap-7">
          {problems.map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.title}
                className="flex flex-col justify-between rounded-3xl border border-slate-200 bg-slate-50/70 p-8 shadow-sm"
              >
                <div
                  className={`flex h-20 w-20 items-center justify-center rounded-2xl border ${item.tint}`}
                >
                  <Icon className="h-10 w-10" />
                </div>
                <div className="mt-6 space-y-3">
                  <h3 className="text-2xl font-extrabold text-slate-900">{item.title}</h3>
                  <p className="text-base leading-relaxed text-slate-600">{item.desc}</p>
                </div>
                <div className="mt-6 flex items-center gap-2 text-xs font-semibold text-rose-600">
                  <AlertTriangle className="h-4 w-4" />
                  Lost enquiries &amp; uneven workload
                </div>
              </div>
            );
          })}
        </div>

        <div className="border-t border-slate-100 pt-4 text-xs text-slate-400">
          03 · The Problem · Fragmented intake, funnel leakage, and unbalanced teams
        </div>
      </div>
    </section>
  );
}

export function Slide04HowBig() {
  return (
    <section
      id="scene-4"
      className="step"
      data-x="4800"
      data-y="0"
      data-z="-120"
      data-rotate-y="8"
      data-scale="1"
    >
      <div className={SLIDE_CARD}>
        <div>
          <span className="text-xs font-bold uppercase tracking-widest text-blue-600">
            04 · How Big
          </span>
          <h2 className="mt-1 text-4xl font-extrabold tracking-tight text-slate-900">
            A fast-growing market where response speed wins
          </h2>
        </div>

        <div className="grid grid-cols-12 gap-8">
          {/* Left: India Fitness Market & Members */}
          <div className="col-span-6 flex flex-col justify-between rounded-3xl border border-slate-200 bg-slate-50/70 p-7">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-extrabold text-slate-900">
                India Fitness Market
              </h3>
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-3 py-1 text-xs font-bold text-emerald-800">
                <TrendingUp className="h-3.5 w-3.5" />
                15% yearly growth
              </span>
            </div>

            <div className="my-4 grid grid-cols-2 items-end gap-6">
              <div className="space-y-2">
                <div className="text-xs font-semibold text-slate-500">Market Size (Rs Crore)</div>
                <div className="flex h-40 items-end gap-5 rounded-2xl bg-white p-4">
                  <div className="flex flex-1 flex-col items-center gap-1">
                    <span className="text-xs font-bold text-slate-700">Rs 16,200 Cr</span>
                    <div className="h-16 w-full rounded-t-xl bg-blue-300" />
                    <span className="text-xs font-semibold text-slate-500">2024</span>
                  </div>
                  <div className="flex flex-1 flex-col items-center gap-1">
                    <span className="text-xs font-bold text-blue-700">Rs 37,700 Cr</span>
                    <div className="h-32 w-full rounded-t-xl bg-blue-600" />
                    <span className="text-xs font-semibold text-slate-700">2030</span>
                  </div>
                </div>
              </div>

              <div className="space-y-2">
                <div className="text-xs font-semibold text-slate-500">Members (Million)</div>
                <div className="flex h-40 items-end gap-5 rounded-2xl bg-white p-4">
                  <div className="flex flex-1 flex-col items-center gap-1">
                    <span className="text-xs font-bold text-slate-700">12.3M</span>
                    <div className="h-16 w-full rounded-t-xl bg-emerald-300" />
                    <span className="text-xs font-semibold text-slate-500">2024</span>
                  </div>
                  <div className="flex flex-1 flex-col items-center gap-1">
                    <span className="text-xs font-bold text-emerald-700">23.3M</span>
                    <div className="h-28 w-full rounded-t-xl bg-emerald-600" />
                    <span className="text-xs font-semibold text-slate-700">2030</span>
                  </div>
                </div>
              </div>
            </div>

            <p className="text-[11px] text-slate-500">
              Source: Deloitte and Health &amp; Fitness Association, India Fitness Market Report 2025.
            </p>
          </div>

          {/* Right: 5 min vs 30 min */}
          <div className="col-span-6 flex flex-col justify-between rounded-3xl border border-blue-200 bg-blue-50/50 p-7">
            <div className="flex items-center gap-3">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-blue-600 text-white">
                <Clock className="h-6 w-6" />
              </div>
              <div>
                <h3 className="text-2xl font-extrabold text-slate-900">
                  Calling within 5 minutes beats 30
                </h3>
                <p className="text-xs font-medium text-slate-500">
                  research suggests
                </p>
              </div>
            </div>

            <div className="my-4 space-y-4 rounded-2xl bg-white p-5 shadow-sm">
              <div className="space-y-1.5">
                <div className="flex justify-between text-xs font-bold text-emerald-700">
                  <span>Within 5 minutes</span>
                  <span>Highest contact &amp; qualification odds</span>
                </div>
                <div className="h-5 w-full overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full w-[90%] rounded-full bg-emerald-500" />
                </div>
              </div>
              <div className="space-y-1.5">
                <div className="flex justify-between text-xs font-bold text-rose-600">
                  <span>After 30 minutes</span>
                  <span>Sharp drop-off in lead interest</span>
                </div>
                <div className="h-5 w-full overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full w-[22%] rounded-full bg-rose-400" />
                </div>
              </div>
              <div className="rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-sm font-bold text-blue-900">
                Illustrative: every 5-point lift on 1,000 leads = 50 more members.
              </div>
            </div>

            <p className="text-[11px] text-slate-500">
              Source: Lead Response Management Study (MIT / InsideSales.com, 2007).
            </p>
          </div>
        </div>

        <div className="border-t border-slate-100 pt-4 text-xs text-slate-400">
          04 · How Big · Market growth &amp; response-time leverage
        </div>
      </div>
    </section>
  );
}

export function Slide05StoryForm() {
  return (
    <section
      id="scene-5"
      className="step"
      data-x="6400"
      data-y="0"
      data-z="0"
      data-rotate-y="0"
      data-scale="1"
    >
      <div className={SLIDE_CARD}>
        <div>
          <span className="text-xs font-bold uppercase tracking-widest text-blue-600">
            05 · Story 1: The Form
          </span>
          <h2 className="mt-1 text-4xl font-extrabold tracking-tight text-slate-900">
            Frictionless lead capture
          </h2>
        </div>

        <div className="grid grid-cols-11 items-stretch gap-6">
          {/* Before */}
          <div className="col-span-5 flex flex-col justify-between rounded-3xl border border-rose-200 bg-rose-50/50 p-6">
            <div className="flex items-center justify-between">
              <span className="rounded-full bg-rose-600 px-3 py-1 text-xs font-bold text-white">
                Before
              </span>
              <Frown className="h-6 w-6 text-rose-500" />
            </div>

            <div className="my-4 space-y-2 rounded-2xl border border-rose-200 bg-white p-4 text-xs text-slate-500">
              <div className="font-bold text-slate-800">Long 12-Field Enquiry Form</div>
              <div className="grid grid-cols-2 gap-2">
                {["Full Name", "Email", "Phone", "Age", "Weight", "Height", "Goal", "Medical", "Branch", "Timing"].map((f) => (
                  <div key={f} className="rounded border border-slate-200 bg-slate-50 px-2 py-1">
                    {f}...
                  </div>
                ))}
              </div>
            </div>

            <p className="text-sm font-medium text-rose-900">
              Prospects abandon long forms before submitting.
            </p>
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
              <Smile className="h-6 w-6 text-emerald-600" />
            </div>

            <div className="mx-auto my-3 w-64 rounded-3xl border-4 border-slate-800 bg-white p-4 shadow-md">
              <div className="mb-3 text-center text-xs font-bold text-slate-800">Quick Trial</div>
              <div className="space-y-2.5 text-xs">
                <div className="rounded-lg border border-blue-200 bg-blue-50/60 px-3 py-2 font-medium text-slate-800">
                  Name: Arjun
                </div>
                <div className="rounded-lg border border-blue-200 bg-blue-50/60 px-3 py-2 font-medium text-slate-800">
                  Number: +91 98•••• ••••
                </div>
                <div className="rounded-lg bg-blue-600 py-2 text-center font-bold text-white">
                  Book Free Trial
                </div>
              </div>
            </div>

            <p className="text-sm font-medium text-emerald-900">
              Only name and number needed—he smiles and submits in seconds.
            </p>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-slate-50 px-5 py-3 text-center text-sm font-bold text-slate-800">
          Shorter forms generally convert better.
        </div>
      </div>
    </section>
  );
}
