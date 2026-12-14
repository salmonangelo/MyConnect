import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Analytics",
  description: "Branch conversions, time to first call, CSAT scores, and caller workload metrics.",
};

export default function AnalyticsLayout({ children }: { children: React.ReactNode }) {
  return children;
}
