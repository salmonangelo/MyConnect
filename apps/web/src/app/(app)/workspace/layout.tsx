import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Caller Workspace",
  description: "Initiate outbound calls, handle live call state, and log mandatory call outcomes.",
};

export default function WorkspaceLayout({ children }: { children: React.ReactNode }) {
  return children;
}
