"use client";

import React from "react";
import { Cpu, Layers, PhoneIncoming, ShieldCheck, Users, Workflow } from "lucide-react";
import { TEAM_ORCHESTRATORS } from "./pitch-data";

export function SceneOpeningAndTeam() {
  const roleIcons = [Cpu, Layers, Workflow, ShieldCheck];

  return (
    <div id="scene-1" className="step" data-x="-1900" data-y="0" data-z="0" data-scale="1">
      <div className="mx-auto grid w-full max-w-[1280px] grid-cols-1 items-center gap-8 lg:grid-cols-12">
      {/* Left: Opening Stage Hook + Narrative */}
      <div className="space-y-5 lg:col-span-6">
        <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3.5 py-1 text-xs font-semibold uppercase tracking-widest text-[#2563EB]">
          <span>01 · SLAM Connect · Team Orchestrators</span>
        </div>

        <h1 className="text-4xl font-extrabold leading-[1.06] tracking-tight text-slate-900 sm:text-5xl">
          Every enquiry deserves a response.{" "}
          <span className="text-[#2563EB]">Every promise deserves to be kept.</span>
        </h1>

        <p className="max-w-xl text-base leading-relaxed text-slate-600 sm:text-lg">
          A unified communication and customer-management platform for multi-branch businesses —
          turning scattered calls and forgotten callbacks into one connected workflow.
        </p>

        {/* 3 Simultaneous Calls Visual from pitch.md Slide 1 */}
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
          {[
            { label: "Call 1", quote: '"Hello? Yes, tell me..."', delay: "0ms" },
            { label: "Call 2", quote: '"Wait, just a minute!"', delay: "120ms" },
            { label: "Call 3", quote: '"Okay, I\'ll get back to you!"', delay: "240ms" },
          ].map((c) => (
            <div
              key={c.label}
              style={{ transitionDelay: c.delay }}
              className="rounded-2xl border border-slate-200 bg-white p-3.5 shadow-sm transition-all duration-500"
            >
              <div className="flex items-center gap-2 text-xs font-bold text-[#2563EB]">
                <PhoneIncoming className="h-3.5 w-3.5" />
                <span>{c.label}</span>
              </div>
              <p className="mt-1.5 text-xs font-semibold text-slate-800">{c.quote}</p>
            </div>
          ))}
        </div>

        <div className="rounded-2xl border border-blue-200 bg-blue-50/70 px-4 py-3 text-xs font-medium text-slate-700">
          One unified question drove our build:{" "}
          <strong className="text-slate-900">
            How can a business manage every customer interaction without losing control as it grows?
          </strong>
        </div>
      </div>

      {/* Right: Studio Hero + Team Orchestrators */}
      <div className="space-y-4 lg:col-span-6">
        <div className="relative overflow-hidden rounded-[26px] border border-slate-200 bg-white shadow-xl">
          <img
            src="/pitch/images/gym-banner-hero.png"
            alt="Multi-branch fitness studio operations"
            className="h-44 w-full object-cover object-center"
          />
          <div className="absolute inset-0 bg-gradient-to-t from-slate-900/75 via-slate-900/20 to-transparent" />
          <div className="absolute bottom-3 left-4 right-4 flex items-center justify-between text-white">
            <div>
              <div className="text-[11px] font-bold uppercase tracking-wider text-blue-200">
                Unified Multi-Branch Platform
              </div>
              <div className="text-sm font-extrabold">
                Enquiry → Assignment → Call → Outcome → Follow-Up
              </div>
            </div>
            <span className="inline-flex items-center gap-1 rounded-full bg-white/20 px-2.5 py-1 text-[11px] font-semibold backdrop-blur">
              <Users className="h-3.5 w-3.5" />
              4 Builders
            </span>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {TEAM_ORCHESTRATORS.map((member, idx) => {
            const Icon = roleIcons[idx % roleIcons.length];
            return (
              <div
                key={member.name}
                className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"
              >
                <div className="flex items-center gap-2.5">
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-blue-50 text-[#2563EB]">
                    <Icon className="h-4 w-4" />
                  </div>
                  <div>
                    <div className="text-sm font-extrabold text-slate-900">{member.name}</div>
                    <div className="text-[11px] font-bold text-[#2563EB]">{member.role}</div>
                  </div>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-slate-600">{member.focus}</p>
              </div>
            );
          })}
        </div>
      </div>
    </div>
    </div>
  );
}
