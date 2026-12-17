"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

const STORAGE_KEY = "slam_connect_privacy_ack_v1";

export function ConsentBanner() {
  const pathname = usePathname();
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    if (pathname?.startsWith("/pitch")) return;
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (!saved) setVisible(true);
    } catch {
      // Ignore storage access errors in restricted browsers
    }
  }, [pathname]);

  if (pathname?.startsWith("/pitch") || !visible) return null;

  const handleChoice = (choice: "accepted" | "essential") => {
    try {
      window.localStorage.setItem(STORAGE_KEY, choice);
    } catch {
      // Ignore storage errors
    }
    setVisible(false);
  };

  return (
    <aside
      aria-label="Privacy and storage notice"
      className="fixed bottom-3 left-3 right-3 z-50 mx-auto max-w-2xl rounded-xl border border-slate-300 bg-white/95 p-4 shadow-lg backdrop-blur"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-xs leading-relaxed text-slate-700">
          We use essential browser storage for staff sign-in sessions and cookie-less analytics to
          monitor performance. Read our{" "}
          <Link href="/privacy" className="font-semibold text-emerald-700 underline">
            Privacy Policy
          </Link>{" "}
          and{" "}
          <Link href="/terms" className="font-semibold text-emerald-700 underline">
            Terms
          </Link>
          .
        </p>
        <div className="flex shrink-0 items-center gap-2">
          <button
            type="button"
            onClick={() => handleChoice("essential")}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50"
          >
            Essential Only
          </button>
          <button
            type="button"
            onClick={() => handleChoice("accepted")}
            className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
          >
            Accept
          </button>
        </div>
      </div>
    </aside>
  );
}
