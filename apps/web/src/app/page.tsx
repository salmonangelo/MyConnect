import type { Metadata } from "next";
import Link from "next/link";
import { BRAND } from "@/lib/brand";

export const metadata: Metadata = {
  title: "Home",
  description:
    "SLAM Connect — Centralized multi-studio telecalling, trial booking CRM, and live fitness consultant workspaces across Chennai.",
};

export default function HomePage() {
  return (
    <main className="flex min-h-[100dvh] flex-col justify-between bg-blue-50 px-6 py-12 text-[var(--text-body)]">
      <div className="theme-card mx-auto my-auto w-full max-w-xl rounded-3xl border p-8">
        <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-800">
          {BRAND.orgName} • {BRAND.city}
        </div>
        <h1 className="text-3xl font-extrabold tracking-tight text-[var(--foreground)]">
          {BRAND.appName}
        </h1>
        <p className="mt-2 text-sm leading-relaxed text-[var(--text-body)]">
          Centralized multi-studio telecalling, trial booking CRM, and live fitness consultant
          workspaces across Chennai.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link
            href="/login"
            className="inline-flex h-10 items-center justify-center rounded-xl bg-blue-600 px-5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-blue-700 active:bg-blue-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/40"
          >
            Studio Staff Sign In
          </Link>
          <Link
            href="/enquiry"
            className="inline-flex h-10 items-center justify-center rounded-xl border border-[var(--border)] bg-white px-5 text-sm font-semibold text-[var(--foreground)] transition hover:bg-[var(--surface-subtle)]"
          >
            Book a Free Trial
          </Link>
          <Link
            href="/pitch"
            className="inline-flex h-10 items-center justify-center rounded-xl border border-slate-900 bg-slate-900 px-5 text-sm font-semibold text-lime-300 transition hover:bg-slate-800"
          >
            StartupTN Pitch Story →
          </Link>
        </div>
      </div>
      <footer className="space-y-1 text-center text-xs text-[var(--muted-foreground)]">
        <div>{BRAND.disclaimerFooter}</div>
        <div className="flex items-center justify-center gap-3">
          <Link href="/privacy" className="underline hover:text-slate-900">
            Privacy Policy
          </Link>
          <span>·</span>
          <Link href="/terms" className="underline hover:text-slate-900">
            Terms of Service
          </Link>
        </div>
      </footer>
    </main>
  );
}
