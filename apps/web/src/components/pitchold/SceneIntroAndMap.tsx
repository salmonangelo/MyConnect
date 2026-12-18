"use client";

import React, { useEffect, useRef, useState } from "react";
import { Activity, Bot, Compass, MapPin, UserCheck } from "lucide-react";
import {
  ILLUSTRATIVE_BRANCHES,
  ILLUSTRATIVE_CUSTOMER_LOCATIONS,
  type CustomerOriginPreset,
} from "./pitch-data";

export function SceneIntroduction() {
  const satellites = [
    { icon: Compass, label: "Smart Geo-Routing", pos: "left-[7%] top-[16%]" },
    { icon: Bot, label: "Tamil / English AI Voice", pos: "right-[7%] top-[16%]" },
    { icon: UserCheck, label: "Human Takeover", pos: "left-[9%] bottom-[16%]" },
    { icon: Activity, label: "Central Command", pos: "right-[9%] bottom-[16%]" },
  ];

  return (
    <div
      id="scene-3"
      className="step"
      data-x="3750"
      data-y="0"
      data-z="-1400"
      data-rotate-y="-10"
      data-scale="1.08"
    >
      <div className="relative flex h-full w-full flex-col items-center justify-center overflow-hidden rounded-[2.5rem] border border-slate-200 bg-white shadow-[0_28px_70px_-15px_rgba(15,23,42,0.14)]">
        {/* Soft Daylight Architectural Team Vignette */}
        <img
          src="/pitch/images/studio-team-banner.png"
          alt="SLAM Fitness team"
          className="anim-kenburns pointer-events-none absolute inset-0 h-full w-full object-cover opacity-15"
        />
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_center,rgba(255,255,255,0.92)_22%,rgba(239,246,255,0.88)_100%)]" />

        {/* Orbital Rings */}
        <div
          aria-hidden="true"
          className="anim-orbit pointer-events-none absolute h-[430px] w-[430px] rounded-full border-2 border-dashed border-blue-400/35"
        />
        <div
          aria-hidden="true"
          className="anim-orbit-rev pointer-events-none absolute h-[290px] w-[290px] rounded-full border border-emerald-400/40"
        />

        {/* Center OS Core */}
        <div className="relative z-10 flex flex-col items-center text-center">
          <div className="mb-3 rounded-full border border-blue-200 bg-blue-50 px-4 py-1 text-xs font-bold uppercase tracking-widest text-blue-700">
            03 · Enter The Platform
          </div>
          <div className="flex h-20 w-20 items-center justify-center rounded-3xl bg-[#2563EB] shadow-[0_20px_45px_-8px_rgba(37,99,235,0.45)]">
            <span className="text-2xl font-black text-white">SC</span>
          </div>
          <h2 className="mt-4 text-5xl font-extrabold tracking-tight text-slate-900">
            SLAM <span className="text-[#2563EB]">CONNECT</span>
          </h2>
          <p className="mt-2 text-lg font-medium text-slate-600">
            One operating system for every branch &amp; call.
          </p>
        </div>

        {/* 4 Symmetrical Orbital Pillars */}
        {satellites.map((s) => {
          const Icon = s.icon;
          return (
            <div
              key={s.label}
              className={`absolute z-10 flex items-center gap-3 rounded-2xl border border-slate-200 bg-white/95 px-4 py-3 shadow-lg backdrop-blur-md ${s.pos}`}
            >
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-50 text-[#2563EB]">
                <Icon className="h-5 w-5" />
              </div>
              <span className="text-sm font-extrabold text-slate-800">{s.label}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function SceneGeoRouting() {
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const leafletMapRef = useRef<import("leaflet").Map | null>(null);
  const routeLayerRef = useRef<import("leaflet").LayerGroup | null>(null);

  const [selectedOrigin, setSelectedOrigin] = useState<CustomerOriginPreset>(
    ILLUSTRATIVE_CUSTOMER_LOCATIONS[0]
  );
  const [tileError, setTileError] = useState(false);

  const targetBranch =
    ILLUSTRATIVE_BRANCHES.find((b) => b.id === selectedOrigin.nearestBranchId) ??
    ILLUSTRATIVE_BRANCHES[0];
  const assignedConsultant = [...targetBranch.consultants].sort(
    (a, b) => a.activeLeads - b.activeLeads
  )[0];

  function renderRouteLayers(
    L: typeof import("leaflet"),
    map: import("leaflet").Map,
    group: import("leaflet").LayerGroup,
    origin: CustomerOriginPreset,
    selectedBranchId: string
  ) {
    group.clearLayers();

    ILLUSTRATIVE_BRANCHES.forEach((branch) => {
      const isWinner = branch.id === selectedBranchId;
      const pinColor = isWinner ? "#2563EB" : "#475569";
      const html = `
        <div style="display:flex;flex-direction:column;align-items:center;transform:translate(-50%,-100%);">
          <div style="margin-bottom:3px;padding:3px 9px;border-radius:9999px;background:${
            isWinner ? "#2563EB" : "#FFFFFF"
          };color:${isWinner ? "#FFFFFF" : "#0F172A"};border:1.5px solid ${
            isWinner ? "#BFDBFE" : "#CBD5E1"
          };font-weight:800;font-size:11px;white-space:nowrap;box-shadow:0 6px 18px rgba(15,23,42,0.18);">
            ${branch.label}
          </div>
          <svg width="28" height="36" viewBox="0 0 28 36" style="filter:drop-shadow(0 4px 8px rgba(15,23,42,0.32));display:block;">
            <path d="M14 0C6.27 0 0 6.27 0 14c0 9.6 14 22 14 22s14-12.4 14-22C28 6.27 21.73 0 14 0z" fill="${pinColor}" stroke="#FFFFFF" stroke-width="2"/>
            <circle cx="14" cy="13.5" r="5" fill="#FFFFFF"/>
          </svg>
        </div>`;

      L.marker([branch.lat, branch.lng], {
        icon: L.divIcon({ html, className: "", iconSize: [0, 0], iconAnchor: [0, 0] }),
      }).addTo(group);

      if (!isWinner) {
        L.polyline(
          [
            [origin.lat, origin.lng],
            [branch.lat, branch.lng],
          ],
          { color: "#94A3B8", weight: 2, dashArray: "6 8", opacity: 0.7 }
        ).addTo(group);
      }
    });

    const customerHtml = `
      <div style="display:flex;flex-direction:column;align-items:center;transform:translate(-50%,-100%);">
        <div style="margin-bottom:3px;padding:3px 9px;border-radius:9999px;background:#059669;color:#FFFFFF;border:1.5px solid #A7F3D0;font-weight:800;font-size:11px;white-space:nowrap;box-shadow:0 6px 18px rgba(5,150,105,0.3);">
          Arjun
        </div>
        <svg width="26" height="34" viewBox="0 0 28 36" style="filter:drop-shadow(0 4px 8px rgba(5,150,105,0.4));display:block;">
          <path d="M14 0C6.27 0 0 6.27 0 14c0 9.6 14 22 14 22s14-12.4 14-22C28 6.27 21.73 0 14 0z" fill="#059669" stroke="#FFFFFF" stroke-width="2"/>
          <circle cx="14" cy="13.5" r="5" fill="#FFFFFF"/>
        </svg>
      </div>`;
    L.marker([origin.lat, origin.lng], {
      icon: L.divIcon({ html: customerHtml, className: "", iconSize: [0, 0], iconAnchor: [0, 0] }),
    }).addTo(group);

    const winner = ILLUSTRATIVE_BRANCHES.find((b) => b.id === selectedBranchId);
    if (winner) {
      L.circle([winner.lat, winner.lng], {
        radius: 950,
        color: "#2563EB",
        weight: 2,
        fillColor: "#3B82F6",
        fillOpacity: 0.14,
      }).addTo(group);
      L.polyline(
        [
          [origin.lat, origin.lng],
          [winner.lat, winner.lng],
        ],
        { color: "#2563EB", weight: 4.5, opacity: 0.95 }
      ).addTo(group);
      map.panTo([(origin.lat + winner.lat) / 2, (origin.lng + winner.lng) / 2], { animate: true });
    }
  }

  useEffect(() => {
    let cancelled = false;
    async function initMap() {
      if (!mapContainerRef.current || leafletMapRef.current) return;
      const L = (await import("leaflet")).default;
      if (cancelled || !mapContainerRef.current) return;

      const map = L.map(mapContainerRef.current, {
        center: [13.081, 80.225],
        zoom: 13,
        zoomControl: false,
        attributionControl: true,
        scrollWheelZoom: false,
      });

      const tiles = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "&copy; OpenStreetMap contributors",
        maxZoom: 18,
      });
      tiles.on("tileerror", () => setTileError(true));
      tiles.addTo(map);

      const group = L.layerGroup().addTo(map);
      leafletMapRef.current = map;
      routeLayerRef.current = group;
      renderRouteLayers(L, map, group, selectedOrigin, targetBranch.id);
    }
    initMap();
    return () => {
      cancelled = true;
      if (leafletMapRef.current) {
        leafletMapRef.current.remove();
        leafletMapRef.current = null;
        routeLayerRef.current = null;
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    let active = true;
    async function update() {
      if (!leafletMapRef.current || !routeLayerRef.current) return;
      const L = (await import("leaflet")).default;
      if (!active || !leafletMapRef.current || !routeLayerRef.current) return;
      renderRouteLayers(L, leafletMapRef.current, routeLayerRef.current, selectedOrigin, targetBranch.id);
    }
    update();
    return () => {
      active = false;
    };
  }, [selectedOrigin, targetBranch.id]);

  return (
    <div
      id="scene-4"
      className="step"
      data-x="3750"
      data-y="1450"
      data-z="0"
      data-rotate-x="20"
      data-rotate-z="-3"
      data-scale="1"
    >
      <div className="flex h-full w-full flex-col justify-between gap-4 py-3">
        <div className="flex items-end justify-between gap-4">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3.5 py-1 text-xs font-bold uppercase tracking-widest text-blue-700">
              <MapPin className="h-3.5 w-3.5" />
              04 · Smart Geo-Routing (Illustrative Demo Pins)
            </div>
            <h2 className="mt-2 text-4xl font-extrabold tracking-tight text-slate-900">
              Nearest branch. <span className="text-[#2563EB]">Lightest consultant.</span>
            </h2>
          </div>

          <div className="flex gap-2">
            {ILLUSTRATIVE_CUSTOMER_LOCATIONS.map((preset) => {
              const active = preset.id === selectedOrigin.id;
              return (
                <button
                  key={preset.id}
                  type="button"
                  onClick={() => setSelectedOrigin(preset)}
                  className={`rounded-full px-4 py-2 text-xs font-bold transition ${
                    active
                      ? "bg-[#2563EB] text-white shadow-md shadow-blue-600/25"
                      : "border border-slate-200 bg-white text-slate-700 hover:border-blue-300"
                  }`}
                >
                  {preset.area.split(" ")[0]}
                </button>
              );
            })}
          </div>
        </div>

        {/* Light Daylight Map Container */}
        <div className="pitch-map relative flex-1 overflow-hidden rounded-[2rem] border border-slate-200 bg-[#EEF4FA] shadow-[0_24px_60px_-15px_rgba(15,23,42,0.12)]">
          {tileError && (
            <svg
              aria-hidden="true"
              className="pointer-events-none absolute inset-0 h-full w-full opacity-75"
              viewBox="0 0 1100 500"
              preserveAspectRatio="none"
            >
              <defs>
                <pattern id="chennai-topo-light" width="44" height="44" patternUnits="userSpaceOnUse">
                  <path d="M 44 0 L 0 0 0 44" fill="none" stroke="rgba(37,99,235,0.08)" strokeWidth="1" />
                </pattern>
              </defs>
              <rect width="1100" height="500" fill="url(#chennai-topo-light)" />
              <path d="M0 280 Q 350 230 680 270 T 1100 240" fill="none" stroke="rgba(56,189,248,0.35)" strokeWidth="18" />
              <path d="M80 140 L 1020 185 M 290 30 L 330 460 M 700 40 L 735 460" stroke="rgba(148,163,184,0.38)" strokeWidth="2.5" strokeDasharray="7 7" />
              <text x="230" y="105" fill="#475569" fontSize="13" fontWeight="700">ANNA NAGAR</text>
              <text x="690" y="120" fill="#475569" fontSize="13" fontWeight="700">KILPAUK</text>
            </svg>
          )}

          <div ref={mapContainerRef} className="h-full w-full" style={{ background: "transparent" }} />

          <div className="pointer-events-none absolute bottom-4 left-5 right-5 z-[400] flex items-center justify-between gap-4">
            <div className="pointer-events-auto flex items-center gap-4 rounded-2xl border border-slate-200 bg-white/95 px-5 py-3 shadow-lg backdrop-blur-xl">
              <div className="h-3 w-3 rounded-full bg-emerald-500 shadow-[0_0_12px_rgba(16,185,129,0.6)]" />
              <div className="text-xs text-slate-700">
                <span className="text-slate-500">Matched: </span>
                <strong className="text-slate-900">{targetBranch.name}</strong>
                <span className="mx-2 text-slate-300">→</span>
                <strong className="text-[#2563EB]">
                  {assignedConsultant.name} ({assignedConsultant.activeLeads} active leads)
                </strong>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
