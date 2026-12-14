import { ImageResponse } from "next/og";

export const alt = "SLAM Connect — Multi-Studio Telecalling & Trial Conversion CRM";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OpenGraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "64px",
          background: "linear-gradient(135deg, #0f172a 0%, #1e293b 60%, #065f46 100%)",
          color: "#ffffff",
          fontFamily: "sans-serif",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "16px" }}>
          <div
            style={{
              width: "44px",
              height: "44px",
              borderRadius: "10px",
              background: "#10b981",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              fontWeight: 700,
              fontSize: "24px",
              color: "#0f172a",
            }}
          >
            S
          </div>
          <span style={{ fontSize: "28px", fontWeight: 700, letterSpacing: "-0.02em" }}>
            SLAM Connect
          </span>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: "16px", maxWidth: "900px" }}>
          <div style={{ fontSize: "56px", fontWeight: 800, lineHeight: 1.1 }}>
            Multi-Studio Telecalling &amp; AI Voice CRM
          </div>
          <div style={{ fontSize: "26px", color: "#cbd5e1", lineHeight: 1.4 }}>
            Geo-routed trial intake, caller load balancing, mandatory call outcomes, and live
            branch analytics for SLAM Fitness Studio.
          </div>
        </div>

        <div style={{ display: "flex", gap: "24px", fontSize: "20px", color: "#a7f3d0" }}>
          <span>Kilpauk · Anna Nagar · Adyar</span>
          <span>•</span>
          <span>Zero-Leak Lead Routing</span>
        </div>
      </div>
    ),
    size
  );
}
