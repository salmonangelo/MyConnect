"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { PitchChrome } from "@/components/pitch/PitchChrome";
import { PITCH_SCENES } from "@/components/pitch/pitch-data";
import {
  Slide01Hook,
  Slide02Crew,
  Slide03Problem,
  Slide04HowBig,
  Slide05StoryForm,
} from "@/components/pitch/SlidesPart1";
import {
  Slide06StoryPeakInterest,
  Slide07StoryInformedCaller,
  Slide08OverallStructure,
  Slide09Novelty,
  Slide10BeyondGyms,
} from "@/components/pitch/SlidesPart2";
import {
  Slide11DataProtection,
  Slide12DeploymentCost,
  Slide13BusinessModel,
  Slide14PilotTransition,
  Slide15Close,
} from "@/components/pitch/SlidesPart3";

interface ImpressInstance {
  init: () => void;
  tear: () => void;
  next: () => void;
  prev: () => void;
  goto: (step: string | number | HTMLElement, duration?: number) => void;
}

declare global {
  interface Window {
    impress?: (rootId?: string) => ImpressInstance;
  }
}

export default function PitchPage() {
  const apiRef = useRef<ImpressInstance | null>(null);
  const wheelLockRef = useRef<number>(0);

  const [impressReady, setImpressReady] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const [isPresentationMode, setIsPresentationMode] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(false);
  const [isAutoPlaying, setIsAutoPlaying] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    if (mq.matches) setReducedMotion(true);
    const handler = (e: MediaQueryListEvent) => setReducedMotion(e.matches);
    mq.addEventListener("change", handler);
    return () => mq.removeEventListener("change", handler);
  }, []);

  useEffect(() => {
    const id = window.setInterval(() => setElapsedSeconds((s) => s + 1), 1000);
    return () => window.clearInterval(id);
  }, []);

  const initImpress = useCallback(() => {
    if (typeof window === "undefined" || typeof window.impress !== "function" || apiRef.current) {
      return;
    }
    const root = document.getElementById("impress");
    if (!root) return;
    try {
      const api = window.impress("impress");
      api.init();
      apiRef.current = api;
      setImpressReady(true);
    } catch {
      // ignore if already initialized
    }
  }, []);

  useEffect(() => {
    if (typeof window !== "undefined") {
      if (typeof window.impress === "function") {
        initImpress();
      } else {
        const existing = document.querySelector<HTMLScriptElement>(
          'script[data-pitch-impress="true"]'
        );
        if (!existing) {
          const s = document.createElement("script");
          s.src = "/pitch/vendor/impress.min.js";
          s.async = true;
          s.dataset.pitchImpress = "true";
          s.onload = () => initImpress();
          document.body.appendChild(s);
        }
      }
    }
    const root = document.getElementById("impress");
    const onStepEnter = (event: Event) => {
      const target = event.target as HTMLElement | null;
      if (!target?.id) return;
      const idx = PITCH_SCENES.findIndex((s) => s.id === target.id);
      if (idx !== -1) setActiveIndex(idx);
    };
    root?.addEventListener("impress:stepenter", onStepEnter);

    return () => {
      root?.removeEventListener("impress:stepenter", onStepEnter);
      try {
        apiRef.current?.tear();
      } catch {
        // ignore tear errors on fast navigation
      }
      apiRef.current = null;
      document.body.classList.remove("impress-enabled", "impress-supported", "impress-not-supported");
      document.body.style.overflow = "";
      document.body.style.height = "";
    };
  }, [initImpress]);

  const goToScene = useCallback(
    (index: number) => {
      const clamped = Math.max(0, Math.min(PITCH_SCENES.length - 1, index));
      const sceneId = PITCH_SCENES[clamped].id;
      const dur = reducedMotion ? 150 : 850;
      if (apiRef.current) {
        apiRef.current.goto(sceneId, dur);
      }
      setActiveIndex(clamped);
    },
    [reducedMotion]
  );

  // Scroll wheel & trackpad spatial camera flight (with clean debounce)
  useEffect(() => {
    const onWheel = (e: WheelEvent) => {
      // Allow zooming or scrolling inside Leaflet map unless modifier held
      const el = e.target as HTMLElement | null;
      if (el?.closest(".pitch-map") && e.ctrlKey) return;

      if (Math.abs(e.deltaY) < 12 && Math.abs(e.deltaX) < 12) return;
      const now = Date.now();
      if (now - wheelLockRef.current < 750) return;
      wheelLockRef.current = now;

      if (e.deltaY > 0 || e.deltaX > 0) {
        goToScene(activeIndex + 1);
      } else {
        goToScene(activeIndex - 1);
      }
    };
    window.addEventListener("wheel", onWheel, { passive: true });
    return () => window.removeEventListener("wheel", onWheel);
  }, [activeIndex, goToScene]);

  // Sync presentation state when user exits fullscreen via Esc
  useEffect(() => {
    const onFsChange = () => {
      if (!document.fullscreenElement) {
        setIsPresentationMode(false);
      }
    };
    document.addEventListener("fullscreenchange", onFsChange);
    return () => document.removeEventListener("fullscreenchange", onFsChange);
  }, []);

  // Keyboard navigation + fullscreen
  const togglePresentationMode = useCallback(async () => {
    try {
      if (!document.fullscreenElement) {
        await document.documentElement.requestFullscreen();
        setIsPresentationMode(true);
      } else {
        await document.exitFullscreen();
        setIsPresentationMode(false);
      }
    } catch {
      setIsPresentationMode((p) => !p);
    }
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.key === "ArrowDown") {
        e.preventDefault();
        goToScene(activeIndex + 1);
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        goToScene(activeIndex - 1);
      } else if (e.key === "f" || e.key === "F") {
        togglePresentationMode();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeIndex, goToScene, togglePresentationMode]);

  // Auto-Cinema Film Mode
  useEffect(() => {
    if (!isAutoPlaying) return;
    const id = window.setInterval(() => {
      setActiveIndex((prev) => {
        const next = prev + 1;
        if (next >= PITCH_SCENES.length) {
          setIsAutoPlaying(false);
          return prev;
        }
        apiRef.current?.goto(PITCH_SCENES[next].id, reducedMotion ? 150 : 1200);
        return next;
      });
    }, 6000);
    return () => window.clearInterval(id);
  }, [isAutoPlaying, reducedMotion]);

  return (
    <div
      className={`relative h-[100dvh] w-screen overflow-hidden bg-[#F8FAFC] text-[#0F172A] ${
        reducedMotion ? "pitch-reduced-motion" : ""
      }`}
    >
      {/* Airy Editorial Pastel Blobs & Fine Dot Grid */}
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-0 overflow-hidden">
        <div className="anim-blob absolute -left-32 -top-24 h-[520px] w-[520px] rounded-full bg-blue-400/15 blur-[130px]" />
        <div className="anim-blob absolute right-[-8%] top-[24%] h-[460px] w-[460px] rounded-full bg-emerald-400/14 blur-[130px]" />
        <div className="anim-blob absolute bottom-[-10%] left-[25%] h-[480px] w-[480px] rounded-full bg-sky-300/16 blur-[130px]" />
        <div
          className="absolute inset-0 opacity-45"
          style={{
            backgroundImage: "radial-gradient(rgba(37,99,235,0.16) 1px, transparent 1px)",
            backgroundSize: "30px 30px",
          }}
        />
      </div>

      <PitchChrome
        activeIndex={activeIndex}
        onSelectScene={goToScene}
        isPresentationMode={isPresentationMode}
        onTogglePresentationMode={togglePresentationMode}
        reducedMotion={reducedMotion}
        onToggleReducedMotion={() => setReducedMotion((v) => !v)}
        isAutoPlaying={isAutoPlaying}
        onToggleAutoPlay={() => setIsAutoPlaying((v) => !v)}
        elapsedSeconds={elapsedSeconds}
      />

      {/* Fallback indicator only before impress.js mounts */}
      {!impressReady && (
        <div className="fixed left-1/2 top-20 z-40 -translate-x-1/2 rounded-full border border-slate-200 bg-white px-4 py-1 text-xs font-medium text-slate-600 shadow-sm">
          Initializing 3D spatial stage...
        </div>
      )}

      {/* True impress.js 3D Spatial Camera Stage */}
      <div
        className="h-full w-full transition-transform duration-500 ease-out"
        style={{ transform: isPresentationMode ? "scale(1.12)" : "scale(1)" }}
      >
        <div
          id="impress"
          data-transition-duration={reducedMotion ? "150" : "850"}
          data-width="1420"
          data-height="880"
          data-max-scale="2"
          data-min-scale="0.35"
          data-perspective="1200"
        >
        <Slide01Hook />
        <Slide02Crew />
        <Slide03Problem />
        <Slide04HowBig />
        <Slide05StoryForm />
        <Slide06StoryPeakInterest />
        <Slide07StoryInformedCaller />
        <Slide08OverallStructure />
        <Slide09Novelty />
        <Slide10BeyondGyms />
        <Slide11DataProtection />
        <Slide12DeploymentCost />
        <Slide13BusinessModel />
        <Slide14PilotTransition />
        <Slide15Close />
        </div>
      </div>
    </div>
  );
}
