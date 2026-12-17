"use client";

import React, { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth-context";
import {
  getDefaultRouteForRole,
  getLegacyCallsLeadsRedirect,
  isRouteAllowedForRole,
} from "@/lib/role-routes";
import { AppShell } from "@/components/layout/AppShell";

export default function AuthenticatedLayout({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const isAuthorizedRoute = user ? isRouteAllowedForRole(pathname, user.role) : true;
  const legacyRedirect = getLegacyCallsLeadsRedirect(pathname);

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    } else if (!loading && user && !isRouteAllowedForRole(pathname, user.role)) {
      router.replace(getDefaultRouteForRole(user.role));
    } else if (!loading && user && legacyRedirect) {
      router.replace(legacyRedirect);
    }
  }, [loading, user, pathname, legacyRedirect, router]);

  if (loading || !user || !isAuthorizedRoute || Boolean(legacyRedirect)) {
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
