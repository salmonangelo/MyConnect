"use client";

import React from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Building2, Mail, MapPin, Phone } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import type { CustomerDetail } from "@/lib/types";
import { formatUtcToLocal } from "@/lib/utils";
import { Badge, statusToBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function CustomerDetailPage() {
  const params = useParams<{ id: string }>();
  const customerId = params?.id;

  const { data, isLoading, error } = useQuery({
    queryKey: ["customer", customerId],
    queryFn: () => apiFetch<CustomerDetail>(`/customers/${customerId}`),
    enabled: Boolean(customerId),
  });

  if (isLoading) {
    return <div className="theme-card h-64 animate-pulse rounded-3xl border" />;
  }

  if (error || !data) {
    return (
      <Card>
        <CardContent className="py-10 text-center text-sm text-red-600">
          Unable to load customer record or access denied for your branch scope.
        </CardContent>
      </Card>
    );
  }

  const { customer, leads, timeline } = data;

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <Button asChild variant="outline" size="sm">
          <Link href="/leads">
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Leads
          </Link>
        </Button>
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[var(--foreground)]">
            {customer.full_name}
          </h1>
          <p className="font-mono-telemetry text-xs text-[var(--muted-foreground)]">{customer.phone_e164}</p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Customer Profile</CardTitle>
            <CardDescription>Centralized organization master record</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="flex items-center gap-2 text-[var(--text-body)]">
              <Phone className="h-4 w-4 text-[var(--muted-foreground)]" />
              <span className="font-mono-telemetry">{customer.phone_e164}</span>
            </div>
            {customer.email && (
              <div className="flex items-center gap-2 text-[var(--text-body)]">
                <Mail className="h-4 w-4 text-[var(--muted-foreground)]" />
                <span>{customer.email}</span>
              </div>
            )}
            {customer.company && (
              <div className="flex items-center gap-2 text-[var(--text-body)]">
                <Building2 className="h-4 w-4 text-[var(--muted-foreground)]" />
                <span>{customer.company}</span>
              </div>
            )}
            {customer.city && (
              <div className="flex items-center gap-2 text-[var(--text-body)]">
                <MapPin className="h-4 w-4 text-[var(--muted-foreground)]" />
                <span>{customer.city}</span>
              </div>
            )}

            <div className="border-t border-[var(--border-subtle)] pt-3">
              <div className="mb-2 text-xs font-semibold uppercase text-[var(--muted-foreground)]">
                Scoped Branch Leads ({leads.length})
              </div>
              <div className="space-y-2">
                {leads.map((l) => (
                  <div
                    key={l.id}
                    className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] p-3 text-xs"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-[var(--foreground)]">{l.branch_name || "Branch"}</span>
                      <Badge variant={statusToBadgeVariant(l.status)}>{l.status}</Badge>
                    </div>
                    <div className="mt-1 text-[var(--muted-foreground)]">
                      Owner: {l.assigned_to_name || "Unassigned"} • Source: {l.source}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Interaction Timeline</CardTitle>
            <CardDescription>
              Calls, mandatory call outcomes, follow-ups, and lead status history
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {timeline.length === 0 ? (
              <p className="py-8 text-center text-xs text-[var(--muted-foreground)]">
                No interactions recorded yet.
              </p>
            ) : (
              timeline.map((item) => (
                <div
                  key={item.id}
                  className="rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-4 text-sm"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Badge variant={statusToBadgeVariant(item.item_type)}>{item.item_type}</Badge>
                      <span className="font-medium text-[var(--foreground)]">{item.title}</span>
                    </div>
                    <span className="text-xs text-[var(--muted-foreground)]">
                      {formatUtcToLocal(item.created_at)}
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs text-[var(--text-body)]">{item.summary}</p>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
