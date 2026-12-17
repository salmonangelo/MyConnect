"use client";

import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Lock, PhoneForwarded, ShieldCheck, Settings } from "lucide-react";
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
  const [showConfigure, setShowConfigure] = useState(false);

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
      setMsg("Phone settings encrypted and saved.");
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
      setMsg("Central Phone Lines (2) updated.");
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
            Phone Lines
          </h1>
          <p className="text-sm text-[var(--muted-foreground)]">
            Central two-number telephony configuration
          </p>
        </div>
        <Button size="sm" onClick={() => setShowConfigure((v) => !v)}>
          <Settings className="h-3.5 w-3.5" />
          {showConfigure ? "Hide Settings" : "Configure"}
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
        <div className="theme-card h-64 animate-pulse rounded-3xl border" />
      ) : (
        <>
          {/* Telephony Status KPI Strip — 2 Essential Cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Card
              className={
                config?.is_active
                  ? "theme-card-solid flex min-h-[112px] flex-col justify-center border border-emerald-800/35 bg-emerald-600 text-white hover:-translate-y-0.5"
                  : "theme-card-solid flex min-h-[112px] flex-col justify-center border border-amber-700/35 bg-amber-500 text-slate-900 hover:-translate-y-0.5"
              }
            >
              <CardContent className="flex items-center justify-between gap-4 p-4 sm:p-6">
                <div className="flex flex-col justify-center gap-1.5">
                  <CardDescription
                    className={
                      config?.is_active
                        ? "text-xs font-medium text-white/85"
                        : "text-xs font-semibold text-slate-900/80"
                    }
                  >
                    Provider
                  </CardDescription>
                  <CardTitle
                    className={`text-xl font-bold uppercase tracking-tight ${
                      config?.is_active ? "text-white" : "text-slate-900"
                    }`}
                  >
                    {config?.provider_type || "SIMULATOR"} • {config?.is_active ? "Active" : "Inactive"}
                  </CardTitle>
                </div>
                <div
                  className={
                    config?.is_active
                      ? "shrink-0 rounded-xl border border-white/20 bg-white/15 p-2 backdrop-blur-sm"
                      : "shrink-0 rounded-xl border border-slate-900/15 bg-slate-900/10 p-2 backdrop-blur-sm"
                  }
                >
                  <Activity className={`h-5 w-5 ${config?.is_active ? "text-white" : "text-slate-900"}`} />
                </div>
              </CardContent>
            </Card>
            <Card className="theme-card-solid flex min-h-[112px] flex-col justify-center border border-blue-800/35 bg-blue-600 text-white hover:-translate-y-0.5">
              <CardContent className="flex items-center justify-between gap-4 p-4 sm:p-6">
                <div className="flex flex-col justify-center gap-1.5">
                  <CardDescription className="text-xs font-medium text-white/85">
                    Lines Configured
                  </CardDescription>
                  <CardTitle className="font-mono-telemetry text-2xl font-bold text-white">
                    {config?.numbers.length ?? 0} / 2
                  </CardTitle>
                </div>
                <div className="shrink-0 rounded-xl border border-white/20 bg-white/15 p-2 backdrop-blur-sm">
                  <PhoneForwarded className="h-5 w-5 text-white" />
                </div>
              </CardContent>
            </Card>
          </div>

          {showConfigure && (
          <div className="space-y-4">
          <div className="flex justify-end">
            <Button variant="outline" size="sm" onClick={() => healthMutation.mutate()}>
              <Activity className="h-3.5 w-3.5" />
              Test Provider Connection
            </Button>
          </div>
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Central Phone Lines (2) Card */}
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle className="flex items-center gap-2">
                  <PhoneForwarded className="h-4 w-4 text-blue-700" />
                  Central Phone Lines (2)
                </CardTitle>
                <Badge variant="info">1 In + 1 Out</Badge>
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
                {saveConfigMutation.isPending ? "Encrypting..." : "Save Phone Settings"}
              </Button>
            </CardContent>
          </Card>
        </div>
        </div>
        )}
        </>
      )}
    </div>
  );
}
