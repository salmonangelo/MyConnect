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
    return <div className="h-64 animate-pulse rounded-lg border border-slate-200 bg-white" />;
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
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            {customer.full_name}
          </h1>
          <p className="font-mono-telemetry text-xs text-slate-500">{customer.phone_e164}</p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Customer Profile</CardTitle>
            <CardDescription>Centralized organization master record</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="flex items-center gap-2 text-slate-700">
              <Phone className="h-4 w-4 text-slate-400" />
              <span className="font-mono-telemetry">{customer.phone_e164}</span>
            </div>
            {customer.email && (
              <div className="flex items-center gap-2 text-slate-700">
                <Mail className="h-4 w-4 text-slate-400" />
                <span>{customer.email}</span>
              </div>
            )}
            {customer.company && (
              <div className="flex items-center gap-2 text-slate-700">
                <Building2 className="h-4 w-4 text-slate-400" />
                <span>{customer.company}</span>
              </div>
            )}
            {customer.city && (
              <div className="flex items-center gap-2 text-slate-700">
                <MapPin className="h-4 w-4 text-slate-400" />
                <span>{customer.city}</span>
              </div>
            )}

            <div className="border-t border-slate-100 pt-3">
              <div className="mb-2 text-xs font-semibold uppercase text-slate-500">
                Scoped Branch Leads ({leads.length})
              </div>
              <div className="space-y-2">
                {leads.map((l) => (
                  <div
                    key={l.id}
                    className="rounded-md border border-slate-100 bg-slate-50 p-2.5 text-xs"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-slate-800">{l.branch_name || "Branch"}</span>
                      <Badge variant={statusToBadgeVariant(l.status)}>{l.status}</Badge>
                    </div>
                    <div className="mt-1 text-slate-500">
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
              Calls, mandatory dispositions, follow-ups, and lead status history
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {timeline.length === 0 ? (
              <p className="py-8 text-center text-xs text-slate-500">
                No interactions recorded yet.
              </p>
            ) : (
              timeline.map((item) => (
                <div
                  key={item.id}
                  className="rounded-md border border-slate-200 bg-white p-3.5 text-sm"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Badge variant={statusToBadgeVariant(item.item_type)}>{item.item_type}</Badge>
                      <span className="font-medium text-slate-900">{item.title}</span>
                    </div>
                    <span className="text-xs text-slate-400">
                      {formatUtcToLocal(item.created_at)}
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs text-slate-600">{item.summary}</p>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
