import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap",
  {
    variants: {
      variant: {
        neutral: "border-[var(--border)] bg-[var(--surface-subtle)] text-[var(--text-body)]",
        info: "border-blue-200 bg-blue-50 text-blue-800",
        success: "border-emerald-200 bg-emerald-50 text-emerald-800",
        warning: "border-amber-200 bg-amber-50 text-amber-900",
        danger: "border-red-200 bg-red-50 text-red-800",
      },
    },
    defaultVariants: {
      variant: "neutral",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export function statusToBadgeVariant(status: string): BadgeProps["variant"] {
  const s = status.toLowerCase();
  if (["connected", "completed", "converted", "available", "ok", "active"].includes(s)) {
    return "success";
  }
  if (["ringing", "queued", "follow-up", "due", "pending", "assigned", "reconnecting"].includes(s)) {
    return "warning";
  }
  if (["missed", "overdue", "failed", "busy", "no_answer", "lost", "denied", "error"].includes(s)) {
    return "danger";
  }
  if (["interested", "contacted", "incoming", "outgoing"].includes(s)) {
    return "info";
  }
  return "neutral";
}
