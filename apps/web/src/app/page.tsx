import Link from "next/link";
import { BRAND } from "@/lib/brand";

export default function HomePage() {
  return (
    <main className="flex min-h-[100dvh] flex-col justify-between bg-zinc-950 px-6 py-12 text-zinc-100">
      <div className="mx-auto my-auto w-full max-w-xl rounded-xl border border-zinc-800 bg-zinc-900/90 p-8 shadow-lg">
        <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-red-500/40 bg-red-600/15 px-3 py-1 text-xs font-semibold text-red-400">
          {BRAND.orgName} • {BRAND.city}
        </div>
        <h1 className="text-3xl font-extrabold tracking-tight text-white">
          {BRAND.appName}
        </h1>
        <p className="mt-2 text-sm leading-relaxed text-zinc-300">
          Centralized multi-studio telecalling, trial booking CRM, and live fitness consultant
          workspaces across Chennai.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link
            href="/login"
            className="inline-flex h-10 items-center justify-center rounded-md bg-red-600 px-5 text-sm font-semibold text-white transition hover:bg-red-700"
          >
            Studio Staff Sign In
          </Link>
          <Link
            href="/enquiry"
            className="inline-flex h-10 items-center justify-center rounded-md border border-zinc-700 bg-zinc-950 px-5 text-sm font-semibold text-zinc-100 transition hover:bg-zinc-800"
          >
            Book a Free Trial
          </Link>
        </div>
      </div>
      <footer className="text-center text-xs text-zinc-500">{BRAND.disclaimerFooter}</footer>
    </main>
  );
}
