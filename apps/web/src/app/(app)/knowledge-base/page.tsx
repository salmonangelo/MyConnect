"use client";

import React from "react";
import { BookOpen } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { KnowledgeBaseEditor } from "@/components/ai/KnowledgeBaseEditor";
import { Badge } from "@/components/ui/badge";

export default function KnowledgeBasePage() {
  const { hasPermission } = useAuth();
  const canReadConfig = hasPermission("ai:config_read");
  const canWriteConfig = hasPermission("ai:config_write");

  return (
    <div className="w-full space-y-6">
      <div className="flex flex-col gap-2 border-b border-[var(--border)] pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight text-[var(--foreground)]">
            <BookOpen className="h-5 w-5 text-blue-600" />
            AI Knowledge Base
          </h1>
          <p className="mt-1 text-sm text-[var(--muted-foreground)]">
            Studio branches, timings, programs, Tamil/English location rules, and FAQs used live on every Exotel + Gemini Live call.
          </p>
        </div>
        <Badge variant="info">Live Synced with Gemini 4 Live</Badge>
      </div>

      <KnowledgeBaseEditor canRead={canReadConfig} canWrite={canWriteConfig} />
    </div>
  );
}
