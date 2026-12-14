import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Customer Profile",
  description: "View customer contact details, lead history, call timeline, and follow-up records.",
};

export default function CustomerDetailLayout({ children }: { children: React.ReactNode }) {
  return children;
}
