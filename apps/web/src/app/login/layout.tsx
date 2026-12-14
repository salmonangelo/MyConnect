import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Staff Sign In",
  description: "Sign in to SLAM Connect to access your studio calling workspace, leads, and analytics.",
};

export default function LoginLayout({ children }: { children: React.ReactNode }) {
  return children;
}
