import type { Metadata } from "next";
import Link from "next/link";
import { BRAND } from "@/lib/brand";

export const metadata: Metadata = {
  title: "Terms of Service",
  description:
    "Terms governing trial enquiries, authorized CRM access, and telephony usage on SLAM Connect.",
};

export default function TermsPage() {
  return (
    <main className="mx-auto min-h-screen max-w-3xl px-6 py-12 text-slate-800">
      <div className="mb-8 flex items-center justify-between border-b border-slate-200 pb-4">
        <Link href="/" className="text-sm font-semibold text-slate-900 hover:underline">
          ← Back to {BRAND.appName}
        </Link>
        <Link href="/privacy" className="text-sm font-medium text-emerald-700 hover:underline">
          Privacy Policy
        </Link>
      </div>

      <article className="space-y-6 rounded-xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
        <header className="space-y-2">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Terms of Service</h1>
          <p className="text-sm text-slate-600">
            Effective Date: December 2026 · {BRAND.orgName} ({BRAND.appName})
          </p>
        </header>

        <section className="space-y-2 text-sm leading-relaxed text-slate-700">
          <h2 className="text-base font-semibold text-slate-900">1. Trial Enquiries</h2>
          <p>
            Submitting an enquiry through {BRAND.appName} requests a callback from the nearest{" "}
            {BRAND.orgName} studio branch. Trial slots are subject to branch capacity and age
            eligibility (18+).
          </p>
        </section>

        <section className="space-y-2 text-sm leading-relaxed text-slate-700">
          <h2 className="text-base font-semibold text-slate-900">2. Authorized Staff Access</h2>
          <p>
            Access to the CRM dashboard, caller workspace, recordings, and analytics is restricted
            to authorized personnel within their assigned organization and branch scope. Sharing
            credentials or bypassing branch-scoping controls is prohibited.
          </p>
        </section>

        <section className="space-y-2 text-sm leading-relaxed text-slate-700">
          <h2 className="text-base font-semibold text-slate-900">3. Acceptable Use</h2>
          <p>
            Automated scraping, spam submissions, or unauthorized load testing against public
            enquiry endpoints are prohibited and subject to rate limiting and IP blocking.
          </p>
        </section>
      </article>
    </main>
  );
}
