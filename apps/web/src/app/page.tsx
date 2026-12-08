import Link from "next/link";

export default function HomePage() {
  return (
    <main className="flex min-h-[100dvh] flex-col items-center justify-center bg-slate-50 px-6 py-16">
      <div className="w-full max-w-xl rounded-lg border border-slate-200 bg-white p-8 shadow-sm">
        <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-medium text-blue-700">
          Enterprise Telecalling ERP & CRM
        </div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          MY CONNECT
        </h1>
        <p className="mt-2 text-sm leading-relaxed text-slate-600">
          Centralized multi-branch telephony, scoped CRM pipelines, and live agent workspaces.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link
            href="/login"
            className="inline-flex h-10 items-center justify-center rounded-md bg-blue-700 px-5 text-sm font-medium text-white transition hover:bg-blue-800"
          >
            Sign in to Workspace
          </Link>
        </div>
      </div>
    </main>
  );
}
