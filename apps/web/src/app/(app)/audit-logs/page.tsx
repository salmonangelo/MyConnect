"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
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
        <CardContent className="py-12 text-center text-sm text-red-600">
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
                <thead className="sticky top-0 z-10 bg-[var(--card)]">
                  <tr className="border-b border-[var(--border)] text-xs uppercase text-[var(--muted-foreground)]">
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
                    <tr key={log.id} className="hover:bg-[var(--surface-subtle)]">
                      <td className="py-2.5 pr-4 text-[var(--muted-foreground)] whitespace-nowrap">
                        {formatUtcToLocal(log.created_at)}
                      </td>
                      <td className="font-mono-telemetry py-2.5 pr-4 font-medium text-[var(--foreground)]">
                        {log.action}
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
