"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Download } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { API_BASE_URL, apiFetch, getStoredTokens } from "@/lib/api-client";
import type { AnalyticsSummary, Branch } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

const PIE_COLORS = ["#059669", "#dc2626", "#d97706", "#64748b", "#ef4444"];

export default function AnalyticsPage() {
  const { user, hasPermission } = useAuth();
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [branchId, setBranchId] = useState("");

  const params = new URLSearchParams();
  if (dateFrom) params.set("date_from", new Date(`${dateFrom}T00:00:00.000Z`).toISOString());
  if (dateTo) params.set("date_to", new Date(`${dateTo}T23:59:59.999Z`).toISOString());
  if (branchId && user?.role === "super_admin") params.set("branch_id", branchId);

  const { data: analytics, isLoading } = useQuery({
    queryKey: ["analytics", dateFrom, dateTo, branchId],
    queryFn: () => apiFetch<AnalyticsSummary>(`/analytics/summary?${params.toString()}`),
    enabled: Boolean(user),
  });

  const { data: branches = [] } = useQuery({
    queryKey: ["branches"],
    queryFn: () => apiFetch<Branch[]>("/branches"),
    enabled: user?.role === "super_admin",
  });

  const handleExportCsv = async () => {
    const { accessToken } = getStoredTokens();
    const resp = await fetch(`${API_BASE_URL}/analytics/export?${params.toString()}`, {
      headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
    });
    if (!resp.ok) return;
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "myconnect-analytics.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  if (isLoading || !analytics) {
    return <div className="h-80 animate-pulse rounded-lg border border-slate-200 bg-white" />;
  }

  const callPieData = [
    { name: "Answered", value: analytics.answered_calls },
    { name: "Missed", value: analytics.missed_calls },
    { name: "Busy", value: analytics.busy_calls },
    { name: "No Answer", value: analytics.no_answer_calls },
    { name: "Failed", value: analytics.failed_calls },
  ].filter((d) => d.value > 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Analytics & Reporting
          </h1>
          <p className="text-sm text-slate-500">
            Conversion Rate = Converted Leads / Eligible Leads ({analytics.conversion_rate_pct}%).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Input
            type="date"
            aria-label="From date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="w-36"
          />
          <Input
            type="date"
            aria-label="To date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="w-36"
          />
          {user?.role === "super_admin" && (
            <Select value={branchId} onChange={(e) => setBranchId(e.target.value)} className="w-40">
              <option value="">All Branches</option>
              {branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </Select>
          )}
          {hasPermission("analytics:export") && (
            <Button variant="outline" size="sm" onClick={handleExportCsv}>
              <Download className="h-3.5 w-3.5" />
              Export CSV
            </Button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Lead Conversion Funnel</CardTitle>
            <CardDescription>Live MySQL distribution across CRM stages</CardDescription>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analytics.lead_funnel}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="status" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="count" name="Leads" fill="#1d4ed8" radius={[4, 4, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Call Outcomes Breakdown</CardTitle>
            <CardDescription>
              Total attempts: {analytics.total_calls} • Connected conversations: {analytics.answered_calls}
            </CardDescription>
          </CardHeader>
          <CardContent className="h-72">
            {callPieData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-slate-500">
                No call events in selected window.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={callPieData} dataKey="value" nameKey="name" outerRadius={95} label isAnimationActive={false}>
                    {callPieData.map((_, index) => (
                      <Cell key={index} fill={PIE_COLORS[index % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
