"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bot, ShieldCheck } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch } from "@/lib/api-client";
import type { AuditLogItem } from "@/lib/types";
import { formatUtcToLocal } from "@/lib/utils";
import { Badge, statusToBadgeVariant } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export default function AuditLogsPage() {
  const { user } = useAuth();
  const [actionFilter, setActionFilter] = useState("");

  const { data: logs = [], isLoading } = useQuery({
    queryKey: ["audit-logs", actionFilter],
    queryFn: () =>
      apiFetch<AuditLogItem[]>(
        actionFilter ? `/audit-logs?action=${encodeURIComponent(actionFilter)}` : "/audit-logs"
      ),
    enabled: user?.role === "super_admin",
  });

  if (user?.role !== "super_admin") {
    return (
      <Card>
        <CardContent className="py-12 text-center text-sm text-rose-600">
          Audit logs are restricted to Super Admin.
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[var(--foreground)]">Audit Logs</h1>
          <p className="text-sm text-[var(--muted-foreground)]">
            Immutable security trail for authentication, telephony changes, imports, and recording access.
          </p>
        </div>
        <Input
          placeholder="Filter exact action (e.g. recording.accessed)"
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          className="w-72"
        />
      </div>

      {/* Audit Logs Summary Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Card className="border-blue-700 bg-blue-700 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="text-blue-100/90">Security Events Loaded</CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {logs.length}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card className="border-blue-600 bg-blue-600 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="text-blue-100/90">AI Call Audit Entries</CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {logs.filter((l) => l.action.includes("ai") || Boolean(l.metadata_json?.is_ai_call)).length}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card className="border-emerald-600 bg-emerald-600 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="text-emerald-100">Successful Actions</CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {logs.filter((l) => l.status.toLowerCase() === "success" || l.status.toLowerCase() === "ok").length}
            </CardTitle>
          </CardHeader>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-blue-700" />
            Security Event Stream ({logs.length})
          </CardTitle>
          <CardDescription>Timestamps stored in UTC and displayed in local time</CardDescription>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <div className="h-48 animate-pulse rounded-xl bg-[var(--surface-muted)]" />
          ) : (
            <div className="max-h-[calc(100vh-300px)] overflow-x-auto overflow-y-auto">
              <table className="w-full text-left text-sm">
                <thead className="sticky top-0 z-10 bg-blue-50 text-slate-700">
                  <tr className="border-b border-[var(--border)] text-xs uppercase text-slate-700">
                    <th className="py-2 pr-4">Timestamp</th>
                    <th className="py-2 pr-4">Action</th>
                    <th className="py-2 pr-4">Actor</th>
                    <th className="py-2 pr-4">Resource</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2">Metadata</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)] text-xs">
                  {logs.map((log) => (
                    <tr key={log.id} className="hover:bg-blue-50/60">
                      <td className="py-2.5 pr-4 text-[var(--muted-foreground)] whitespace-nowrap">
                        {formatUtcToLocal(log.created_at)}
                      </td>
                      <td className="font-mono-telemetry py-2.5 pr-4 font-medium text-[var(--foreground)]">
                        <div className="flex items-center gap-2">
                          <span>{log.action}</span>
                          {(log.action.includes("ai") || Boolean(log.metadata_json?.is_ai_call)) && (
                            <Badge variant="info" className="gap-1 px-1.5 py-0 text-[10px]">
                              <Bot className="h-3 w-3" />
                              AI
                            </Badge>
                          )}
                        </div>
                      </td>
                      <td className="py-2.5 pr-4 text-[var(--text-body)]">{log.actor_name || "System"}</td>
                      <td className="font-mono-telemetry py-2.5 pr-4 text-[var(--text-body)]">
                        {log.resource_type}
                      </td>
                      <td className="py-2.5 pr-4">
                        <Badge variant={statusToBadgeVariant(log.status)}>{log.status}</Badge>
                      </td>
                      <td className="font-mono-telemetry py-2.5 text-[var(--muted-foreground)]">
                        {log.metadata_json ? JSON.stringify(log.metadata_json) : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
