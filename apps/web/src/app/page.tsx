import Link from "next/link";
import { BRAND } from "@/lib/brand";

export default function HomePage() {
  return (
    <main className="flex min-h-[100dvh] flex-col justify-between bg-[var(--background)] px-6 py-12 text-[var(--text-body)]">
      <div className="theme-card mx-auto my-auto w-full max-w-xl rounded-2xl border p-8">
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
            className="inline-flex h-10 items-center justify-center rounded-xl bg-gradient-to-r from-blue-600 to-blue-700 px-5 text-sm font-semibold text-white shadow-[0_4px_12px_-2px_rgba(37,99,235,0.32)] transition hover:from-blue-700 hover:to-blue-800"
          >
            Studio Staff Sign In
          </Link>
          <Link
            href="/enquiry"
            className="inline-flex h-10 items-center justify-center rounded-xl border border-[var(--border)] bg-white px-5 text-sm font-semibold text-[var(--foreground)] transition hover:bg-[var(--surface-subtle)]"
          >
            Book a Free Trial
          </Link>
        </div>
      </div>
      <footer className="text-center text-xs text-[var(--muted-foreground)]">{BRAND.disclaimerFooter}</footer>
    </main>
  );
}
