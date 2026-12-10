import type { Metadata, Viewport } from "next";
import { Plus_Jakarta_Sans, JetBrains_Mono } from "next/font/google";
import { AppProviders } from "@/lib/query-provider";
import { BRAND } from "@/lib/brand";
import "./globals.css";

const plusJakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: `${BRAND.appName} — ${BRAND.orgName} CRM`,
  description:
    "Centralized multi-studio telecalling and trial conversion CRM concept case study for SLAM Fitness Studio in Chennai.",
  manifest: "/manifest.webmanifest",
  appleWebApp: {
    capable: true,
    statusBarStyle: "default",
    title: BRAND.appName,
  },
};

export const viewport: Viewport = {
  themeColor: BRAND.colors.obsidian,
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${plusJakarta.variable} ${jetbrainsMono.variable}`}>
      <body className="min-h-[100dvh] bg-zinc-100 text-zinc-950 antialiased">
        <AppProviders>{children}</AppProviders>
      </body>
    </html>
  );
}
