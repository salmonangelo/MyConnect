import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Team & Branches",
  description: "Manage studio branches, caller load caps, extensions, and leave status.",
};

export default function TeamLayout({ children }: { children: React.ReactNode }) {
  return children;
}
