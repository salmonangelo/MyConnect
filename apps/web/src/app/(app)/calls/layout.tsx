import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Calls & Recordings",
  description: "Inspect branch call logs, outcomes, durations, and authorized call recordings.",
};

export default function CallsLayout({ children }: { children: React.ReactNode }) {
  return children;
}
