import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Lead Assignment",
  description: "Monitor geo-routed leads, caller workload caps, and queued trial enquiries.",
};

export default function RoutingLayout({ children }: { children: React.ReactNode }) {
  return children;
}
