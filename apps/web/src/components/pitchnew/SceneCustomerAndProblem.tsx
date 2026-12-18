"use client";

import React, { useEffect, useState } from "react";
import { Clock, FileSpreadsheet, Instagram, PhoneMissed, Send, Smartphone, UserX } from "lucide-react";

export function SceneCustomer() {
  const [seconds, setSeconds] = useState(4);
  const [tapped, setTapped] = useState(true);

  useEffect(() => {
    const id = window.setInterval(() => {
      setSeconds((p) => (p >= 59 ? 1 : p + 1));
    }, 1000);
    return () => window.clearInterval(id);
  }, []);

  return (
    <div id="scene-2" className="step" data-x="0" data-y="0" data-z="0" data-scale="1">
      <div className="relative flex h-full w-full items-center justify-between gap-12 px-4">
        <div
          aria-hidden="true"
          className="anim-blob pointer-events-none absolute -left-12 top-6 h-[400px] w-[400px] bg-blue-400/20 blur-[95px]"
        />

        {/* Left Portrait & Headline */}
        <div className="relative z-10 flex max-w-[580px] flex-col gap-5">
          <div className="inline-flex w-fit items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3.5 py-1 text-xs font-bold uppercase tracking-widest text-blue-700">
            01 · The Customer
          </div>

          <h1 className="text-5xl font-extrabold leading-[1.04] tracking-tight text-slate-900 xl:text-6xl">
            Every lead starts with an <span className="text-[#2563EB]">opportunity.</span>
          </h1>

          {/* Ken Burns Photo Banner */}
          <div className="relative h-64 w-full overflow-hidden rounded-[2rem] border border-slate-200 bg-white shadow-[0_24px_60px_-15px_rgba(15,23,42,0.16)]">
            <img
              src="/pitch/images/arjun-customer.png"
              alt="Arjun looking at gym trial ad"
              className="anim-kenburns h-full w-full object-cover"
            />
            <div className="absolute inset-0 bg-gradient-to-t from-slate-950/85 via-slate-950/15 to-transparent" />
            <div className="absolute bottom-4 left-5 right-5 flex items-center justify-between">
              <div>
                <div className="text-base font-extrabold text-white">Arjun Krishnan</div>
                <div className="text-xs font-medium text-sky-300">
                  Chennai · Illustrative Persona
                </div>
              </div>
              <div className="flex items-center gap-2 rounded-full border border-white/25 bg-white/95 px-3.5 py-1.5 shadow-lg">
                <Clock className="h-3.5 w-3.5 text-[#2563EB]" />
                <span className="font-mono text-sm font-extrabold text-slate-900">
                  00:{String(seconds).padStart(2, "0")}
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* Right Crisp Light Smartphone */}
        <div className="relative z-10 flex items-center justify-center">
          <div
            aria-hidden="true"
            className="anim-pulse-ring absolute h-80 w-80 rounded-full border-2 border-blue-400/35"
          />
          <div className="relative w-[335px] rounded-[2.6rem] border-[7px] border-slate-800 bg-slate-900 p-3 shadow-[0_32px_80px_-12px_rgba(15,23,42,0.28)]">
            <div className="mx-auto mb-2.5 h-1.5 w-16 rounded-full bg-slate-700" />

            <div className="overflow-hidden rounded-[1.8rem] bg-white">
              <div className="relative h-40 w-full overflow-hidden">
                <img
                  src="/pitch/images/gym-banner-hero.png"
                  alt="SLAM Fitness trial ad"
                  className="anim-kenburns h-full w-full object-cover"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-slate-950/85 via-slate-950/20 to-transparent" />
                <div className="absolute left-3 top-3 inline-flex items-center gap-1.5 rounded-full bg-white/95 px-2.5 py-1 text-[10px] font-bold text-slate-900 shadow-sm">
                  <Instagram className="h-3 w-3 text-pink-600" /> SLAM Fitness Ad
                </div>
                <div className="absolute bottom-3 left-3 right-3 text-sm font-extrabold leading-tight text-white">
                  Book Your Free Studio Trial in Chennai
                </div>
              </div>

              <div className="space-y-2.5 p-4">
                <div className="flex items-center justify-between rounded-xl border border-slate-100 bg-slate-50 px-3 py-2 text-xs">
                  <span className="font-medium text-slate-500">Goal</span>
                  <span className="font-bold text-slate-900">Weight Loss</span>
                </div>
                <div className="flex items-center justify-between rounded-xl border border-slate-100 bg-slate-50 px-3 py-2 text-xs">
                  <span className="font-medium text-slate-500">Area</span>
                  <span className="font-bold text-slate-900">Kilpauk</span>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setTapped((v) => !v);
                    setSeconds(1);
                  }}
                  className="mt-1 flex w-full items-center justify-center gap-2 rounded-xl bg-[#2563EB] py-3 text-xs font-extrabold text-white shadow-lg shadow-blue-600/30 transition hover:bg-blue-700"
                >
                  <Send className="h-3.5 w-3.5" />
                  {tapped ? "Trial Requested ✓" : "Tap Free Trial"}
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export function SceneProblem() {
  const obstacles = [
    { label: "Excel Sheets", sub: "Delayed export", icon: FileSpreadsheet, shift: "-translate-y-8 -rotate-2" },
    { label: "Personal SIMs", sub: "No call tracking", icon: Smartphone, shift: "translate-y-8 rotate-2" },
    { label: "Overloaded Desk", sub: "Slow response", icon: Clock, shift: "-translate-y-8 -rotate-1" },
    { label: "Missed Callback", sub: "No reminder", icon: PhoneMissed, shift: "translate-y-8 rotate-2" },
  ];

  return (
    <div
      id="scene-3"
      className="step"
      data-x="1850"
      data-y="-340"
      data-z="-550"
      data-rotate-z="8"
      data-scale="0.95"
    >
      <div className="relative flex h-full w-full flex-col justify-between py-5">
        <div className="space-y-3">
          <div className="inline-flex w-fit items-center gap-2 rounded-full border border-rose-200 bg-rose-50 px-3.5 py-1 text-xs font-bold uppercase tracking-widest text-rose-700">
            02 · The Problem
          </div>
          <h2 className="max-w-3xl text-5xl font-extrabold leading-[1.05] tracking-tight text-slate-900">
            Interest is easy.{" "}
            <span className="text-rose-600">Converting it is where leads leak.</span>
          </h2>
        </div>

        {/* Clean 6-Column Zero-Overlap Pipeline Stage */}
        <div className="relative flex h-[430px] w-full items-center overflow-hidden rounded-[2.2rem] border border-slate-200/90 bg-white/95 px-6 shadow-[0_24px_60px_-15px_rgba(15,23,42,0.12)]">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute right-6 top-6 h-72 w-72 rounded-full bg-rose-400/12 blur-[90px]"
          />

          {/* Connecting Dashed SVG Curve + Flowing Bead Behind Cards */}
          <svg
            viewBox="0 0 1100 220"
            className="pointer-events-none absolute inset-x-0 top-1/2 h-52 w-full -translate-y-1/2"
            preserveAspectRatio="none"
          >
            <path
              d="M 95 110 C 210 35, 310 185, 440 110 C 560 40, 680 185, 810 110 L 990 110"
              fill="none"
              stroke="rgba(225,29,72,0.28)"
              strokeWidth="4"
              strokeDasharray="10 8"
              className="anim-beam"
            />
          </svg>

          <div className="relative z-10 grid w-full grid-cols-6 items-center gap-3">
            {/* Col 1: Arjun Entry */}
            <div className="flex flex-col items-center rounded-2xl border border-blue-200 bg-blue-50/90 p-3.5 text-center shadow-sm">
              <img
                src="/pitch/images/arjun-customer.png"
                alt="Arjun Lead"
                className="h-12 w-12 rounded-full object-cover ring-2 ring-blue-500"
              />
              <div className="mt-2 text-xs font-extrabold text-slate-900">Arjun</div>
              <span className="mt-0.5 rounded-full bg-blue-600 px-2 py-0.5 text-[10px] font-bold text-white">
                Hot Lead
              </span>
            </div>

            {/* Cols 2-5: Non-overlapping Alternating Friction Cards */}
            {obstacles.map((obs) => {
              const Icon = obs.icon;
              return (
                <div
                  key={obs.label}
                  className={`flex flex-col items-center rounded-2xl border border-rose-200 bg-white px-3 py-4 text-center shadow-[0_12px_30px_-8px_rgba(225,29,72,0.16)] ${obs.shift}`}
                >
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-rose-50 text-rose-600">
                    <Icon className="h-5 w-5" />
                  </div>
                  <div className="mt-2.5 text-xs font-extrabold text-slate-900">{obs.label}</div>
                  <div className="mt-0.5 text-[11px] font-medium text-rose-600">{obs.sub}</div>
                </div>
              );
            })}

            {/* Col 6: Lost Exit */}
            <div className="flex flex-col items-center rounded-2xl border border-rose-300 bg-rose-600 p-4 text-center text-white shadow-lg shadow-rose-600/30">
              <UserX className="h-7 w-7" />
              <div className="mt-1.5 text-xs font-black uppercase tracking-wider">Lead Lost</div>
              <div className="mt-0.5 text-[10px] text-rose-100">Zero visibility</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
