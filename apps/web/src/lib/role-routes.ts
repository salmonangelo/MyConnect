import type { RoleName } from "@/lib/types";

const ROLE_ALLOWED_PREFIXES: Record<RoleName, string[]> = {
  super_admin: [
    "/dashboard",
    "/calls-leads",
    "/calls",
    "/workspace",
    "/leads",
    "/follow-ups",
    "/team",
    "/analytics",
    "/telephony",
    "/audit-logs",
    "/routing",
    "/customers",
    "/ai-voice",
    "/knowledge-base",
  ],
  branch_admin: [
    "/dashboard",
    "/calls-leads",
    "/calls",
    "/workspace",
    "/leads",
    "/follow-ups",
    "/analytics",
    "/customers",
    "/ai-voice",
    "/knowledge-base",
  ],
  team_leader: [
    "/dashboard",
    "/calls-leads",
    "/calls",
    "/workspace",
    "/leads",
    "/follow-ups",
    "/customers",
    "/ai-voice",
    "/knowledge-base",
  ],
  employee: ["/calls-leads", "/workspace", "/leads", "/follow-ups", "/customers"],
};

const LEGACY_REDIRECTS: Record<string, string> = {
  "/workspace": "/calls-leads",
  "/leads": "/calls-leads?tab=leads",
  "/follow-ups": "/calls-leads",
  "/calls": "/calls-leads?tab=logs",
  "/ai-voice": "/calls-leads?tab=ai-calling",
};

export function getDefaultRouteForRole(role?: string | null): string {
  return role === "employee" ? "/calls-leads" : "/dashboard";
}

export function isRouteAllowedForRole(pathname: string, role?: string | null): boolean {
  if (!role || !(role in ROLE_ALLOWED_PREFIXES)) return false;
  const prefixes = ROLE_ALLOWED_PREFIXES[role as RoleName];
  return prefixes.some((prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`));
}

export function getLegacyCallsLeadsRedirect(pathname: string): string | null {
  return LEGACY_REDIRECTS[pathname] ?? null;
}

export function getScopeLabel(role?: string | null, branchName?: string | null): string {
  if (role === "super_admin") return "Showing: All Branches";
  if (role === "branch_admin") {
    if (!branchName) return "Showing: Studio only";
    const normalized = branchName.toLowerCase().includes("studio")
      ? branchName
      : `${branchName} Studio`;
    return `Showing: ${normalized} only`;
  }
  if (role === "team_leader") return "Showing: My Team";
  if (role === "employee") return "Showing: My Leads";
  return "Showing: Scoped Workspace";
}
