"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileSpreadsheet, Plus, Search, Upload, UserCheck } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch, ApiError } from "@/lib/api-client";
import type { Branch, Lead, PaginatedLeads, UserSummary } from "@/lib/types";
import { Badge, statusToBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

interface ImportPreview {
  filename: string;
  total_rows: number;
  valid_count: number;
  duplicate_count: number;
  error_count: number;
  import_token: string;
  detected_headers: string[];
  suggested_mapping: Record<string, string>;
  preview_rows: Array<{
    row_number: number;
    full_name: string | null;
    phone_e164: string | null;
    phone_raw: string | null;
    status: string;
    error: string | null;
  }>;
}

export default function LeadsPage() {
  const { user, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [branchFilter, setBranchFilter] = useState("");
  const [page, setPage] = useState(1);
  const [selectedLeadIds, setSelectedLeadIds] = useState<string[]>([]);
  const [assignUserId, setAssignUserId] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Create Lead modal state
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState("");
  const [newPhone, setNewPhone] = useState("");
  const [newCompany, setNewCompany] = useState("");
  const [newBranchId, setNewBranchId] = useState("");
  const [newPriority, setNewPriority] = useState("medium");

  // CSV Import Wizard state
  const [showImport, setShowImport] = useState(false);
  const [importPreview, setImportPreview] = useState<ImportPreview | null>(null);
  const [importBranchId, setImportBranchId] = useState("");
  const [importResultMsg, setImportResultMsg] = useState<string | null>(null);

  const queryParams = new URLSearchParams({ page: String(page), page_size: "20" });
  if (search) queryParams.set("search", search);
  if (statusFilter) queryParams.set("status", statusFilter);
  if (branchFilter) queryParams.set("branch_id", branchFilter);

  const { data: leadsPage, isLoading } = useQuery({
    queryKey: ["leads", search, statusFilter, branchFilter, page],
    queryFn: () => apiFetch<PaginatedLeads>(`/leads?${queryParams.toString()}`),
    enabled: Boolean(user),
  });

  const { data: branches = [] } = useQuery({
    queryKey: ["branches"],
    queryFn: () => apiFetch<Branch[]>("/branches"),
    enabled: Boolean(user),
  });

  const { data: users = [] } = useQuery({
    queryKey: ["users"],
    queryFn: () => apiFetch<UserSummary[]>("/users"),
    enabled: Boolean(user && hasPermission("leads:assign")),
  });

  const assignableAgents = users.filter((u) => u.role === "employee" || u.role === "team_leader");

  const createLeadMutation = useMutation({
    mutationFn: () =>
      apiFetch("/leads", {
        method: "POST",
        body: JSON.stringify({
          full_name: newName,
          phone: newPhone,
          company: newCompany || null,
          branch_id: user?.role === "super_admin" ? newBranchId || branches[0]?.id : null,
          priority: newPriority,
        }),
      }),
    onSuccess: () => {
      setShowCreate(false);
      setNewName("");
      setNewPhone("");
      setNewCompany("");
      setFeedback("Lead created successfully.");
      setErrorMsg(null);
      queryClient.invalidateQueries({ queryKey: ["leads"] });
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Failed to create lead"),
  });

  const assignMutation = useMutation({
    mutationFn: () =>
      apiFetch<Lead[]>("/leads/assign", {
        method: "POST",
        body: JSON.stringify({
          lead_ids: selectedLeadIds,
          assigned_to_user_id: assignUserId,
        }),
      }),
    onSuccess: (updated) => {
      setFeedback(`Assigned ${updated.length} lead(s).`);
      setErrorMsg(null);
      setSelectedLeadIds([]);
      queryClient.invalidateQueries({ queryKey: ["leads"] });
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Failed to assign leads"),
  });

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setErrorMsg(null);
    setImportResultMsg(null);
    const formData = new FormData();
    formData.append("file", file);
    try {
      const preview = await apiFetch<ImportPreview>("/leads/imports/preview", {
        method: "POST",
        body: formData,
      });
      setImportPreview(preview);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to preview CSV/Excel");
    }
  };

  const confirmImportMutation = useMutation({
    mutationFn: () => {
      if (!importPreview) throw new Error("No preview loaded");
      return apiFetch<{
        created_count: number;
        duplicate_count: number;
        error_count: number;
      }>("/leads/imports/confirm", {
        method: "POST",
        body: JSON.stringify({
          import_token: importPreview.import_token,
          branch_id: user?.role === "super_admin" ? importBranchId || branches[0]?.id : null,
          skip_duplicates: true,
        }),
      });
    },
    onSuccess: (res) => {
      setImportResultMsg(
        `Import complete: ${res.created_count} created, ${res.duplicate_count} duplicates skipped, ${res.error_count} errors.`
      );
      setImportPreview(null);
      queryClient.invalidateQueries({ queryKey: ["leads"] });
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Import failed"),
  });

  const toggleLead = (id: string) => {
    setSelectedLeadIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[var(--foreground)]">CRM Leads</h1>
          <p className="text-sm text-[var(--muted-foreground)]">
            Centralized customer records with branch-scoped lead ownership.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {hasPermission("leads:import") && (
            <Button variant="outline" size="sm" onClick={() => setShowImport((v) => !v)}>
              <Upload className="h-3.5 w-3.5" />
              CSV / Excel Import
            </Button>
          )}
          {hasPermission("leads:create") && (
            <Button size="sm" onClick={() => setShowCreate((v) => !v)}>
              <Plus className="h-3.5 w-3.5" />
              New Lead
            </Button>
          )}
        </div>
      </div>

      {errorMsg && (
        <div role="alert" className="rounded-md border border-red-200 bg-red-50 px-4 py-2 text-xs text-red-700">
          {errorMsg}
        </div>
      )}
      {feedback && (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-2 text-xs text-emerald-800">
          {feedback}
        </div>
      )}

      {/* CSV Import Panel */}
      {showImport && hasPermission("leads:import") && (
        <Card className="border-blue-200">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <FileSpreadsheet className="h-4 w-4 text-blue-700" />
              Bulk Lead Import (CSV / Excel)
            </CardTitle>
            <CardDescription>
              Automatic E.164 normalization, duplicate checks, and spreadsheet formula-injection sanitization.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {importResultMsg && (
              <div className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">
                {importResultMsg}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-3">
              <input
                type="file"
                accept=".csv,.xlsx"
                aria-label="Upload CSV or Excel file"
                onChange={handleFileUpload}
                className="text-xs text-[var(--text-body)] file:mr-3 file:rounded-xl file:border file:border-[var(--border-input)] file:bg-[var(--surface-subtle)] file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-[var(--foreground)]"
              />
              {user?.role === "super_admin" && branches.length > 0 && (
                <Select
                  value={importBranchId || branches[0]?.id || ""}
                  onChange={(e) => setImportBranchId(e.target.value)}
                  className="w-48"
                >
                  {branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      Branch: {b.name}
                    </option>
                  ))}
                </Select>
              )}
            </div>

            {importPreview && (
              <div className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span>
                    <strong>{importPreview.filename}</strong> ({importPreview.total_rows} rows)
                  </span>
                  <div className="flex gap-2">
                    <Badge variant="success">{importPreview.valid_count} valid</Badge>
                    <Badge variant="warning">{importPreview.duplicate_count} duplicates</Badge>
                    <Badge variant="danger">{importPreview.error_count} errors</Badge>
                  </div>
                </div>
                <div className="max-h-48 overflow-x-auto overflow-y-auto rounded-xl border border-[var(--border)] bg-[var(--card)]">
                  <table className="w-full text-left text-xs">
                    <thead className="sticky top-0 z-10 bg-[var(--surface-subtle)] text-[var(--muted-foreground)]">
                      <tr>
                        <th className="p-2">#</th>
                        <th className="p-2">Name</th>
                        <th className="p-2">Phone</th>
                        <th className="p-2">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-subtle)]">
                      {importPreview.preview_rows.slice(0, 8).map((r) => (
                        <tr key={r.row_number}>
                          <td className="p-2">{r.row_number}</td>
                          <td className="p-2">{r.full_name || "—"}</td>
                          <td className="font-mono-telemetry p-2">{r.phone_e164 || r.phone_raw}</td>
                          <td className="p-2">
                            <Badge variant={statusToBadgeVariant(r.status === "valid" ? "ok" : r.status)}>
                              {r.error ? `${r.status}: ${r.error}` : r.status}
                            </Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <Button
                  size="sm"
                  onClick={() => confirmImportMutation.mutate()}
                  disabled={confirmImportMutation.isPending}
                >
                  {confirmImportMutation.isPending ? "Importing..." : "Confirm Import"}
                </Button>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Create Lead Panel */}
      {showCreate && (
        <Card>
          <CardHeader>
            <CardTitle>Create New Lead</CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <Input
              placeholder="Customer full name"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
            />
            <Input
              placeholder="+919876543210"
              value={newPhone}
              onChange={(e) => setNewPhone(e.target.value)}
            />
            <Input
              placeholder="Company (optional)"
              value={newCompany}
              onChange={(e) => setNewCompany(e.target.value)}
            />
            {user?.role === "super_admin" && (
              <Select
                value={newBranchId || branches[0]?.id || ""}
                onChange={(e) => setNewBranchId(e.target.value)}
              >
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </Select>
            )}
            <div className="flex gap-2">
              <Select value={newPriority} onChange={(e) => setNewPriority(e.target.value)}>
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="urgent">Urgent</option>
              </Select>
              <Button onClick={() => createLeadMutation.mutate()} disabled={createLeadMutation.isPending}>
                Save
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Search & Filters */}
      <Card>
        <CardContent className="flex flex-wrap items-center gap-3 pt-5">
          <div className="relative min-w-[220px] flex-1">
            <Search className="absolute left-3 top-3 h-4 w-4 text-[var(--muted-foreground)]" />
            <Input
              placeholder="Search name, phone, company..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              className="pl-9"
            />
          </div>

          <Select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="w-40"
          >
            <option value="">All Statuses</option>
            {["New", "Assigned", "Contacted", "Interested", "Follow-up", "Converted", "Not Interested", "Lost"].map(
              (s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              )
            )}
          </Select>

          {user?.role === "super_admin" && (
            <Select
              value={branchFilter}
              onChange={(e) => {
                setBranchFilter(e.target.value);
                setPage(1);
              }}
              className="w-44"
            >
              <option value="">All Branches</option>
              {branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </Select>
          )}
        </CardContent>
      </Card>

      {/* Bulk Assignment Bar */}
      {selectedLeadIds.length > 0 && hasPermission("leads:assign") && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-blue-200 bg-[var(--surface-muted)] p-3.5 shadow-[var(--shadow-card)]">
          <span className="text-xs font-medium text-[var(--foreground)]">
            {selectedLeadIds.length} lead(s) selected
          </span>
          <div className="flex items-center gap-2">
            <Select
              value={assignUserId}
              onChange={(e) => setAssignUserId(e.target.value)}
              className="w-56 bg-[var(--card)]"
            >
              <option value="">Select assignee...</option>
              {assignableAgents.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.full_name} ({a.extension || a.role})
                </option>
              ))}
            </Select>
            <Button
              size="sm"
              disabled={!assignUserId || assignMutation.isPending}
              onClick={() => assignMutation.mutate()}
            >
              <UserCheck className="h-3.5 w-3.5" />
              Assign
            </Button>
          </div>
        </div>
      )}

      {/* Leads Data Table */}
      <Card>
        <CardContent className="pt-4">
          {isLoading ? (
            <div className="space-y-2 py-4">
              {[1, 2, 3, 4].map((i) => (
                <div key={i} className="h-10 animate-pulse rounded-xl bg-[var(--surface-muted)]" />
              ))}
            </div>
          ) : (
            <div className="max-h-[calc(100vh-320px)] overflow-x-auto overflow-y-auto">
              <table className="w-full text-left text-sm">
                <thead className="sticky top-0 z-10 bg-[var(--card)]">
                  <tr className="border-b border-[var(--border)] text-xs uppercase text-[var(--muted-foreground)]">
                    {hasPermission("leads:assign") && <th className="py-2.5 pr-3 w-8"></th>}
                    <th className="py-2.5 pr-4">Customer</th>
                    <th className="py-2.5 pr-4">Phone</th>
                    <th className="py-2.5 pr-4">Branch</th>
                    <th className="py-2.5 pr-4">Assignee</th>
                    <th className="py-2.5 pr-4">Priority</th>
                    <th className="py-2.5 pr-4">Status</th>
                    <th className="py-2.5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {(leadsPage?.items || []).map((lead) => (
                    <tr key={lead.id} className="hover:bg-[var(--surface-subtle)]">
                      {hasPermission("leads:assign") && (
                        <td className="py-2.5 pr-3">
                          <input
                            type="checkbox"
                            checked={selectedLeadIds.includes(lead.id)}
                            onChange={() => toggleLead(lead.id)}
                            aria-label={`Select ${lead.customer_name}`}
                          />
                        </td>
                      )}
                      <td className="py-2.5 pr-4">
                        <Link
                          href={`/customers/${lead.customer_id}`}
                          className="font-medium text-blue-700 hover:underline"
                        >
                          {lead.customer_name}
                        </Link>
                        {lead.customer_company && (
                          <div className="text-xs text-[var(--muted-foreground)]">{lead.customer_company}</div>
                        )}
                      </td>
                      <td className="font-mono-telemetry py-2.5 pr-4 text-xs">
                        {lead.customer_phone_e164}
                      </td>
                      <td className="py-2.5 pr-4 text-xs text-[var(--text-body)]">{lead.branch_name || "—"}</td>
                      <td className="py-2.5 pr-4 text-xs text-[var(--text-body)]">
                        {lead.assigned_to_name || "Unassigned"}
                      </td>
                      <td className="py-2.5 pr-4">
                        <Badge variant={statusToBadgeVariant(lead.priority)}>{lead.priority}</Badge>
                      </td>
                      <td className="py-2.5 pr-4">
                        <Badge variant={statusToBadgeVariant(lead.status)}>{lead.status}</Badge>
                      </td>
                      <td className="py-2.5 text-right">
                        <Link
                          href={`/customers/${lead.customer_id}`}
                          className="text-xs font-medium text-[var(--text-body)] hover:text-blue-700"
                        >
                          Timeline
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* Pagination */}
          {leadsPage && leadsPage.total > leadsPage.page_size && (
            <div className="mt-4 flex items-center justify-between border-t border-[var(--border-subtle)] pt-3 text-xs text-[var(--text-body)]">
              <span>
                Showing page {leadsPage.page} ({leadsPage.total} total leads)
              </span>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page * leadsPage.page_size >= leadsPage.total}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
