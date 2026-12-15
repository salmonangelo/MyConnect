"use client";

import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Lock, PhoneForwarded, ShieldCheck } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch, ApiError } from "@/lib/api-client";
import type { TelephonyConfig } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

export default function TelephonyConfigPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();

  const [providerType, setProviderType] = useState<"simulator" | "exotel">("simulator");
  const [region, setRegion] = useState<"in" | "sg">("in");
  const [accountSid, setAccountSid] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [apiToken, setApiToken] = useState("");
  const [webhookToken, setWebhookToken] = useState("");
  const [incomingPhone, setIncomingPhone] = useState("");
  const [outgoingPhone, setOutgoingPhone] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const { data: config, isLoading } = useQuery({
    queryKey: ["telephony", "config"],
    queryFn: () => apiFetch<TelephonyConfig>("/telephony/config"),
    enabled: user?.role === "super_admin",
  });

  useEffect(() => {
    if (!config) return;
    setProviderType(config.provider_type);
    setRegion((config.exotel_region as "in" | "sg") || "in");
    setAccountSid(config.exotel_account_sid || "");
    const inc = config.numbers.find((n) => n.direction === "incoming");
    const out = config.numbers.find((n) => n.direction === "outgoing");
    if (inc) setIncomingPhone(inc.phone_e164);
    if (out) setOutgoingPhone(out.phone_e164);
  }, [config]);

  const saveConfigMutation = useMutation({
    mutationFn: () =>
      apiFetch("/telephony/config", {
        method: "PUT",
        body: JSON.stringify({
          provider_type: providerType,
          exotel_region: region,
          exotel_account_sid: accountSid || null,
          exotel_api_key: apiKey || null,
          exotel_api_token: apiToken || null,
          webhook_token: webhookToken || null,
          recording_enabled: true,
          recording_channels: "dual",
        }),
      }),
    onSuccess: () => {
      setErrMsg(null);
      setMsg("Central telephony settings encrypted and saved.");
      setApiKey("");
      setApiToken("");
      queryClient.invalidateQueries({ queryKey: ["telephony", "config"] });
    },
    onError: (err) => setErrMsg(err instanceof ApiError ? err.message : "Failed to save config"),
  });

  const saveNumbersMutation = useMutation({
    mutationFn: () =>
      apiFetch("/telephony/numbers", {
        method: "PUT",
        body: JSON.stringify({
          incoming_phone: incomingPhone,
          outgoing_phone: outgoingPhone,
        }),
      }),
    onSuccess: () => {
      setErrMsg(null);
      setMsg("Central two-number configuration updated atomically.");
      queryClient.invalidateQueries({ queryKey: ["telephony", "config"] });
    },
    onError: (err) =>
      setErrMsg(err instanceof ApiError ? err.message : "Failed to update central numbers"),
  });

  const healthMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ provider: string; healthy: boolean; message: string }>("/telephony/health-check", {
        method: "POST",
      }),
    onSuccess: (res) => {
      setErrMsg(null);
      setMsg(`Health check (${res.provider}): ${res.message}`);
      queryClient.invalidateQueries({ queryKey: ["telephony", "config"] });
    },
    onError: (err) => setErrMsg(err instanceof ApiError ? err.message : "Health check failed"),
  });

  if (user?.role !== "super_admin") {
    return (
      <Card>
        <CardContent className="flex flex-col items-center gap-2 py-12 text-center">
          <Lock className="h-8 w-8 text-red-600" />
          <h2 className="text-base font-semibold text-[var(--foreground)]">Access Denied</h2>
          <p className="max-w-md text-xs text-[var(--muted-foreground)]">
            Branches cannot configure telephony accounts or virtual numbers. Only Super Admin manages
            the centralized Exotel integration and the two organization-wide virtual numbers.
          </p>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[var(--foreground)]">
            Central Telephony Configuration
          </h1>
          <p className="text-sm text-[var(--muted-foreground)]">
            Organization-wide Exotel credentials and the strict Two-Virtual-Number invariant.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => healthMutation.mutate()}>
          <Activity className="h-3.5 w-3.5" />
          Test Provider Connection
        </Button>
      </div>

      {errMsg && (
        <div role="alert" className="rounded-lg bg-rose-600 px-4 py-2.5 text-xs font-medium text-white shadow-sm">
          {errMsg}
        </div>
      )}
      {msg && (
        <div className="rounded-lg bg-emerald-600 px-4 py-2.5 text-xs font-medium text-white shadow-sm">
          {msg}
        </div>
      )}

      {isLoading ? (
        <div className="theme-card h-64 animate-pulse rounded-2xl border" />
      ) : (
        <>
          {/* Telephony Status KPI Strip */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <Card
              className={
                config?.is_active
                  ? "border-emerald-600 bg-emerald-600 text-white"
                  : "border-amber-500 bg-amber-500 text-white"
              }
            >
              <CardHeader className="pb-1">
                <CardDescription className={config?.is_active ? "text-emerald-100" : "text-amber-50"}>
                  Provider Status
                </CardDescription>
                <CardTitle className="text-xl font-bold uppercase text-white">
                  {config?.provider_type || "SIMULATOR"} • {config?.is_active ? "Active" : "Inactive"}
                </CardTitle>
              </CardHeader>
            </Card>
            <Card className="border-blue-700 bg-blue-700 text-white">
              <CardHeader className="pb-1">
                <CardDescription className="text-blue-100/90">Central Virtual Numbers</CardDescription>
                <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
                  {config?.numbers.length ?? 0} / 2
                </CardTitle>
              </CardHeader>
            </Card>
            <Card className="border-blue-600 bg-blue-600 text-white">
              <CardHeader className="pb-1">
                <CardDescription className="text-blue-100/90">Call Recording</CardDescription>
                <CardTitle className="text-xl font-bold uppercase text-white">
                  {config?.recording_enabled ? `${config.recording_channels} channel` : "Disabled"}
                </CardTitle>
              </CardHeader>
            </Card>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Exact Two Numbers Card */}
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle className="flex items-center gap-2">
                  <PhoneForwarded className="h-4 w-4 text-blue-700" />
                  Central Two-Number Registry
                </CardTitle>
                <Badge variant="info">Invariant: 1 In + 1 Out</Badge>
              </div>
              <CardDescription>
                All branches share these exact two organization virtual numbers. Third numbers and
                branch-owned numbers are blocked at database and service layers.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-1.5">
                <label htmlFor="incoming-num" className="text-xs font-medium text-[var(--text-body)]">
                  Central Incoming Virtual Number (E.164)
                </label>
                <Input
                  id="incoming-num"
                  className="font-mono-telemetry"
                  value={incomingPhone}
                  onChange={(e) => setIncomingPhone(e.target.value)}
                  placeholder="+918040001000"
                />
              </div>

              <div className="space-y-1.5">
                <label htmlFor="outgoing-num" className="text-xs font-medium text-[var(--text-body)]">
                  Central Outgoing Virtual Number (E.164)
                </label>
                <Input
                  id="outgoing-num"
                  className="font-mono-telemetry"
                  value={outgoingPhone}
                  onChange={(e) => setOutgoingPhone(e.target.value)}
                  placeholder="+918040002000"
                />
              </div>

              <Button
                onClick={() => saveNumbersMutation.mutate()}
                disabled={saveNumbersMutation.isPending}
              >
                {saveNumbersMutation.isPending ? "Saving..." : "Save Central Virtual Numbers"}
              </Button>
            </CardContent>
          </Card>

          {/* Exotel / Simulator Credentials */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-emerald-600" />
                Provider & Encrypted Credentials
              </CardTitle>
              <CardDescription>
                Credentials are encrypted at rest with AES-256-GCM and never exposed to browsers.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium text-[var(--text-body)]">Provider Mode</label>
                  <Select
                    value={providerType}
                    onChange={(e) => setProviderType(e.target.value as "simulator" | "exotel")}
                  >
                    <option value="simulator">Simulator (Deterministic Demo)</option>
                    <option value="exotel">Exotel Programmable Voice v1</option>
                  </Select>
                </div>
                <div className="space-y-1">
                  <label className="text-xs font-medium text-[var(--text-body)]">Exotel Region</label>
                  <Select
                    value={region}
                    onChange={(e) => setRegion(e.target.value as "in" | "sg")}
                  >
                    <option value="in">Mumbai (api.in.exotel.com)</option>
                    <option value="sg">Singapore (api.exotel.com)</option>
                  </Select>
                </div>
              </div>

              <div className="space-y-1">
                <label className="text-xs font-medium text-[var(--text-body)]">Exotel Account SID</label>
                <Input
                  value={accountSid}
                  onChange={(e) => setAccountSid(e.target.value)}
                  placeholder="your_account_sid"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium text-[var(--text-body)]">
                    API Key ({config?.exotel_api_key_masked || "not set"})
                  </label>
                  <Input
                    type="password"
                    value={apiKey}
                    onChange={(e) => setApiKey(e.target.value)}
                    placeholder="Leave blank to keep existing"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-xs font-medium text-[var(--text-body)]">
                    API Token ({config?.exotel_api_token_masked || "not set"})
                  </label>
                  <Input
                    type="password"
                    value={apiToken}
                    onChange={(e) => setApiToken(e.target.value)}
                    placeholder="Leave blank to keep existing"
                  />
                </div>
              </div>

              <div className="space-y-1">
                <label className="text-xs font-medium text-[var(--text-body)]">
                  Webhook Secret Token ({config?.webhook_token_masked || "not set"})
                </label>
                <Input
                  type="password"
                  value={webhookToken}
                  onChange={(e) => setWebhookToken(e.target.value)}
                  placeholder="Minimum 8 chars"
                />
              </div>

              <Button
                onClick={() => saveConfigMutation.mutate()}
                disabled={saveConfigMutation.isPending}
              >
                {saveConfigMutation.isPending ? "Encrypting..." : "Save Telephony Provider Config"}
              </Button>
            </CardContent>
          </Card>
        </div>
        </>
      )}
    </div>
  );
}
