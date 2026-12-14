import type { Metadata, Viewport } from "next";
import { Plus_Jakarta_Sans, JetBrains_Mono } from "next/font/google";
import { AppProviders } from "@/lib/query-provider";
import { BRAND } from "@/lib/brand";
import { ConsentBanner } from "@/components/layout/ConsentBanner";
import { WebAnalytics } from "@/components/layout/WebAnalytics";
import "./globals.css";

const SITE_URL = (
  process.env.NEXT_PUBLIC_SITE_URL || "https://my-connect-navy.vercel.app"
).replace(/\/$/, "");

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
  metadataBase: new URL(SITE_URL),
  title: {
    default: `${BRAND.appName} — ${BRAND.orgName} CRM`,
    template: `%s | ${BRAND.appName}`,
  },
  description:
    "Centralized multi-studio telecalling, geo-routed trial intake, and AI voice CRM for SLAM Fitness Studio in Chennai.",
  openGraph: {
    type: "website",
    siteName: BRAND.appName,
    title: `${BRAND.appName} — ${BRAND.orgName} CRM`,
    description:
      "Centralized multi-studio telecalling, geo-routed trial intake, and AI voice CRM for SLAM Fitness Studio.",
    images: [{ url: "/opengraph-image", width: 1200, height: 630, alt: `${BRAND.appName} preview` }],
  },
  twitter: {
    card: "summary_large_image",
    title: `${BRAND.appName} — ${BRAND.orgName} CRM`,
    description:
      "Centralized multi-studio telecalling, geo-routed trial intake, and AI voice CRM for SLAM Fitness Studio.",
    images: ["/opengraph-image"],
  },
  manifest: "/manifest.webmanifest",
  appleWebApp: {
    capable: true,
    statusBarStyle: "default",
    title: BRAND.appName,
  },
};

export const viewport: Viewport = {
  themeColor: "#ffffff",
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
      <body className="min-h-[100dvh] bg-slate-50 text-slate-700 antialiased">
        <AppProviders>
          {children}
          <ConsentBanner />
          <WebAnalytics />
        </AppProviders>
      </body>
    </html>
  );
}
