"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  Bell,
  Building2,
  Headset,
  LayoutDashboard,
  LogOut,
  Mail,
  Menu,
  MoreVertical,
  Phone,
  PhoneCall,
  PhoneForwarded,
  ShieldCheck,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch } from "@/lib/api-client";
import { useScopedEvents, type ScopedRealtimeEvent } from "@/hooks/use-scoped-events";
import type { NotificationItem } from "@/lib/types";
import {
  isSoundEnabled,
  playClick,
  playIncoming,
  setSoundEnabled,
} from "@/lib/sound";
import { cn, formatUtcToLocal } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { BRAND, ROLE_LABELS } from "@/lib/brand";
import { PwaSupport } from "@/components/pwa/PwaSupport";
import { ScopeBanner } from "@/components/layout/ScopeBanner";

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
  {
    href: "/dashboard",
    label: "Dashboard",
    icon: LayoutDashboard,
    roles: ["super_admin", "branch_admin", "team_leader"],
  },
  {
    href: "/calls-leads",
    label: "Calls & Leads",
    icon: Headset,
    roles: ["super_admin", "branch_admin", "team_leader", "employee"],
  },
  {
    href: "/calls",
    label: "Call Logs",
    icon: PhoneCall,
    roles: ["super_admin", "branch_admin", "team_leader"],
  },
  {
    href: "/team",
    label: "Studios & Trainers",
    icon: Building2,
    roles: ["super_admin"],
  },
  {
    href: "/analytics",
    label: "Analytics",
    icon: BarChart3,
    roles: ["super_admin", "branch_admin"],
  },
  {
    href: "/telephony",
    label: "Phone Lines",
    icon: PhoneForwarded,
    roles: ["super_admin"],
  },
  {
    href: "/audit-logs",
    label: "Activity Log",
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
  const [notifMenuOpen, setNotifMenuOpen] = useState(false);
  const [notifFilter, setNotifFilter] = useState<"all" | "unread">("all");
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const [soundEnabled, setSoundEnabledState] = useState(true);
  const notifRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setSoundEnabledState(isSoundEnabled());
  }, []);

  useEffect(() => {
    if (!notifOpen) return;

    const handlePointerDown = (event: MouseEvent) => {
      if (notifRef.current && !notifRef.current.contains(event.target as Node)) {
        setNotifOpen(false);
        setNotifMenuOpen(false);
      }
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setNotifOpen(false);
        setNotifMenuOpen(false);
      }
    };

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [notifOpen]);

  useEffect(() => {
    setNotifOpen(false);
    setNotifMenuOpen(false);
  }, [pathname]);

  const handleToggleSound = () => {
    const next = !soundEnabled;
    setSoundEnabled(next);
    setSoundEnabledState(next);
    if (next) {
      playClick();
    }
  };

  const { status: wsStatus, lastEvent } = useScopedEvents(Boolean(user), (ev) => {
    if (ev.event_type === "call.incoming") {
      playIncoming();
      setToastMsg(
        `Incoming call${ev.payload?.from_e164 ? ` from ${String(ev.payload.from_e164)}` : "..."}`
      );
      setTimeout(() => setToastMsg(null), 5000);
    } else if (ev.event_type === "followup.due" || ev.event_type === "notification.created") {
      setToastMsg(String(ev.payload?.title || "New reminder notification"));
      setTimeout(() => setToastMsg(null), 5000);
    } else if (ev.event_type === "call.ai_completed" || ev.event_type === "disposition.auto_filled") {
      setToastMsg("AI call completed — call outcome auto-filled for review.");
      setTimeout(() => setToastMsg(null), 5000);
    } else if (ev.event_type === "call.ringing") {
      if (ev.payload?.direction === "incoming") {
        playIncoming();
      }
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
  const displayedNotifications =
    notifFilter === "unread" ? notifications.filter((n) => !n.is_read) : notifications;

  const markAllRead = async () => {
    await apiFetch("/notifications/read-all", { method: "POST" });
    queryClient.invalidateQueries({ queryKey: ["notifications"] });
  };

  const visibleNav = NAV_ITEMS.filter(
    (item) => !item.roles || (user && item.roles.includes(user.role))
  );
  const visibleHrefSet = new Set(visibleNav.map((item) => item.href));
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

          <button
            type="button"
            data-sound="none"
            aria-label={soundEnabled ? "Mute UI sounds" : "Unmute UI sounds"}
            title={soundEnabled ? "Mute UI sounds" : "Unmute UI sounds"}
            onClick={handleToggleSound}
            className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-[var(--border)] bg-white text-[var(--text-body)] hover:bg-[var(--surface-subtle)]"
          >
            {soundEnabled ? (
              <Volume2 className="h-4 w-4 text-blue-700" />
            ) : (
              <VolumeX className="h-4 w-4 text-[var(--muted-foreground)]" />
            )}
          </button>

          <div ref={notifRef} className="relative">
            <button
              type="button"
              aria-label="Notifications"
              aria-expanded={notifOpen}
              onClick={() => {
                setNotifOpen((v) => !v);
                setNotifMenuOpen(false);
              }}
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
              <div className="theme-popover absolute right-0 mt-2 w-80 rounded-3xl border bg-white p-3.5 z-50">
                <div className="relative mb-2 flex items-center justify-between border-b border-[var(--border-subtle)] bg-white pb-2">
                  <span className="text-xs font-semibold text-[var(--foreground)]">
                    Notifications {notifFilter === "unread" ? "(Unread)" : ""}
                  </span>
                  <button
                    type="button"
                    aria-label="Notification actions"
                    onClick={() => setNotifMenuOpen((v) => !v)}
                    className="inline-flex h-7 w-7 items-center justify-center rounded-lg text-[var(--text-body)] hover:bg-blue-50"
                  >
                    <MoreVertical className="h-4 w-4" />
                  </button>
                  {notifMenuOpen && (
                    <div className="theme-popover absolute right-0 top-8 z-50 w-44 rounded-xl border border-blue-200 bg-white p-1.5 text-xs">
                      <button
                        type="button"
                        onClick={() => {
                          setNotifFilter("all");
                          setNotifMenuOpen(false);
                        }}
                        className={cn(
                          "flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left hover:bg-blue-50",
                          notifFilter === "all" && "font-semibold text-blue-700"
                        )}
                      >
                        <span>Filter: All</span>
                        <span>{notifications.length}</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setNotifFilter("unread");
                          setNotifMenuOpen(false);
                        }}
                        className={cn(
                          "flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left hover:bg-blue-50",
                          notifFilter === "unread" && "font-semibold text-blue-700"
                        )}
                      >
                        <span>Filter: Unread</span>
                        <span>{unreadCount}</span>
                      </button>
                      {unreadCount > 0 && (
                        <button
                          type="button"
                          onClick={async () => {
                            await markAllRead();
                            setNotifMenuOpen(false);
                          }}
                          className="mt-1 flex w-full items-center rounded-lg border-t border-[var(--border-subtle)] px-2.5 pt-2 pb-1 text-left font-medium text-blue-700 hover:bg-blue-50"
                        >
                          Mark all read
                        </button>
                      )}
                    </div>
                  )}
                </div>
                <div className="max-h-64 space-y-2 overflow-y-auto">
                  {displayedNotifications.length === 0 ? (
                    <p className="py-4 text-center text-xs text-[var(--muted-foreground)]">
                      {notifFilter === "unread" ? "No unread notifications" : "No notifications"}
                    </p>
                  ) : (
                    displayedNotifications.slice(0, 10).map((n) => (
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
            <main className="theme-page-bg min-h-0 flex-1 overflow-y-auto">
              <div className="flex min-h-full flex-col">
                <div className="mx-auto w-full max-w-[1440px] flex-1 p-6 pb-24 lg:p-8 lg:pb-10">
                  <ScopeBanner />
                  {children}
                </div>
                <footer className="border-t border-[var(--border-subtle)] bg-white px-4 py-3 text-center text-xs text-[var(--muted-foreground)] pb-20 lg:pb-3">
                  {BRAND.disclaimerFooter}
                </footer>
              </div>
            </main>
          </RealtimeContext.Provider>

          {/* Mobile Role-Scoped Quick Bottom Bar */}
          <nav
            aria-label="Mobile quick navigation"
            className="fixed bottom-0 left-0 right-0 z-30 flex border-t border-[var(--border)] bg-white shadow-[0_-4px_14px_-4px_rgba(59,130,246,0.12)] lg:hidden"
          >
            {[
              { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
              { href: "/calls-leads", label: "Calls & Leads", icon: Headset },
              { href: "/calls", label: "Call Logs", icon: PhoneCall },
              { href: "/analytics", label: "Analytics", icon: BarChart3 },
            ]
              .filter((item) => visibleHrefSet.has(item.href))
              .map((item) => {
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
