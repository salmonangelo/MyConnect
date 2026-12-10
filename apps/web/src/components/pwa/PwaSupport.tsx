"use client";

import React, { useEffect, useState } from "react";
import { Download, WifiOff } from "lucide-react";
import { Button } from "@/components/ui/button";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

export function PwaSupport() {
  const [online, setOnline] = useState(true);
  const [installEvent, setInstallEvent] = useState<BeforeInstallPromptEvent | null>(null);

  useEffect(() => {
    setOnline(navigator.onLine);
    const onOnline = () => setOnline(true);
    const onOffline = () => setOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);

    const onInstallPrompt = (e: Event) => {
      e.preventDefault();
      setInstallEvent(e as BeforeInstallPromptEvent);
    };
    window.addEventListener("beforeinstallprompt", onInstallPrompt);

    if ("caches" in window) {
      caches.keys().then((keys) => {
        keys
          .filter((k) => k !== "myconnect-shell-v2")
          .forEach((k) => {
            caches.delete(k).catch(() => {});
          });
      }).catch(() => {});
    }

    if ("serviceWorker" in navigator) {
      navigator.serviceWorker
        .register("/sw.js")
        .then((reg) => reg.update().catch(() => {}))
        .catch(() => {
          // Ignore SW registration failures in unsupported test environments
        });
    }

    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
      window.removeEventListener("beforeinstallprompt", onInstallPrompt);
    };
  }, []);

  const handleInstall = async () => {
    if (!installEvent) return;
    await installEvent.prompt();
    await installEvent.userChoice;
    setInstallEvent(null);
  };

  return (
    <>
      {!online && (
        <div className="flex items-center justify-center gap-2 bg-red-600 px-4 py-1.5 text-xs font-medium text-white">
          <WifiOff className="h-3.5 w-3.5" />
          <span>Offline mode — live calling and CRM updates require an active network connection.</span>
        </div>
      )}
      {installEvent && (
        <div className="fixed bottom-20 right-4 z-40 md:bottom-5">
          <Button size="sm" variant="default" onClick={handleInstall} className="shadow-md">
            <Download className="h-3.5 w-3.5" />
            Install App
          </Button>
        </div>
      )}
    </>
  );
}
