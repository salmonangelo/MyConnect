import type { MetadataRoute } from "next";
import { BRAND } from "@/lib/brand";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: `${BRAND.appName} — ${BRAND.orgName} CRM`,
    short_name: BRAND.appName,
    description:
      "Multi-studio telecalling and trial booking workspace for SLAM Fitness Studio (concept case study).",
    start_url: "/workspace",
    display: "standalone",
    background_color: BRAND.colors.canvas,
    theme_color: BRAND.colors.obsidian,
    orientation: "portrait-primary",
    icons: [
      {
        src: "/icons/icon-192.svg",
        sizes: "192x192",
        type: "image/svg+xml",
        purpose: "any",
      },
      {
        src: "/icons/icon-512.svg",
        sizes: "512x512",
        type: "image/svg+xml",
        purpose: "maskable",
      },
    ],
  };
}
