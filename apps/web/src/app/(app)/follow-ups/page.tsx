"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, CheckCircle2, Plus } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch, ApiError } from "@/lib/api-client";
import type { FollowUpItem, PaginatedLeads } from "@/lib/types";
import { formatUtcToLocal } from "@/lib/utils";
import { Badge, statusToBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

export default function FollowUpsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [leadId, setLeadId] = useState("");
  const [title, setTitle] = useState("");
  const [dueAt, setDueAt] = useState(() => new Date(Date.now() + 3600_000).toISOString().slice(0, 16));
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data: followups = [], isLoading } = useQuery({
    queryKey: ["followups", statusFilter],
    queryFn: () =>
      apiFetch<FollowUpItem[]>(
        statusFilter ? `/follow-ups?status=${encodeURIComponent(statusFilter)}` : "/follow-ups"
      ),
    enabled: Boolean(user),
  });

  const { data: leadsPage } = useQuery({
    queryKey: ["leads", "followup-picker"],
    queryFn: () => apiFetch<PaginatedLeads>("/leads?page=1&page_size=50"),
    enabled: Boolean(user && showCreate),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch("/follow-ups", {
        method: "POST",
        body: JSON.stringify({
          lead_id: leadId || leadsPage?.items[0]?.id,
          title,
          due_at: new Date(dueAt).toISOString(),
        }),
      }),
    onSuccess: () => {
      setShowCreate(false);
      setTitle("");
      setErrorMsg(null);
      queryClient.invalidateQueries({ queryKey: ["followups"] });
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Failed to create follow-up"),
  });

  const completeMutation = useMutation({
    mutationFn: (id: string) => apiFetch(`/follow-ups/${id}/complete`, { method: "POST" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["followups"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[var(--foreground)]">Follow-ups</h1>
          <p className="text-sm text-[var(--muted-foreground)]">
            Track scheduled callbacks, overdue alerts, and completion SLAs.
          </p>
        </div>

        <div className="flex gap-2">
          <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="w-40">
            <option value="">All Statuses</option>
            {["Pending", "Due", "Overdue", "Completed", "Cancelled"].map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </Select>
          <Button size="sm" onClick={() => setShowCreate((v) => !v)}>
            <Plus className="h-3.5 w-3.5" />
            Schedule Follow-up
          </Button>
        </div>
      </div>

      {errorMsg && (
        <div role="alert" className="rounded-lg bg-rose-600 px-4 py-2 text-xs font-medium text-white shadow-sm">
          {errorMsg}
        </div>
      )}

      {/* Follow-up SLA KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="border-blue-700 bg-blue-700 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="text-blue-100/90">Total Follow-ups</CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {followups.length}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-blue-100/90">Scheduled reminders in view</CardContent>
        </Card>
        <Card className="border-amber-500 bg-amber-500 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="text-amber-50">Pending / Due</CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {followups.filter((f) => ["Pending", "Due"].includes(f.status)).length}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-amber-50">Awaiting agent callback</CardContent>
        </Card>
        <Card className="border-rose-600 bg-rose-600 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="text-rose-100">Overdue</CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {followups.filter((f) => f.status === "Overdue").length}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-rose-100">Past due SLA threshold</CardContent>
        </Card>
        <Card className="border-emerald-600 bg-emerald-600 text-white">
          <CardHeader className="pb-1">
            <CardDescription className="text-emerald-100">Completed</CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {followups.filter((f) => f.status === "Completed").length}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-emerald-100">Closed callback tasks</CardContent>
        </Card>
      </div>

      {showCreate && (
        <Card>
          <CardHeader>
            <CardTitle>Schedule New Follow-up</CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-3 sm:grid-cols-4">
            <Select
              value={leadId || leadsPage?.items[0]?.id || ""}
              onChange={(e) => setLeadId(e.target.value)}
            >
              {(leadsPage?.items || []).map((l) => (
                <option key={l.id} value={l.id}>
                  {l.customer_name} ({l.customer_phone_e164})
                </option>
              ))}
            </Select>
            <Input
              placeholder="Follow-up subject"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
            <Input
              type="datetime-local"
              value={dueAt}
              onChange={(e) => setDueAt(e.target.value)}
            />
            <Button onClick={() => createMutation.mutate()} disabled={createMutation.isPending}>
              Create
            </Button>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <CalendarClock className="h-4 w-4 text-blue-700" />
            Scheduled Queue ({followups.length})
          </CardTitle>
          <CardDescription>Celery Beat scans due reminders every 30 seconds in UTC</CardDescription>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <div className="h-40 animate-pulse rounded-xl bg-[var(--surface-muted)]" />
          ) : followups.length === 0 ? (
            <p className="py-8 text-center text-xs text-[var(--muted-foreground)]">No follow-ups in this view.</p>
          ) : (
            <div className="max-h-[calc(100vh-300px)] space-y-2 overflow-y-auto">
              {followups.map((f) => (
                <div
                  key={f.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-[var(--foreground)]">{f.title}</span>
                      <Badge variant={statusToBadgeVariant(f.status)}>{f.status}</Badge>
                    </div>
                    <div className="mt-1 text-xs text-[var(--muted-foreground)]">
                      {f.customer_name} (<span className="font-mono-telemetry">{f.customer_phone_e164}</span>) •
                      Due: {formatUtcToLocal(f.due_at)} • Owner: {f.assigned_to_name || "Me"}
                    </div>
                  </div>

                  {f.status !== "Completed" && f.status !== "Cancelled" && (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => completeMutation.mutate(f.id)}
                      disabled={completeMutation.isPending}
                    >
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                      Mark Completed
                    </Button>
                  )}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
