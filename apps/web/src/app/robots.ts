import type { MetadataRoute } from "next";

const SITE_URL = (
  process.env.NEXT_PUBLIC_SITE_URL || "https://my-connect-navy.vercel.app"
).replace(/\/$/, "");

export default function robots(): MetadataRoute.Robots {
  return {
    rules: [
      {
        userAgent: "*",
        allow: ["/", "/enquiry", "/login", "/privacy", "/terms"],
        disallow: [
          "/dashboard",
          "/workspace",
          "/leads",
          "/calls",
          "/follow-ups",
          "/routing",
          "/analytics",
          "/team",
          "/telephony",
          "/audit-logs",
          "/ai-voice",
          "/customers/",
        ],
      },
    ],
    sitemap: `${SITE_URL}/sitemap.xml`,
  };
}
