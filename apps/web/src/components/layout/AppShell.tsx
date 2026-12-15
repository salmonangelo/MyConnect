"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  Bell,
  Building2,
  CalendarClock,
  Headset,
  LayoutDashboard,
  LogOut,
  Mail,
  Menu,
  Mic,
  Phone,
  PhoneCall,
  PhoneForwarded,
  ShieldCheck,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch } from "@/lib/api-client";
import { useScopedEvents, type ScopedRealtimeEvent } from "@/hooks/use-scoped-events";
import type { NotificationItem } from "@/lib/types";
import { cn, formatUtcToLocal } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { BRAND, ROLE_LABELS } from "@/lib/brand";
import { PwaSupport } from "@/components/pwa/PwaSupport";

const RealtimeContext = React.createContext<ScopedRealtimeEvent | null>(null);
export function useLatestRealtimeEvent() {
  return React.useContext(RealtimeContext);
}

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  roles?: string[];
}

const NAV_ITEMS: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/workspace", label: "Call Workspace", icon: Headset },
  { href: "/ai-voice", label: "AI Voice Demo", icon: Mic },
  { href: "/leads", label: "CRM Leads", icon: Users },
  { href: "/calls", label: "Call History", icon: PhoneCall },
  { href: "/follow-ups", label: "Follow-ups", icon: CalendarClock },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
  {
    href: "/team",
    label: "Studios & Trainers",
    icon: Building2,
    roles: ["super_admin", "branch_admin", "team_leader"],
  },
  {
    href: "/routing",
    label: "Routing & Queue",
    icon: PhoneForwarded,
    roles: ["super_admin", "branch_admin", "team_leader"],
  },
  {
    href: "/telephony",
    label: "Central Telephony",
    icon: PhoneForwarded,
    roles: ["super_admin"],
  },
  {
    href: "/audit-logs",
    label: "Audit Logs",
    icon: ShieldCheck,
    roles: ["super_admin"],
  },
];

// Role labels imported from @/lib/brand

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const pathname = usePathname();
  const queryClient = useQueryClient();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [toastMsg, setToastMsg] = useState<string | null>(null);

  const { status: wsStatus, lastEvent } = useScopedEvents(Boolean(user), (ev) => {
    if (ev.event_type === "followup.due" || ev.event_type === "notification.created") {
      setToastMsg(String(ev.payload?.title || "New reminder notification"));
      setTimeout(() => setToastMsg(null), 5000);
    } else if (ev.event_type === "call.ai_completed") {
      setToastMsg("AI call completed — disposition auto-filled for review.");
      setTimeout(() => setToastMsg(null), 5000);
    } else if (ev.event_type === "call.ringing") {
      setToastMsg("Call ringing...");
      setTimeout(() => setToastMsg(null), 3500);
    }
  });

  const { data: notifications = [] } = useQuery({
    queryKey: ["notifications"],
    queryFn: () => apiFetch<NotificationItem[]>("/notifications"),
    enabled: Boolean(user),
    refetchInterval: wsStatus === "connected" ? 60000 : 15000,
  });

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const markAllRead = async () => {
    await apiFetch("/notifications/read-all", { method: "POST" });
    queryClient.invalidateQueries({ queryKey: ["notifications"] });
  };

  const visibleNav = NAV_ITEMS.filter(
    (item) => !item.roles || (user && item.roles.includes(user.role))
  );
  const userInitial = (user?.full_name?.trim().charAt(0) || user?.email?.trim().charAt(0) || "S").toUpperCase();

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-slate-50">
      <PwaSupport />

      {/* Full-Width Top Header */}
      <header className="theme-navbar relative z-30 flex h-16 shrink-0 items-center justify-between bg-white px-4 lg:px-6">
        <div className="flex items-center gap-3">
          <button
            type="button"
            aria-label="Open navigation menu"
            onClick={() => setMobileMenuOpen((v) => !v)}
            className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-[var(--border)] bg-white text-[var(--text-body)] hover:bg-[var(--surface-subtle)] lg:hidden"
          >
            {mobileMenuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>

          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-white shadow-sm">
                <PhoneCall className="h-4 w-4" />
              </div>
              <span className="text-base font-bold tracking-tight text-[var(--foreground)]">
                {BRAND.appName}
              </span>
            </div>
            <div className="hidden h-5 w-px bg-[var(--border)] sm:block" />
            <div className="hidden sm:block">
              <div className="text-xs font-semibold text-[var(--foreground)]">
                {user?.organization_name || BRAND.orgName}
              </div>
              <div className="text-[11px] text-[var(--muted-foreground)]">
                {user?.branch_name ? `Studio: ${user.branch_name}` : "Chennai Head Office Scope"}
              </div>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <Badge
            variant={wsStatus === "connected" ? "success" : "warning"}
            className="hidden sm:inline-flex gap-1.5"
          >
            <Activity className="h-3 w-3" />
            {wsStatus === "connected" ? "Live Events" : "Sync Polling"}
          </Badge>

          <div className="relative">
            <button
              type="button"
              aria-label="Notifications"
              onClick={() => setNotifOpen((v) => !v)}
              className="relative inline-flex h-9 w-9 items-center justify-center rounded-full border border-[var(--border)] bg-white text-[var(--text-body)] hover:bg-[var(--surface-subtle)]"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white">
                  {unreadCount}
                </span>
              )}
            </button>

            {notifOpen && (
              <div className="theme-popover absolute right-0 mt-2 w-80 rounded-2xl border border-blue-200 bg-white p-3.5 z-50">
                <div className="mb-2 flex items-center justify-between border-b border-[var(--border-subtle)] bg-white pb-2">
                  <span className="text-xs font-semibold text-[var(--foreground)]">Notifications</span>
                  {unreadCount > 0 && (
                    <button
                      type="button"
                      onClick={markAllRead}
                      className="text-xs font-medium text-blue-700 hover:underline"
                    >
                      Mark all read
                    </button>
                  )}
                </div>
                <div className="max-h-64 space-y-2 overflow-y-auto">
                  {notifications.length === 0 ? (
                    <p className="py-4 text-center text-xs text-[var(--muted-foreground)]">No notifications</p>
                  ) : (
                    notifications.slice(0, 10).map((n) => (
                      <div
                        key={n.id}
                        className={cn(
                          "rounded-xl border p-2.5 text-xs",
                          n.is_read
                            ? "border-slate-200 bg-white text-slate-700"
                            : "border-blue-200 bg-blue-50 text-slate-900"
                        )}
                      >
                        <div className="font-medium">{n.title}</div>
                        <div className="mt-0.5 text-[var(--text-body)]">{n.body}</div>
                        <div className="mt-1 text-[10px] text-[var(--muted-foreground)]">
                          {formatUtcToLocal(n.created_at)}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>

          {user && (
            <div
              title={user.full_name}
              className="flex h-9 w-9 items-center justify-center rounded-full bg-blue-600 text-xs font-bold text-white shadow-sm"
            >
              {userInitial}
            </div>
          )}
        </div>
      </header>

      <div className="flex min-h-0 flex-1 overflow-hidden">
        {/* Desktop Left Rail - Clean White with Blue Right Border & Glow */}
        <aside className="theme-sidebar relative z-20 hidden h-full w-64 shrink-0 flex-col overflow-hidden bg-white lg:flex">
          {user && (
            <div className="shrink-0 border-b border-[var(--sidebar-divider)] px-5 py-4">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-blue-600 text-sm font-bold text-white shadow-sm">
                  {userInitial}
                </div>
                <div className="min-w-0">
                  <div className="truncate text-sm font-semibold text-[var(--foreground)]">
                    {user.full_name}
                  </div>
                  <div className="mt-0.5 flex items-center gap-1.5">
                    <span className="truncate text-[11px] font-semibold uppercase tracking-wider text-[var(--sidebar-muted)]">
                      {ROLE_LABELS[user.role] || user.role}
                    </span>
                    {user.extension && (
                      <span className="font-mono-telemetry rounded-full border border-blue-200 bg-blue-50 px-1.5 py-0.5 text-[10px] font-medium text-blue-800">
                        {user.extension}
                      </span>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          <nav className="min-h-0 flex-1 space-y-1 overflow-y-auto px-4 py-3.5" aria-label="Primary navigation">
            {visibleNav.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "flex items-center gap-3 rounded-lg px-3.5 py-2 text-[15px] font-medium transition-colors",
                    active
                      ? "bg-blue-600 text-white"
                      : "bg-transparent text-slate-700 hover:bg-blue-50 hover:text-blue-700"
                  )}
                >
                  <Icon className="h-[18px] w-[18px] shrink-0" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>

          <div className="shrink-0 border-t border-[var(--sidebar-divider)] px-4 py-3">
            <div className="rounded-xl border border-[var(--border)] bg-white p-3 shadow-[0_6px_18px_-6px_rgba(30,64,175,0.16)]">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--sidebar-muted)]">
                Contact Support
              </div>
              <div className="mt-1.5 flex items-center gap-2 text-xs font-medium text-[var(--foreground)]">
                <Mail className="h-3.5 w-3.5 shrink-0 text-blue-600" />
                <span className="truncate">support@slamfit.example</span>
              </div>
              <div className="mt-1 flex items-center gap-2 text-xs font-medium text-[var(--foreground)]">
                <Phone className="h-3.5 w-3.5 shrink-0 text-blue-600" />
                <span className="font-mono-telemetry">+91 44 4000 1000</span>
              </div>
            </div>

            <Button
              variant="ghost"
              size="sm"
              onClick={logout}
              className="mt-2 h-8 w-full justify-start rounded-xl px-3 text-sm font-medium text-[var(--sidebar-fg)] hover:bg-[var(--sidebar-hover)] hover:text-[var(--foreground)]"
            >
              <LogOut className="h-4 w-4 text-[var(--sidebar-muted)]" />
              Logout
            </Button>
          </div>
        </aside>

        {/* Main Column */}
        <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">

          {/* Mobile Drawer Nav */}
          {mobileMenuOpen && (
            <div className="shrink-0 max-h-[65dvh] overflow-y-auto border-b border-[var(--sidebar-border)] bg-[var(--sidebar-bg)] p-3 text-[var(--sidebar-fg)] lg:hidden">
              <div className="grid grid-cols-2 gap-1.5">
                {visibleNav.map((item) => {
                  const Icon = item.icon;
                  const active = pathname === item.href;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      onClick={() => setMobileMenuOpen(false)}
                      className={cn(
                        "flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium",
                        active ? "bg-blue-600 text-white" : "bg-transparent text-slate-700 hover:bg-blue-50 hover:text-blue-700"
                      )}
                    >
                      <Icon className="h-4 w-4" />
                      <span>{item.label}</span>
                    </Link>
                  );
                })}
              </div>
              <Button
                variant="ghost"
                size="sm"
                onClick={logout}
                className="mt-2 w-full justify-start text-[var(--sidebar-fg)] hover:bg-[var(--sidebar-hover)] hover:text-[var(--foreground)]"
              >
                <LogOut className="h-3.5 w-3.5" />
                Logout
              </Button>
            </div>
          )}

          {toastMsg && (
            <div className="mx-4 mt-3 shrink-0 rounded-xl bg-blue-600 px-4 py-2.5 text-xs font-medium text-white shadow-sm lg:mx-6">
              {toastMsg}
            </div>
          )}

          {/* Page Content */}
          <RealtimeContext.Provider value={lastEvent}>
            <main className="min-h-0 flex-1 overflow-y-auto">
              <div className="flex min-h-full flex-col">
                <div className="mx-auto w-full max-w-[1440px] flex-1 p-6 pb-24 lg:p-8 lg:pb-10">
                  {children}
                </div>
                <footer className="border-t border-[var(--border-subtle)] bg-white px-4 py-3 text-center text-xs text-[var(--muted-foreground)] pb-20 lg:pb-3">
                  {BRAND.disclaimerFooter}
                </footer>
              </div>
            </main>
          </RealtimeContext.Provider>

          {/* Mobile Employee Quick Bottom Bar */}
          <nav
            aria-label="Mobile quick navigation"
            className="fixed bottom-0 left-0 right-0 z-30 flex border-t border-[var(--border)] bg-white shadow-[0_-4px_14px_-4px_rgba(59,130,246,0.12)] lg:hidden"
          >
            {[
              { href: "/workspace", label: "Dialer", icon: Headset },
              { href: "/leads", label: "Leads", icon: Users },
              { href: "/follow-ups", label: "Follow-ups", icon: CalendarClock },
              { href: "/analytics", label: "Stats", icon: BarChart3 },
            ].map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "flex flex-1 flex-col items-center justify-center py-2.5 text-[11px] font-medium",
                    active ? "text-blue-700" : "text-[var(--muted-foreground)]"
                  )}
                >
                  <Icon className="mb-0.5 h-4 w-4" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>
        </div>
      </div>
    </div>
  );
}
