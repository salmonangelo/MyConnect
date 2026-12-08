"use client";

import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { API_BASE_URL, apiFetch } from "@/lib/api-client";

export interface ScopedRealtimeEvent {
  event_id?: string;
  event_type: string;
  timestamp?: string;
  payload?: Record<string, unknown>;
}

export function useScopedEvents(enabled: boolean, onEvent?: (ev: ScopedRealtimeEvent) => void) {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<"connected" | "reconnecting" | "polling">("polling");
  const [lastEvent, setLastEvent] = useState<ScopedRealtimeEvent | null>(null);
  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;

  useEffect(() => {
    if (!enabled) return;
    let active = true;
    let ws: WebSocket | null = null;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    let retryCount = 0;

    async function connect() {
      if (!active) return;
      try {
        const { ticket } = await apiFetch<{ ticket: string; expires_in: number }>(
          "/auth/ws-ticket",
          { method: "POST" }
        );
        if (!active) return;

        const derivedWs = API_BASE_URL.replace(/^http/, "ws").replace(/\/$/, "") + "/ws/events";
        const baseWs = process.env.NEXT_PUBLIC_WS_URL || derivedWs;
        ws = new WebSocket(`${baseWs}?ticket=${encodeURIComponent(ticket)}`);

        ws.onopen = () => {
          retryCount = 0;
          setStatus("connected");
        };

        ws.onmessage = (msg) => {
          try {
            const ev = JSON.parse(msg.data) as ScopedRealtimeEvent;
            if (ev.event_type === "system.ping" || ev.event_type === "system.connected") {
              return;
            }
            setLastEvent(ev);
            onEventRef.current?.(ev);

            if (ev.event_type.startsWith("call.")) {
              queryClient.invalidateQueries({ queryKey: ["calls"] });
              queryClient.invalidateQueries({ queryKey: ["analytics"] });
            } else if (ev.event_type === "lead.assigned") {
              queryClient.invalidateQueries({ queryKey: ["leads"] });
            } else if (ev.event_type.startsWith("followup.") || ev.event_type === "notification.created") {
              queryClient.invalidateQueries({ queryKey: ["followups"] });
              queryClient.invalidateQueries({ queryKey: ["notifications"] });
            }
          } catch {
            // Ignore malformed frame
          }
        };

        ws.onclose = () => {
          if (!active) return;
          setStatus("reconnecting");
          const delay = Math.min(15000, 1000 * 2 ** retryCount);
          retryCount += 1;
          retryTimer = setTimeout(connect, delay);
        };

        ws.onerror = () => {
          setStatus("polling");
          ws?.close();
        };
      } catch {
        if (!active) return;
        setStatus("polling");
        retryTimer = setTimeout(connect, 5000);
      }
    }

    connect();

    return () => {
      active = false;
      if (retryTimer) clearTimeout(retryTimer);
      ws?.close();
    };
  }, [enabled, queryClient]);

  return { status, lastEvent };
}
