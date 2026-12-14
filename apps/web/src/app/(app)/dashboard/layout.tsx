import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Dashboard",
  description: "Branch and organization overview of leads, calls, follow-ups, and studio performance.",
};

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return children;
}
