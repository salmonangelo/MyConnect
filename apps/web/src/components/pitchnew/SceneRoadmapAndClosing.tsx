"use client";

import React from "react";
import Link from "next/link";
import { ArrowRight, MapPin, Rocket } from "lucide-react";
import { TEAM_ORCHESTRATORS } from "./pitch-data";

export function SceneBeachheadRoadmap() {
  return (
    <div id="scene-11" className="step" data-x="-2400" data-y="2200" data-z="80" data-rotate="-3" data-scale="1.04">
      <div className="mx-auto grid w-full max-w-[1280px] grid-cols-1 items-center gap-6 lg:grid-cols-12">
      {/* Left: Focused Expansion Milestones from pitch.md Slide 17 */}
      <div className="space-y-4 lg:col-span-5">
        <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3.5 py-1 text-xs font-semibold uppercase tracking-widest text-[#2563EB]">
          <span>11 · Beachhead to Platform Roadmap</span>
        </div>

        <h2 className="text-3xl font-extrabold leading-[1.08] tracking-tight text-slate-900 sm:text-4xl">
          10 Chennai studios first.{" "}
          <span className="text-[#2563EB]">Multi-industry platform next.</span>
        </h2>

        <p className="text-sm leading-relaxed text-slate-600">
          Same core platform, adapted workflows — never rebuilding from scratch for each vertical.
        </p>

        <div className="space-y-2.5">
          {[
            {
              phase: "Phase 1 · Beachhead",
              title: "10 Design-Partner Studios in Chennai",
              desc: "Prove repeatable lead capture, routing, AI calling & follow-up conversion.",
            },
            {
              phase: "Phase 2 · Regional Chains",
              title: "Bengaluru & Hyderabad Fitness Chains",
              desc: "Scale multi-branch governance and super-admin visibility across South India.",
            },
            {
              phase: "Phase 3 · Adjacent Services",
              title: "Physiotherapy, Yoga, Salons, Clinics & Coaching",
              desc: "Become the customer communication & accountability layer for multi-branch businesses.",
            },
          ].map((item) => (
            <div
              key={item.phase}
              className="rounded-2xl border border-slate-200 bg-white p-3.5 shadow-sm"
            >
              <div className="text-[11px] font-extrabold uppercase tracking-wider text-[#2563EB]">
                {item.phase}
              </div>
              <div className="mt-0.5 text-sm font-extrabold text-slate-900">{item.title}</div>
              <p className="mt-0.5 text-xs text-slate-600">{item.desc}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Right: Embedded btp.jpg AS-IS (full-bleed, uncropped, not redrawn) */}
      <div className="lg:col-span-7">
        <div className="overflow-hidden rounded-[26px] border border-slate-200 bg-white p-2 shadow-xl">
          <img
            src="/pitch/images/btp.jpg"
            alt="SLAM Connect Beachhead to Platform Investor Roadmap"
            className="h-auto max-h-[520px] w-full rounded-2xl object-contain"
          />
        </div>
      </div>
    </div>
    </div>
  );
}

export function SceneClosingNew() {
  return (
    <div id="scene-12" className="step" data-x="-2400" data-y="1100" data-z="320" data-scale="1.1">
      <div className="mx-auto w-full max-w-[1280px]">
      <div className="relative overflow-hidden rounded-[32px] border border-slate-200 bg-white shadow-2xl">
        <div className="relative h-56 w-full sm:h-64">
          <img
            src="/pitch/images/chennai-skyline.png"
            alt="Chennai skyline"
            className="h-full w-full object-cover object-center"
          />
          <div className="absolute inset-0 bg-gradient-to-t from-white via-white/40 to-slate-900/35" />
          <div className="absolute left-6 top-6 inline-flex items-center gap-2 rounded-full bg-white/90 px-3.5 py-1.5 text-xs font-extrabold text-slate-900 shadow-sm backdrop-blur">
            <MapPin className="h-3.5 w-3.5 text-[#2563EB]" />
            <span>Team Orchestrators · StartupTN</span>
          </div>
        </div>

        <div className="grid grid-cols-1 items-center gap-6 px-6 pb-8 pt-2 sm:px-10 lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-8">
            <h2 className="text-3xl font-extrabold leading-tight tracking-tight text-slate-900 sm:text-5xl">
              Every Lead. Every Branch.{" "}
              <span className="text-[#2563EB]">Every Opportunity.</span>
            </h2>
            <p className="max-w-2xl text-base leading-relaxed text-slate-600">
              A business doesn&apos;t just need more enquiries — it needs to make sure every enquiry
              is handled, every callback is remembered, and every branch is accountable.
            </p>
            <div className="flex flex-wrap gap-2">
              {TEAM_ORCHESTRATORS.map((m) => (
                <span
                  key={m.name}
                  className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-bold text-slate-700"
                >
                  {m.name} · {m.role}
                </span>
              ))}
            </div>

            <div className="flex flex-wrap gap-3 pt-2">
              <Link
                href="/enquiry"
                className="inline-flex h-11 items-center gap-2 rounded-xl bg-[#2563EB] px-6 text-sm font-bold text-white shadow-md shadow-blue-600/25 transition hover:bg-blue-700"
              >
                <Rocket className="h-4 w-4" />
                Try Live Enquiry → Exotel AI Call
              </Link>
              <Link
                href="/calls-leads"
                className="inline-flex h-11 items-center gap-2 rounded-xl border border-slate-300 bg-white px-5 text-sm font-bold text-slate-800 transition hover:bg-slate-50"
              >
                Open Live CRM Workspace
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>

          <div className="flex flex-col items-center justify-center rounded-3xl border border-slate-200 bg-slate-50 p-5 text-center lg:col-span-4">
            <div className="flex h-36 w-36 items-center justify-center rounded-2xl border border-slate-200 bg-white p-2 shadow-sm">
              <img
                src="/pitch/images/enquiry-qr.svg"
                alt="QR code for https://slam-connect-pitch.vercel.app/enquiry"
                className="h-full w-full object-contain"
              />
            </div>
            <div className="mt-3 text-xs font-extrabold text-slate-900">
              Scan for Live Trial &amp; AI Call
            </div>
            <div className="mt-0.5 text-[11px] text-slate-500">
              <span className="font-mono font-semibold text-[#2563EB]">
                slam-connect-pitch.vercel.app/enquiry
              </span>
              <br />
              or dial <strong className="text-slate-800">04446311143</strong>
            </div>
          </div>
        </div>
      </div>
    </div>
    </div>
  );
}
