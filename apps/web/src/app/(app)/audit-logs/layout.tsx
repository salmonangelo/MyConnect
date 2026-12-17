import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Activity Log",
  description: "Inspect organization-wide security, login, recording access, and AI audit events.",
};

export default function AuditLogsLayout({ children }: { children: React.ReactNode }) {
  return children;
}
