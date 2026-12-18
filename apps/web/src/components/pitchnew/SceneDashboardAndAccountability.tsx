"use client";

import React, { useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import {
  BellRing,
  CalendarCheck,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  FileText,
  LayoutDashboard,
  Star,
} from "lucide-react";
import { ILLUSTRATIVE_BRANCH_CHART_DATA, REAL_APP_SCREENSHOTS } from "./pitch-data";

export function SceneCommandCenter() {
  const [shotIdx, setShotIdx] = useState(0);
  const shots = REAL_APP_SCREENSHOTS.slice(0, 4);
  const currentShot = shots[shotIdx];

  return (
    <div
      id="scene-8"
      className="step"
      data-x="3650"
      data-y="3350"
      data-z="300"
      data-rotate-y="-6"
      data-scale="1.02"
    >
      <div className="flex h-full w-full flex-col justify-between gap-4 py-3">
        <div className="flex items-end justify-between">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3.5 py-1 text-xs font-bold uppercase tracking-widest text-blue-700">
              <LayoutDashboard className="h-3.5 w-3.5" />
              07 · Central Command Center
            </div>
            <h2 className="mt-1.5 text-4xl font-extrabold tracking-tight text-slate-900">
              Total branch visibility.{" "}
              <span className="text-[#2563EB]">Live in one screen.</span>
            </h2>
          </div>

          <div className="flex gap-1.5">
            {shots.map((s, idx) => (
              <button
                key={s.id}
                type="button"
                onClick={() => setShotIdx(idx)}
                className={`rounded-full px-3.5 py-1.5 text-xs font-bold transition ${
                  idx === shotIdx
                    ? "bg-[#2563EB] text-white shadow-sm"
                    : "border border-slate-200 bg-white text-slate-600 hover:border-blue-300"
                }`}
              >
                {s.title.split(" ")[0]}
              </button>
            ))}
          </div>
        </div>

        {/* Real Product Showcase + White Analytics Panel */}
        <div className="grid flex-1 grid-cols-12 gap-5">
          <div className="relative col-span-8 overflow-hidden rounded-[2rem] border border-slate-200 bg-white shadow-[0_24px_60px_-15px_rgba(15,23,42,0.14)]">
            <img
              src={currentShot.src}
              alt={currentShot.title}
              className="h-full w-full object-cover object-top"
            />
            <div className="absolute inset-x-0 bottom-0 flex items-center justify-between border-t border-slate-200 bg-white/95 px-5 py-2.5 text-xs backdrop-blur-md">
              <span className="font-bold text-slate-900">{currentShot.title} (Actual UI)</span>
              <span className="font-semibold text-[#2563EB]">Verified Prototype Screenshot</span>
            </div>
          </div>

          <div className="col-span-4 flex flex-col justify-between rounded-[2rem] border border-slate-200 bg-white p-5 shadow-[0_20px_50px_-12px_rgba(15,23,42,0.1)]">
            <div className="grid grid-cols-2 gap-2.5">
              <div className="rounded-2xl border border-slate-100 bg-slate-50 p-3">
                <div className="text-[10px] font-semibold text-slate-500">Enquiries (Demo)</div>
                <div className="font-mono text-2xl font-black text-[#2563EB]">195</div>
              </div>
              <div className="rounded-2xl border border-slate-100 bg-slate-50 p-3">
                <div className="text-[10px] font-semibold text-slate-500">Trials (Demo)</div>
                <div className="font-mono text-2xl font-black text-emerald-600">89</div>
              </div>
            </div>

            <div className="my-2 h-[220px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={ILLUSTRATIVE_BRANCH_CHART_DATA} margin={{ top: 8, right: 4, left: -24, bottom: 0 }}>
                  <XAxis
                    dataKey="branch"
                    tick={{ fill: "#475569", fontSize: 10 }}
                    tickFormatter={(v: string) => v.replace(" (Demo)", "")}
                  />
                  <YAxis tick={{ fill: "#64748B", fontSize: 10 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#FFFFFF",
                      borderColor: "#2563EB",
                      borderRadius: "10px",
                      fontSize: "11px",
                      color: "#0F172A",
                    }}
                  />
                  <Bar dataKey="connected" name="Connected" fill="#93C5FD" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="trials" name="Trials" fill="#2563EB" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>

            <div className="text-center text-[11px] font-medium text-slate-500">
              Illustrative branch performance overlay
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export function SceneAccountability() {
  const [selected, setSelected] = useState(5);
  const stations = [
    { label: "Disposition", sub: "Interested", icon: ClipboardCheck },
    { label: "Summary", sub: "Weight Loss", icon: FileText },
    { label: "CSAT", sub: "5 / 5 Score", icon: Star },
    { label: "Callback SLA", sub: "2h Timer", icon: Clock },
    { label: "Manager Alert", sub: "Audited", icon: BellRing },
    { label: "Trial Booked", sub: "6:30 AM", icon: CalendarCheck },
  ];

  return (
    <div
      id="scene-8"
      className="step"
      data-x="1450"
      data-y="3200"
      data-z="0"
      data-rotate-z="5"
      data-scale="1"
    >
      <div className="flex h-full w-full flex-col justify-between py-4">
        <div>
          <div className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3.5 py-1 text-xs font-bold uppercase tracking-widest text-emerald-700">
            <CheckCircle2 className="h-3.5 w-3.5" />
            08 · Accountability Loop
          </div>
          <h2 className="mt-1.5 text-4xl font-extrabold tracking-tight text-slate-900">
            No enquiry drops{" "}
            <span className="text-[#2563EB]">after the call ends.</span>
          </h2>
        </div>

        {/* Light Racing Kinetic Track */}
        <div className="relative rounded-3xl border border-slate-200 bg-white px-6 py-7 shadow-[0_20px_50px_-12px_rgba(15,23,42,0.1)]">
          <div className="relative mb-6 h-2 w-full rounded-full bg-slate-100">
            <div className="h-full w-full rounded-full bg-gradient-to-r from-[#2563EB] to-[#10B981]" />
            <div
              aria-hidden="true"
              className="anim-track-runner absolute top-1/2 h-4 w-4 -translate-y-1/2 rounded-full border-2 border-white bg-[#2563EB] shadow-[0_0_16px_rgba(37,99,235,0.65)]"
            />
          </div>

          <div className="grid grid-cols-6 gap-3">
            {stations.map((st, idx) => {
              const Icon = st.icon;
              const active = idx === selected;
              return (
                <button
                  key={st.label}
                  type="button"
                  onClick={() => setSelected(idx)}
                  className={`rounded-2xl border p-3.5 text-left transition ${
                    active
                      ? "border-[#2563EB] bg-blue-50/90 shadow-md"
                      : "border-slate-200 bg-slate-50/70 hover:border-blue-200"
                  }`}
                >
                  <Icon className="h-5 w-5 text-[#2563EB]" />
                  <div className="mt-2 text-xs font-extrabold text-slate-900">{st.label}</div>
                  <div className="text-[11px] font-medium text-slate-500">{st.sub}</div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Actual Product Evidence Screenshots */}
        <div className="grid grid-cols-2 gap-5">
          <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-lg">
            <img
              src="/pitch/screenshots/05-employee-workspace-disposition.png"
              alt="Actual Workspace Disposition UI"
              className="h-44 w-full object-cover object-top"
            />
          </div>
          <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-lg">
            <img
              src="/pitch/screenshots/09-followups.png"
              alt="Actual Follow-Ups UI"
              className="h-44 w-full object-cover object-top"
            />
          </div>
        </div>
      </div>
    </div>
  );
}
