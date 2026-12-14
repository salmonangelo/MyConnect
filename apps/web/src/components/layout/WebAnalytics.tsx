"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";
import { useReportWebVitals } from "next/web-vitals";

declare global {
  interface Window {
    va?: (event: string, data?: Record<string, unknown>) => void;
  }
}

export function WebAnalytics() {
  const pathname = usePathname();

  useReportWebVitals((metric) => {
    if (typeof window !== "undefined" && typeof window.va === "function") {
      window.va("event", {
        name: `web_vital_${metric.name.toLowerCase()}`,
        value: Math.round(metric.value),
        rating: metric.rating,
      });
    }
  });

  useEffect(() => {
    if (typeof window === "undefined") return;
    const isVercelHost = window.location.hostname.endsWith(".vercel.app");
    if (!isVercelHost && process.env.NEXT_PUBLIC_ENABLE_VERCEL_ANALYTICS !== "true") {
      return;
    }
    if (document.querySelector('script[src="/_vercel/insights/script.js"]')) return;
    const script = document.createElement("script");
    script.src = "/_vercel/insights/script.js";
    script.defer = true;
    document.head.appendChild(script);
  }, []);

  useEffect(() => {
    if (typeof window !== "undefined" && typeof window.va === "function") {
      window.va("pageview", { path: pathname });
    }
  }, [pathname]);

  return null;
}
