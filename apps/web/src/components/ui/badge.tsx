import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap",
  {
    variants: {
      variant: {
        neutral: "border-slate-200 bg-slate-100 text-slate-700",
        info: "border-blue-200 bg-blue-50 text-blue-700",
        success: "border-emerald-600 bg-emerald-600 text-white",
        warning: "border-amber-500 bg-amber-500 text-white",
        danger: "border-rose-600 bg-rose-600 text-white",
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
