import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Knowledge Base",
  description:
    "View and edit the Gemini Live Studio Knowledge Base used during Exotel AI phone calls.",
};

export default function KnowledgeBaseLayout({ children }: { children: React.ReactNode }) {
  return children;
}
