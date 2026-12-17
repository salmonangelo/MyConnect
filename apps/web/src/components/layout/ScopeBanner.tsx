"use client";

import React from "react";
import { Filter } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { getScopeLabel } from "@/lib/role-routes";

export function ScopeBanner() {
  const { user } = useAuth();
  if (!user) return null;

  return (
    <div
      data-testid="scope-banner"
      className="mb-4 flex items-center gap-2 rounded-xl border border-blue-200 bg-blue-50/70 px-3.5 py-2 text-xs font-medium text-blue-900"
    >
      <Filter className="h-3.5 w-3.5 shrink-0 text-blue-700" />
      <span>{getScopeLabel(user.role, user.branch_name)}</span>
    </div>
  );
}
