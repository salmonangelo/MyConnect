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
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Audit Logs</h1>
          <p className="text-sm text-slate-500">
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
        <CardContent className="overflow-x-auto">
          {isLoading ? (
            <div className="h-48 animate-pulse rounded bg-slate-100" />
          ) : (
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <th className="py-2 pr-4">Timestamp</th>
                  <th className="py-2 pr-4">Action</th>
                  <th className="py-2 pr-4">Actor</th>
                  <th className="py-2 pr-4">Resource</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2">Metadata</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {logs.map((log) => (
                  <tr key={log.id}>
                    <td className="py-2.5 pr-4 text-slate-500 whitespace-nowrap">
                      {formatUtcToLocal(log.created_at)}
                    </td>
                    <td className="font-mono-telemetry py-2.5 pr-4 font-medium text-slate-900">
                      {log.action}
                    </td>
                    <td className="py-2.5 pr-4 text-slate-700">{log.actor_name || "System"}</td>
                    <td className="font-mono-telemetry py-2.5 pr-4 text-slate-600">
                      {log.resource_type}
                    </td>
                    <td className="py-2.5 pr-4">
                      <Badge variant={statusToBadgeVariant(log.status)}>{log.status}</Badge>
                    </td>
                    <td className="font-mono-telemetry py-2.5 text-slate-500">
                      {log.metadata_json ? JSON.stringify(log.metadata_json) : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
