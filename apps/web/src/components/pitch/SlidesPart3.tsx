"use client";

import React from "react";
import {
  ArrowRight,
  Building,
  CheckCircle2,
  Lock,
  PhoneCall,
  QrCode,
  ShieldCheck,
  UserCheck,
  UserX,
  Users,
} from "lucide-react";

const SLIDE_CARD =
  "relative flex h-[720px] w-[1280px] flex-col justify-between overflow-hidden rounded-[32px] border border-slate-200/90 bg-white/95 p-10 shadow-[0_24px_60px_-15px_rgba(37,99,235,0.16)]";

export function Slide11DataProtection() {
  const pillars = [
    { label: "Branch isolation", icon: Building },
    { label: "Private recordings", icon: Lock },
    { label: "Consent before calls", icon: CheckCircle2 },
    { label: "Instant access removal", icon: UserX },
    { label: "People and roles", icon: Users },
  ];

  return (
    <section
      id="scene-11"
      className="step"
      data-x="16000"
      data-y="0"
      data-z="-240"
      data-rotate-y="14"
      data-scale="1"
    >
      <div className={SLIDE_CARD}>
        <div>
          <span className="text-xs font-bold uppercase tracking-widest text-emerald-700">
            11 · Data Protection
          </span>
          <h2 className="mt-1 text-4xl font-extrabold tracking-tight text-slate-900">
            Customer privacy by architecture
          </h2>
        </div>

        {/* 5 security icons */}
        <div className="grid grid-cols-5 gap-4">
          {pillars.map((p) => {
            const Icon = p.icon;
            return (
              <div
                key={p.label}
                className="flex flex-col items-center rounded-2xl border border-slate-200 bg-slate-50 p-4 text-center"
              >
                <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-emerald-100 text-emerald-700">
                  <Icon className="h-6 w-6" />
                </div>
                <div className="mt-2.5 text-xs font-bold text-slate-800">{p.label}</div>
              </div>
            );
          })}
        </div>

        {/* Two paths side by side */}
        <div className="grid grid-cols-2 gap-6">
          <div className="rounded-3xl border border-emerald-200 bg-emerald-50/50 p-6">
            <div className="text-xs font-bold uppercase tracking-wider text-emerald-800">
              Path 1 · Name &amp; Number Stay on Our Server
            </div>
            <p className="mt-2 text-sm font-medium text-slate-700">
              Customer types <strong>name and number</strong>, and an opaque{" "}
              <strong>coded ID</strong> is created. Phone number never leaves our CRM &amp;
              telephony boundary.
            </p>
          </div>

          <div className="rounded-3xl border border-amber-200 bg-amber-50/60 p-6">
            <div className="text-xs font-bold uppercase tracking-wider text-amber-800">
              Path 2 · AI Sees Only the Coded ID
            </div>
            <p className="mt-2 text-sm font-medium text-slate-700">
              AI calls and asks questions knowing <strong>only the coded ID</strong> (zero name,
              zero phone), and our server joins the answers back to the right person.
            </p>
          </div>
        </div>

        <div className="flex items-center justify-center gap-2 rounded-2xl border border-slate-200 bg-slate-50 py-2.5 text-xs font-semibold text-slate-700">
          <ShieldCheck className="h-4 w-4 text-emerald-600" />
          Treated as personal data: consent, limited retention, deletion
        </div>
      </div>
    </section>
  );
}

export function Slide12DeploymentCost() {
  const myconnectComponents = [
    { label: "Hosting", placeholder: "COST_HOSTING", color: "bg-blue-600", width: "w-[24%]" },
    { label: "Telephony", placeholder: "COST_TELEPHONY", color: "bg-emerald-500", width: "w-[32%]" },
    { label: "AI Minutes", placeholder: "COST_AI_MINUTES", color: "bg-amber-500", width: "w-[28%]" },
    { label: "Security", placeholder: "COST_SECURITY", color: "bg-slate-700", width: "w-[16%]" },
  ];

  return (
    <section
      id="scene-12"
      className="step"
      data-x="17600"
      data-y="0"
      data-z="-120"
      data-rotate-y="8"
      data-scale="1"
    >
      <div className={SLIDE_CARD}>
        <div className="flex items-center justify-between">
          <div>
            <span className="text-xs font-bold uppercase tracking-widest text-blue-600">
              12 · Deployment Cost
            </span>
            <h2 className="mt-1 text-4xl font-extrabold tracking-tight text-slate-900">
              10–15 branches × 20–25 callers = 200–375 callers
            </h2>
          </div>
          <span className="rounded-full border border-slate-200 bg-slate-50 px-3.5 py-1 text-xs font-semibold text-slate-600">
            Scale Comparison
          </span>
        </div>

        <div className="space-y-6 rounded-3xl border border-slate-200 bg-slate-50/70 p-7">
          {/* MyConnect stacked bar */}
          <div className="space-y-2">
            <div className="flex items-center justify-between text-sm font-bold text-slate-900">
              <span>MyConnect Centralized Stack (Hosting + Telephony + AI Minutes + Security)</span>
              <span className="font-mono text-xs text-blue-700">Total: COST_TOTAL / mo</span>
            </div>
            <div className="flex h-12 w-full overflow-hidden rounded-2xl bg-slate-200 p-1 shadow-inner">
              {myconnectComponents.map((c) => (
                <div
                  key={c.label}
                  className={`${c.color} ${c.width} flex items-center justify-center text-[11px] font-bold text-white first:rounded-l-xl last:rounded-r-xl`}
                >
                  {c.label}: {c.placeholder}
                </div>
              ))}
            </div>
          </div>

          {/* Per-user CRM comparison bar */}
          <div className="space-y-2">
            <div className="flex items-center justify-between text-sm font-bold text-rose-800">
              <span>Traditional Per-User CRM Licences (200–375 seats)</span>
              <span className="font-mono text-sm">Rs 4.8–11.25 lakh / month</span>
            </div>
            <div className="h-12 w-full overflow-hidden rounded-2xl bg-rose-100 p-1">
              <div className="flex h-full w-full items-center justify-center rounded-xl bg-rose-500 text-xs font-bold text-white">
                Zoho Enterprise: ~Rs 2,400–3,000 / user / month + GST → Rs 4.8–11.25 lakh / month
              </div>
            </div>
            <p className="text-xs text-slate-500">
              Note: Zoho Enterprise figure (~Rs 2,400–3,000 per user per month plus GST) is a
              reseller figure, to be verified.
            </p>
          </div>
        </div>

        <div className="border-t border-slate-100 pt-4 text-xs text-slate-400">
          12 · Deployment Cost · Replace COST_HOSTING, COST_TELEPHONY, COST_AI_MINUTES, COST_SECURITY, COST_TOTAL placeholders
        </div>
      </div>
    </section>
  );
}

export function Slide13BusinessModel() {
  const tiers = [
    { name: "TIER_1", price: "PRICE_UNIT_1", items: ["Included: BRANCH_LIMIT_1", "Core routing & logs", "Role-based dashboard"] },
    { name: "TIER_2", price: "PRICE_UNIT_2", items: ["Included: BRANCH_LIMIT_2", "AI calling minutes bundle", "Knowledge base & QA"] },
    { name: "TIER_3", price: "PRICE_UNIT_3", items: ["Included: UNLIMITED / CUSTOM", "Dedicated telephony SLA", "Custom integrations"] },
  ];

  return (
    <section
      id="scene-13"
      className="step"
      data-x="19200"
      data-y="0"
      data-z="0"
      data-rotate-y="0"
      data-scale="1"
    >
      <div className={SLIDE_CARD}>
        <div className="flex items-center justify-between">
          <div>
            <span className="text-xs font-bold uppercase tracking-widest text-blue-600">
              13 · Business Model
            </span>
            <h2 className="mt-1 text-4xl font-extrabold tracking-tight text-slate-900">
              Multi-branch B2B SaaS + usage
            </h2>
          </div>
          <div className="rounded-xl border border-blue-200 bg-blue-50 px-4 py-2 text-xs font-bold text-blue-900">
            Who pays: Studio / Franchise HQ · Unit: <span className="font-mono">PRICE_UNIT</span>
          </div>
        </div>

        <div className="grid grid-cols-3 gap-6">
          {tiers.map((t, i) => (
            <div
              key={t.name}
              className={`flex flex-col justify-between rounded-3xl border p-7 shadow-sm ${
                i === 1 ? "border-blue-400 bg-blue-50/50" : "border-slate-200 bg-slate-50/70"
              }`}
            >
              <div>
                <div className="font-mono text-xs font-bold uppercase text-blue-700">{t.name}</div>
                <div className="mt-2 font-mono text-3xl font-black text-slate-900">{t.price}</div>
                <div className="mt-1 text-xs text-slate-500">per PRICE_UNIT</div>
              </div>
              <ul className="my-6 space-y-2.5 text-sm text-slate-700">
                {t.items.map((item) => (
                  <li key={item} className="flex items-center gap-2">
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
              <div className="rounded-xl bg-white py-2 text-center text-xs font-bold text-slate-700 shadow-xs">
                What is included: placeholder
              </div>
            </div>
          ))}
        </div>

        <div className="border-t border-slate-100 pt-4 text-xs text-slate-400">
          13 · Business Model · Fill PRICE_UNIT, TIER_1..TIER_3 &amp; included bundles
        </div>
      </div>
    </section>
  );
}

export function Slide14PilotTransition() {
  const phases = [
    { step: "Phase 1 · Pilot", detail: "1 studio with 3 branches", date: "DATE_PILOT_START" },
    { step: "Phase 2 · Review", detail: "Audit metrics & team feedback", date: "DATE_REVIEW" },
    { step: "Phase 3 · Rollout", detail: "Roll out to all branches", date: "DATE_ROLLOUT" },
  ];

  const metrics = [
    "First-response time",
    "Contact rate",
    "Trials booked",
    "Conversion",
  ];

  return (
    <section
      id="scene-14"
      className="step"
      data-x="20800"
      data-y="0"
      data-z="-120"
      data-rotate-y="-8"
      data-scale="1"
    >
      <div className={SLIDE_CARD}>
        <div>
          <span className="text-xs font-bold uppercase tracking-widest text-blue-600">
            14 · Pilot &amp; Transition
          </span>
          <h2 className="mt-1 text-4xl font-extrabold tracking-tight text-slate-900">
            Controlled rollout with clear success gates
          </h2>
        </div>

        <div className="grid grid-cols-3 items-center gap-6">
          {phases.map((p, idx) => (
            <div key={p.step} className="relative rounded-3xl border border-slate-200 bg-slate-50/70 p-6">
              <div className="flex items-center justify-between">
                <span className="rounded-full bg-blue-600 px-3 py-1 text-xs font-bold text-white">
                  {p.step}
                </span>
                {idx < 2 && <ArrowRight className="h-4 w-4 text-slate-400" />}
              </div>
              <div className="mt-4 text-xl font-extrabold text-slate-900">{p.detail}</div>
              <div className="mt-2 font-mono text-xs font-semibold text-blue-700">
                Target: {p.date}
              </div>
            </div>
          ))}
        </div>

        <div className="rounded-3xl border border-emerald-200 bg-emerald-50/50 p-6">
          <div className="mb-3 text-xs font-bold uppercase tracking-wider text-emerald-800">
            Success Measures
          </div>
          <div className="grid grid-cols-4 gap-4">
            {metrics.map((m) => (
              <div
                key={m}
                className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-white px-4 py-3 text-sm font-bold text-slate-800 shadow-xs"
              >
                <UserCheck className="h-4 w-4 shrink-0 text-emerald-600" />
                {m}
              </div>
            ))}
          </div>
        </div>

        <div className="border-t border-slate-100 pt-4 text-xs text-slate-400">
          14 · Pilot &amp; Transition · Replace DATE_PILOT_START, DATE_REVIEW, DATE_ROLLOUT
        </div>
      </div>
    </section>
  );
}

export function Slide15Close() {
  return (
    <section
      id="scene-15"
      className="step"
      data-x="22400"
      data-y="0"
      data-z="0"
      data-rotate-y="0"
      data-scale="1"
    >
      <div className={SLIDE_CARD}>
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold uppercase tracking-widest text-blue-600">
            15 · Close
          </span>
          <span className="rounded-full border border-slate-200 bg-slate-50 px-3.5 py-1 text-xs font-semibold text-slate-600">
            MyConnect · The Orchestrators
          </span>
        </div>

        <div className="grid grid-cols-12 items-center gap-8">
          <div className="col-span-4">
            <img
              src="/pitch/images/arjun-customer.png"
              alt="Customer smiling after instant trial booking"
              className="h-[370px] w-full rounded-3xl border border-slate-200 object-cover shadow-lg"
            />
          </div>

          <div className="col-span-5 space-y-4">
            <h2 className="text-5xl font-black leading-tight tracking-tight text-slate-900">
              Every enquiry answered. Every lead owned.
            </h2>
            <p className="text-base text-slate-600">
              Thank you. Try the live 2-field enquiry form right now by scanning the QR code.
            </p>
            <div className="inline-flex items-center gap-2 rounded-full bg-blue-600 px-4 py-2 text-xs font-bold text-white">
              <PhoneCall className="h-4 w-4" />
              Live Demo Ready
            </div>
          </div>

          <div className="col-span-3 flex flex-col items-center rounded-3xl border-2 border-dashed border-blue-300 bg-blue-50/60 p-6 text-center">
            <div className="flex h-44 w-44 flex-col items-center justify-center rounded-2xl bg-white shadow-sm">
              <QrCode className="h-24 w-24 text-slate-800" />
              <span className="mt-2 font-mono text-[11px] font-bold text-blue-700">
                QR → FORM_URL
              </span>
            </div>
            <p className="mt-4 text-sm font-bold text-slate-900">
              Scan and fill in your name and number.
            </p>
          </div>
        </div>

        <div className="border-t border-slate-100 pt-4 text-xs text-slate-400">
          15 · Close · Replace QR placeholder with Python-generated QR once FORM_URL is supplied
        </div>
      </div>
    </section>
  );
}
