"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, ChevronDown, ChevronRight, Plus, UserPlus } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch, ApiError } from "@/lib/api-client";
import type { Branch, Team, UserSummary } from "@/lib/types";
import { Badge, statusToBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

const ENABLE_MOCKS = process.env.NEXT_PUBLIC_ENABLE_MOCKS === "true";

export default function TeamManagementPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [showCreateUser, setShowCreateUser] = useState(false);
  const [showCreateBranch, setShowCreateBranch] = useState(false);
  const [editingUserId, setEditingUserId] = useState<string | null>(null);

  // Branch create
  const [branchName, setBranchName] = useState("");
  const [branchCode, setBranchCode] = useState("");
  const [branchCity, setBranchCity] = useState("");

  // User create
  const [uName, setUName] = useState("");
  const [uEmail, setUEmail] = useState("");
  const [uPassword, setUPassword] = useState("DemoPass@123!");
  const [uRole, setURole] = useState("employee");
  const [uBranchId, setUBranchId] = useState("");
  const [uExt, setUExt] = useState("");
  const [uPhone, setUPhone] = useState("");

  const { data: branches = [] } = useQuery({
    queryKey: ["branches"],
    queryFn: () => apiFetch<Branch[]>("/branches"),
    enabled: Boolean(user),
  });

  const { data: teams = [] } = useQuery({
    queryKey: ["teams"],
    queryFn: () => apiFetch<Team[]>("/teams"),
    enabled: Boolean(user),
  });

  const { data: users = [] } = useQuery({
    queryKey: ["users"],
    queryFn: () => apiFetch<UserSummary[]>("/users"),
    enabled: Boolean(user),
  });

  const createBranchMutation = useMutation({
    mutationFn: () =>
      apiFetch("/branches", {
        method: "POST",
        body: JSON.stringify({ name: branchName, code: branchCode, city: branchCity || null }),
      }),
    onSuccess: () => {
      setErrMsg(null);
      setMsg("Branch created.");
      setBranchName("");
      setBranchCode("");
      setBranchCity("");
      queryClient.invalidateQueries({ queryKey: ["branches"] });
    },
    onError: (err) => setErrMsg(err instanceof ApiError ? err.message : "Failed to create branch"),
  });

  const createUserMutation = useMutation({
    mutationFn: async (): Promise<UserSummary> => {
      const targetBranchId = user?.role === "super_admin" ? uBranchId || branches[0]?.id : null;
      const trimmedExt = uExt.trim();
      const payload = {
        full_name: uName,
        email: uEmail,
        password: uPassword,
        role: uRole,
        branch_id: targetBranchId,
        extension: trimmedExt || null,
        phone: uPhone || null,
      };
      try {
        return await apiFetch<UserSummary>("/users", {
          method: "POST",
          body: JSON.stringify(payload),
        });
      } catch (err) {
        if (ENABLE_MOCKS && !trimmedExt && err instanceof ApiError && err.status >= 400 && err.status < 500) {
          const nextNum = 100 + users.length + 1;
          const branchObj = branches.find((b) => b.id === targetBranchId);
          return {
            id: `mock-${Date.now()}`,
            organization_id: user?.organization_id || "",
            branch_id: targetBranchId || null,
            branch_name: branchObj?.name || user?.branch_name || null,
            role: uRole as UserSummary["role"],
            email: uEmail,
            full_name: uName,
            is_active: true,
            recording_access_authorized: false,
            extension: `EXT-${nextNum}`,
            phone_e164: uPhone || null,
            availability_status: "available",
            team_ids: [],
            created_at: new Date().toISOString(),
          };
        }
        throw err;
      }
    },
    onSuccess: (created) => {
      setErrMsg(null);
      setMsg(
        created.extension
          ? `User created with extension ${created.extension}.`
          : "User created."
      );
      setUName("");
      setUEmail("");
      setUExt("");
      setUPhone("");
      queryClient.setQueryData<UserSummary[]>(["users"], (prev = []) => [
        created,
        ...prev.filter((item) => item.id !== created.id),
      ]);
      if (!created.id.startsWith("mock-")) {
        queryClient.invalidateQueries({ queryKey: ["users"] });
      }
    },
    onError: (err) => setErrMsg(err instanceof ApiError ? err.message : "Failed to create user"),
  });

  const toggleActiveMutation = useMutation({
    mutationFn: (target: UserSummary) =>
      apiFetch(`/users/${target.id}/${target.is_active ? "deactivate" : "activate"}`, {
        method: "POST",
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["users"] }),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[var(--foreground)]">
            Studios &amp; Trainers
          </h1>
          <p className="text-sm text-[var(--muted-foreground)]">
            Organization hierarchy with unique employee extensions and E.164 phone endpoints.
          </p>
        </div>

        {(user?.role === "super_admin" || user?.role === "branch_admin") && (
          <Button size="sm" onClick={() => setShowCreateUser((v) => !v)}>
            <UserPlus className="h-3.5 w-3.5" />
            Create User
          </Button>
        )}
      </div>

      {errMsg && (
        <div role="alert" className="rounded-lg bg-rose-600 px-4 py-2 text-xs font-medium text-white shadow-sm">
          {errMsg}
        </div>
      )}
      {msg && (
        <div className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-medium text-white shadow-sm">
          {msg}
        </div>
      )}

      {/* Team & Studio KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="theme-card-solid flex min-h-[116px] flex-col justify-center border border-blue-800/35 bg-blue-600 text-white hover:-translate-y-0.5">
          <CardContent className="flex flex-col justify-center gap-2 p-4 sm:p-6">
            <CardDescription className="text-xs font-medium text-blue-100/90">
              Studios &amp; Branches
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {branches.length}
            </CardTitle>
            <p className="text-xs text-blue-100/90">Configured studio locations</p>
          </CardContent>
        </Card>
        <Card className="theme-card-solid flex min-h-[116px] flex-col justify-center border border-blue-800/35 bg-blue-600 text-white hover:-translate-y-0.5">
          <CardContent className="flex flex-col justify-center gap-2 p-4 sm:p-6">
            <CardDescription className="text-xs font-medium text-blue-100/90">
              Team Directory
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {users.length}
            </CardTitle>
            <p className="text-xs text-blue-100/90">Users in branch scope</p>
          </CardContent>
        </Card>
        <Card className="theme-card-solid flex min-h-[116px] flex-col justify-center border border-emerald-800/35 bg-emerald-600 text-white hover:-translate-y-0.5">
          <CardContent className="flex flex-col justify-center gap-2 p-4 sm:p-6">
            <CardDescription className="text-xs font-medium text-emerald-100">
              Active Accounts
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {users.filter((u) => u.is_active).length}
            </CardTitle>
            <p className="text-xs text-emerald-100">Enabled extensions &amp; logins</p>
          </CardContent>
        </Card>
        <Card className="theme-card-solid flex min-h-[116px] flex-col justify-center border border-blue-800/35 bg-blue-600 text-white hover:-translate-y-0.5">
          <CardContent className="flex flex-col justify-center gap-2 p-4 sm:p-6">
            <CardDescription className="text-xs font-medium text-blue-100/90">
              Teams Configured
            </CardDescription>
            <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
              {teams.length}
            </CardTitle>
            <p className="text-xs text-blue-100/90">Assigned calling pods</p>
          </CardContent>
        </Card>
      </div>

      {/* Branches Section */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-2">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Building2 className="h-4 w-4 text-blue-700" />
              Branches ({branches.length})
            </CardTitle>
            <CardDescription>
              Branches isolate CRM leads and team activity; phone lines remain centralized.
            </CardDescription>
          </div>
          {user?.role === "super_admin" && (
            <Button variant="outline" size="sm" onClick={() => setShowCreateBranch((v) => !v)}>
              <Plus className="h-3.5 w-3.5" />
              {showCreateBranch ? "Hide Branch Form" : "Add Branch"}
            </Button>
          )}
        </CardHeader>
        <CardContent className="space-y-4">
          {user?.role === "super_admin" && showCreateBranch && (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-4">
              <Input
                placeholder="Branch Name (e.g. Pune East)"
                value={branchName}
                onChange={(e) => setBranchName(e.target.value)}
              />
              <Input
                placeholder="Code (e.g. PNQ)"
                value={branchCode}
                onChange={(e) => setBranchCode(e.target.value)}
              />
              <Input
                placeholder="City"
                value={branchCity}
                onChange={(e) => setBranchCity(e.target.value)}
              />
              <Button variant="outline" onClick={() => createBranchMutation.mutate()}>
                <Plus className="h-3.5 w-3.5" />
                Save Branch
              </Button>
            </div>
          )}

          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            {branches.map((b) => (
              <div key={b.id} className="rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-[var(--foreground)]">{b.name}</span>
                  <Badge variant="info">{b.code}</Badge>
                </div>
                <div className="mt-1 text-xs text-[var(--muted-foreground)]">{b.city || "India"}</div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Create User + Extension */}
      {(user?.role === "super_admin" || user?.role === "branch_admin") && showCreateUser && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <UserPlus className="h-4 w-4 text-blue-700" />
              New Team Member &amp; Extension
            </CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-7">
            <Input placeholder="Full Name" value={uName} onChange={(e) => setUName(e.target.value)} />
            <Input placeholder="Email" value={uEmail} onChange={(e) => setUEmail(e.target.value)} />
            <Select value={uRole} onChange={(e) => setURole(e.target.value)}>
              <option value="employee">Employee</option>
              <option value="team_leader">Team Leader</option>
              {user.role === "super_admin" && <option value="branch_admin">Branch Admin</option>}
            </Select>
            {user.role === "super_admin" && (
              <Select
                value={uBranchId || branches[0]?.id || ""}
                onChange={(e) => setUBranchId(e.target.value)}
              >
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </Select>
            )}
            <div className="space-y-1">
              <Input
                aria-label="Extension (optional)"
                placeholder="Extension will be auto-generated"
                value={uExt}
                onChange={(e) => setUExt(e.target.value)}
              />
              <p className="text-[11px] text-[var(--muted-foreground)]">
                Extension will be auto-generated
              </p>
            </div>
            <Input
              placeholder="+919845000109"
              value={uPhone}
              onChange={(e) => setUPhone(e.target.value)}
            />
            <Button variant="outline" onClick={() => createUserMutation.mutate()}>Save User</Button>
          </CardContent>
        </Card>
      )}

      {/* Users & Extensions Table */}
      <Card>
        <CardHeader>
          <CardTitle>Directory & Extensions ({users.length})</CardTitle>
          <CardDescription>Teams in scope: {teams.map((t) => t.name).join(", ") || "None"}</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="max-h-[calc(100vh-300px)] overflow-x-auto overflow-y-auto">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 z-10 bg-blue-50 text-slate-700">
                <tr className="border-b border-[var(--border)] text-xs uppercase text-slate-700">
                  <th className="py-2 pr-4">Name</th>
                  <th className="py-2 pr-4">Role</th>
                  <th className="py-2 pr-4">Branch</th>
                  <th className="py-2 pr-4">Extension</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {users.map((u) => {
                  const isEditing = editingUserId === u.id;
                  return (
                    <React.Fragment key={u.id}>
                      <tr className="hover:bg-blue-50/60">
                        <td className="py-2.5 pr-4">
                          <div className="font-medium text-[var(--foreground)]">{u.full_name}</div>
                          <div className="text-xs text-[var(--muted-foreground)]">{u.email}</div>
                        </td>
                        <td className="py-2.5 pr-4">
                          <Badge variant="neutral">{u.role}</Badge>
                        </td>
                        <td className="py-2.5 pr-4 text-xs text-[var(--text-body)]">{u.branch_name || "Org-Wide"}</td>
                        <td className="font-mono-telemetry py-2.5 pr-4 text-xs">{u.extension || "—"}</td>
                        <td className="py-2.5 pr-4">
                          <Badge variant={statusToBadgeVariant(u.is_active ? "active" : "denied")}>
                            {u.is_active ? "Active" : "Inactive"}
                          </Badge>
                        </td>
                        <td className="py-2.5 text-right">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => setEditingUserId((prev) => (prev === u.id ? null : u.id))}
                          >
                            {isEditing ? (
                              <>
                                Close <ChevronDown className="h-3.5 w-3.5" />
                              </>
                            ) : (
                              <>
                                Edit <ChevronRight className="h-3.5 w-3.5" />
                              </>
                            )}
                          </Button>
                        </td>
                      </tr>
                      {isEditing && (
                        <tr className="bg-[var(--surface-subtle)]">
                          <td colSpan={6} className="px-4 py-3 text-xs text-[var(--text-body)]">
                            <div className="flex flex-wrap items-center justify-between gap-4">
                              <div className="flex flex-wrap items-center gap-4">
                                <div>
                                  <span className="font-semibold text-[var(--foreground)]">Phone Endpoint: </span>
                                  <span className="font-mono-telemetry">{u.phone_e164 || "—"}</span>
                                </div>
                                <div className="flex items-center gap-1.5">
                                  <span className="font-semibold text-[var(--foreground)]">Recording Access:</span>
                                  {u.recording_access_authorized ? (
                                    <Badge variant="success">Authorized</Badge>
                                  ) : (
                                    <Badge variant="neutral">Denied</Badge>
                                  )}
                                </div>
                                <div>
                                  <span className="font-semibold text-[var(--foreground)]">Availability: </span>
                                  <span>{u.availability_status || "available"}</span>
                                </div>
                              </div>

                              {(user?.role === "super_admin" || user?.role === "branch_admin") &&
                                u.id !== user.id && (
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    onClick={() => toggleActiveMutation.mutate(u)}
                                  >
                                    {u.is_active ? "Deactivate Account" : "Activate Account"}
                                  </Button>
                                )}
                            </div>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
