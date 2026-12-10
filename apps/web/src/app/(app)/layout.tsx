"use client";

import React, { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth-context";
import { AppShell } from "@/components/layout/AppShell";

export default function AuthenticatedLayout({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  if (loading || !user) {
    return (
      <div className="flex min-h-[100dvh] items-center justify-center bg-[var(--background)]">
        <div className="space-y-3 text-center">
          <div className="h-8 w-40 animate-pulse rounded-xl bg-[var(--surface-muted)] mx-auto" />
          <p className="text-xs text-[var(--muted-foreground)]">Verifying enterprise session...</p>
        </div>
      </div>
    );
  }

  return <AppShell>{children}</AppShell>;
}
