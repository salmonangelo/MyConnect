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
  Menu,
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

  return (
    <div className="min-h-[100dvh] bg-slate-50">
      <PwaSupport />

      <div className="flex min-h-[100dvh]">
        {/* Desktop Left Rail */}
        <aside className="hidden w-60 shrink-0 flex-col bg-zinc-950 text-zinc-300 lg:flex">
          <div className="flex h-16 items-center gap-2.5 border-b border-zinc-800 px-5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-red-600 text-white">
              <PhoneCall className="h-4 w-4" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-white">{BRAND.appName}</div>
              <div className="text-[11px] text-zinc-400">{BRAND.orgName}</div>
            </div>
          </div>

          <nav className="flex-1 space-y-1 p-3" aria-label="Primary navigation">
            {visibleNav.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "flex items-center gap-3 rounded-md px-3 py-2.5 text-sm font-medium transition-colors",
                    active
                      ? "bg-red-600 text-white"
                      : "text-zinc-300 hover:bg-zinc-900 hover:text-white"
                  )}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>

          {user && (
            <div className="border-t border-slate-800 p-4 text-xs">
              <div className="font-medium text-white">{user.full_name}</div>
              <div className="text-slate-400">{user.email}</div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-200">
                  {ROLE_LABELS[user.role] || user.role}
                </span>
                {user.extension && (
                  <span className="font-mono-telemetry rounded bg-slate-800 px-2 py-0.5 text-[11px] text-blue-300">
                    {user.extension}
                  </span>
                )}
              </div>
              <Button
                variant="ghost"
                size="sm"
                onClick={logout}
                className="mt-3 w-full justify-start text-slate-300 hover:bg-slate-800 hover:text-white"
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign out
              </Button>
            </div>
          )}
        </aside>

        {/* Main Column */}
        <div className="flex min-w-0 flex-1 flex-col">
          {/* Top Header */}
          <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-slate-200 bg-white px-4 lg:px-6">
            <div className="flex items-center gap-3">
              <button
                type="button"
                aria-label="Open navigation menu"
                onClick={() => setMobileMenuOpen((v) => !v)}
                className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-slate-200 text-slate-700 lg:hidden"
              >
                {mobileMenuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
              </button>
              <div>
                <div className="text-sm font-semibold text-zinc-900">
                  {user?.organization_name || BRAND.orgName}
                </div>
                <div className="text-xs text-zinc-500">
                  {user?.branch_name ? `Studio: ${user.branch_name}` : "Chennai Head Office Scope"}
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
                  className="relative inline-flex h-9 w-9 items-center justify-center rounded-md border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                >
                  <Bell className="h-4 w-4" />
                  {unreadCount > 0 && (
                    <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white">
                      {unreadCount}
                    </span>
                  )}
                </button>

                {notifOpen && (
                  <div className="absolute right-0 mt-2 w-80 rounded-lg border border-slate-200 bg-white p-3 shadow-lg z-50">
                    <div className="mb-2 flex items-center justify-between">
                      <span className="text-xs font-semibold text-slate-900">Notifications</span>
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
                        <p className="py-4 text-center text-xs text-slate-500">No notifications</p>
                      ) : (
                        notifications.slice(0, 10).map((n) => (
                          <div
                            key={n.id}
                            className={cn(
                              "rounded-md border p-2.5 text-xs",
                              n.is_read
                                ? "border-slate-100 bg-slate-50 text-slate-600"
                                : "border-blue-100 bg-blue-50 text-slate-900"
                            )}
                          >
                            <div className="font-medium">{n.title}</div>
                            <div className="mt-0.5 text-slate-600">{n.body}</div>
                            <div className="mt-1 text-[10px] text-slate-400">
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
                <Badge variant="info" className="hidden md:inline-flex">
                  {ROLE_LABELS[user.role] || user.role}
                </Badge>
              )}
            </div>
          </header>

          {/* Mobile Drawer Nav */}
          {mobileMenuOpen && (
            <div className="border-b border-slate-200 bg-slate-900 p-3 text-slate-200 lg:hidden">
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
                        "flex items-center gap-2 rounded-md px-3 py-2 text-xs font-medium",
                        active ? "bg-blue-700 text-white" : "hover:bg-slate-800"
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
                className="mt-2 w-full justify-start text-slate-300 hover:bg-slate-800"
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign out
              </Button>
            </div>
          )}

          {toastMsg && (
            <div className="mx-4 mt-3 rounded-md border border-blue-200 bg-blue-50 px-4 py-2 text-xs font-medium text-blue-800 lg:mx-6">
              {toastMsg}
            </div>
          )}

          {/* Page Content */}
          <RealtimeContext.Provider value={lastEvent}>
            <main className="mx-auto w-full max-w-[1440px] flex-1 p-4 pb-24 lg:p-6 lg:pb-8">
              {children}
            </main>
          </RealtimeContext.Provider>

          <footer className="border-t border-zinc-200 bg-white px-4 py-3 text-center text-xs text-zinc-500 pb-20 lg:pb-3">
            {BRAND.disclaimerFooter}
          </footer>

          {/* Mobile Employee Quick Bottom Bar */}
          <nav
            aria-label="Mobile quick navigation"
            className="fixed bottom-0 left-0 right-0 z-30 flex border-t border-slate-200 bg-white lg:hidden"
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
                    active ? "text-blue-700" : "text-slate-500"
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
