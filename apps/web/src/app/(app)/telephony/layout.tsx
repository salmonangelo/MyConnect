import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Phone Lines",
  description: "Configure telephony provider credentials, virtual numbers, and health checks.",
};

export default function TelephonyLayout({ children }: { children: React.ReactNode }) {
  return children;
}
