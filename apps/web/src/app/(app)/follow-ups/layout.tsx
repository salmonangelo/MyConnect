import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Follow-ups",
  description: "Track pending, due, and overdue callback follow-ups across your studio branch.",
};

export default function FollowUpsLayout({ children }: { children: React.ReactNode }) {
  return children;
}
