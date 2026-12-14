import type { Metadata } from "next";
import Link from "next/link";
import { BRAND } from "@/lib/brand";

export const metadata: Metadata = {
  title: "Privacy Policy",
  description:
    "How SLAM Connect collects, protects, and manages trial enquiry data, call recordings, and Do-Not-Call preferences.",
};

export default function PrivacyPage() {
  return (
    <main className="mx-auto min-h-screen max-w-3xl px-6 py-12 text-slate-800">
      <div className="mb-8 flex items-center justify-between border-b border-slate-200 pb-4">
        <Link href="/" className="text-sm font-semibold text-slate-900 hover:underline">
          ← Back to {BRAND.appName}
        </Link>
        <Link href="/terms" className="text-sm font-medium text-emerald-700 hover:underline">
          Terms of Service
        </Link>
      </div>

      <article className="space-y-6 rounded-xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
        <header className="space-y-2">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Privacy Policy</h1>
          <p className="text-sm text-slate-600">
            Effective Date: December 2026 · {BRAND.orgName} ({BRAND.appName})
          </p>
        </header>

        <section className="space-y-2 text-sm leading-relaxed text-slate-700">
          <h2 className="text-base font-semibold text-slate-900">1. Information We Collect</h2>
          <p>
            When you submit a free trial or membership enquiry, we collect your name, phone number
            (normalized to E.164 format), age, fitness goal, and Chennai area or pincode solely to
            match you with the nearest studio branch and schedule your trial session.
          </p>
        </section>

        <section className="space-y-2 text-sm leading-relaxed text-slate-700">
          <h2 className="text-base font-semibold text-slate-900">
            2. Call Recordings &amp; AI Voice Processing
          </h2>
          <p>
            Voice calls and AI-assisted follow-up conversations may be recorded and transcribed for
            quality assurance, coaching, and lead qualification. Recordings are stored privately and
            restricted to authorized branch and organization administrators with full audit logging.
          </p>
        </section>

        <section className="space-y-2 text-sm leading-relaxed text-slate-700">
          <h2 className="text-base font-semibold text-slate-900">
            3. Browser Storage, Cookies &amp; Analytics
          </h2>
          <p>
            {BRAND.appName} uses essential browser storage (`sessionStorage`) for authenticated staff
            sessions and `localStorage` to remember your privacy notice choice. We use privacy-first,
            cookie-less web analytics to measure page performance and reliability without cross-site
            advertising trackers.
          </p>
        </section>

        <section className="space-y-2 text-sm leading-relaxed text-slate-700">
          <h2 className="text-base font-semibold text-slate-900">
            4. Consent &amp; Do-Not-Call (DNC) Rights
          </h2>
          <p>
            Enquiries require explicit consent before contact. You may opt out of calls or AI voice
            outreach at any time by asking our team or mentioning Do-Not-Call during a session; your
            number is immediately flagged and blocked from further automated outreach.
          </p>
        </section>
      </article>
    </main>
  );
}
