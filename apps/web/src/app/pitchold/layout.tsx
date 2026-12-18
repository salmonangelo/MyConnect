import type { Metadata } from "next";
import { Manrope, JetBrains_Mono } from "next/font/google";
import "leaflet/dist/leaflet.css";
import "./pitch-cinema.css";

const manrope = Manrope({
  subsets: ["latin"],
  variable: "--font-pitch-sans",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-pitch-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "SLAM Connect — StartupTN Interactive Product Story",
  description:
    "Cinematic interactive presentation of SLAM Connect: multi-branch telecalling ERP, smart geo-routing, and conversational AI lead engagement.",
};

export default function PitchLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <div
      className={`${manrope.variable} ${jetbrainsMono.variable} min-h-[100dvh] bg-[#F8FAFC] text-[#0F172A] selection:bg-[#2563EB] selection:text-white`}
      style={{ fontFamily: "var(--font-pitch-sans), system-ui, sans-serif" }}
    >
      {children}
    </div>
  );
}
