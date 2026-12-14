import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Leads CRM",
  description: "Browse, filter, import, and manage branch-scoped trial leads and customer profiles.",
};

export default function LeadsLayout({ children }: { children: React.ReactNode }) {
  return children;
}
