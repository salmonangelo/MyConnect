import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "AI Voice Agent",
  description: "Run browser AI voice conversations and Tone outbound AI phone calls with Sarvam and Groq.",
};

export default function AIVoiceLayout({ children }: { children: React.ReactNode }) {
  return children;
}
