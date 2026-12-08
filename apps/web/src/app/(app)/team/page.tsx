"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Plus, UserPlus } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch, ApiError } from "@/lib/api-client";
import type { Branch, Team, UserSummary } from "@/lib/types";
import { Badge, statusToBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

export default function TeamManagementPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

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
    mutationFn: () =>
      apiFetch("/users", {
        method: "POST",
        body: JSON.stringify({
          full_name: uName,
          email: uEmail,
          password: uPassword,
          role: uRole,
          branch_id: user?.role === "super_admin" ? uBranchId || branches[0]?.id : null,
          extension: uExt || null,
          phone: uPhone || null,
        }),
      }),
    onSuccess: () => {
      setErrMsg(null);
      setMsg("User & extension created.");
      setUName("");
      setUEmail("");
      setUExt("");
      setUPhone("");
      queryClient.invalidateQueries({ queryKey: ["users"] });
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
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Branches, Teams & Extensions
        </h1>
        <p className="text-sm text-slate-500">
          Organization hierarchy with unique employee extensions and E.164 phone endpoints.
        </p>
      </div>

      {errMsg && (
        <div role="alert" className="rounded-md border border-red-200 bg-red-50 px-4 py-2 text-xs text-red-700">
          {errMsg}
        </div>
      )}
      {msg && (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-2 text-xs text-emerald-800">
          {msg}
        </div>
      )}

      {/* Branches Section */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Building2 className="h-4 w-4 text-blue-700" />
            Branches ({branches.length})
          </CardTitle>
          <CardDescription>
            Branches isolate CRM leads and team activity; telephony numbers remain centralized.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {user?.role === "super_admin" && (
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
              <Button onClick={() => createBranchMutation.mutate()}>
                <Plus className="h-3.5 w-3.5" />
                Add Branch
              </Button>
            </div>
          )}

          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            {branches.map((b) => (
              <div key={b.id} className="rounded-md border border-slate-200 bg-slate-50 p-3">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-900">{b.name}</span>
                  <Badge variant="info">{b.code}</Badge>
                </div>
                <div className="mt-1 text-xs text-slate-500">{b.city || "India"}</div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Create User + Extension */}
      {(user?.role === "super_admin" || user?.role === "branch_admin") && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <UserPlus className="h-4 w-4 text-blue-700" />
              Create Team Member & Extension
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
            <Input placeholder="EXT-109" value={uExt} onChange={(e) => setUExt(e.target.value)} />
            <Input
              placeholder="+919845000109"
              value={uPhone}
              onChange={(e) => setUPhone(e.target.value)}
            />
            <Button onClick={() => createUserMutation.mutate()}>Create User</Button>
          </CardContent>
        </Card>
      )}

      {/* Users & Extensions Table */}
      <Card>
        <CardHeader>
          <CardTitle>Directory & Extensions ({users.length})</CardTitle>
          <CardDescription>Teams in scope: {teams.map((t) => t.name).join(", ") || "None"}</CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                <th className="py-2 pr-4">Name</th>
                <th className="py-2 pr-4">Role</th>
                <th className="py-2 pr-4">Branch</th>
                <th className="py-2 pr-4">Extension</th>
                <th className="py-2 pr-4">Endpoint</th>
                <th className="py-2 pr-4">Recordings</th>
                <th className="py-2 text-right">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="py-2.5 pr-4">
                    <div className="font-medium text-slate-900">{u.full_name}</div>
                    <div className="text-xs text-slate-500">{u.email}</div>
                  </td>
                  <td className="py-2.5 pr-4">
                    <Badge variant="neutral">{u.role}</Badge>
                  </td>
                  <td className="py-2.5 pr-4 text-xs text-slate-600">{u.branch_name || "Org-Wide"}</td>
                  <td className="font-mono-telemetry py-2.5 pr-4 text-xs">{u.extension || "—"}</td>
                  <td className="font-mono-telemetry py-2.5 pr-4 text-xs">{u.phone_e164 || "—"}</td>
                  <td className="py-2.5 pr-4 text-xs">
                    {u.recording_access_authorized ? (
                      <Badge variant="success">Authorized</Badge>
                    ) : (
                      <Badge variant="neutral">Denied</Badge>
                    )}
                  </td>
                  <td className="py-2.5 text-right">
                    <div className="flex items-center justify-end gap-2">
                      <Badge variant={statusToBadgeVariant(u.is_active ? "active" : "denied")}>
                        {u.is_active ? "Active" : "Inactive"}
                      </Badge>
                      {(user?.role === "super_admin" || user?.role === "branch_admin") &&
                        u.id !== user.id && (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => toggleActiveMutation.mutate(u)}
                          >
                            {u.is_active ? "Deactivate" : "Activate"}
                          </Button>
                        )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
