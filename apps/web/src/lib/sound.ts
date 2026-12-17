"use client";

const SOUND_STORAGE_KEY = "ui_sound_enabled";
const MASTER_GAIN = 0.07;

let sharedCtx: AudioContext | null = null;

function getAudioContext(): AudioContext | null {
  if (typeof window === "undefined") return null;
  try {
    if (!sharedCtx) {
      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (!AudioCtx) return null;
      sharedCtx = new AudioCtx();
    }
    if (sharedCtx.state === "suspended") {
      sharedCtx.resume().catch(() => {});
    }
    return sharedCtx;
  } catch {
    return null;
  }
}

export function isSoundEnabled(): boolean {
  if (typeof window === "undefined") return true;
  try {
    const raw = window.localStorage.getItem(SOUND_STORAGE_KEY);
    if (raw === null) return true;
    return raw !== "false";
  } catch {
    return true;
  }
}

export function setSoundEnabled(enabled: boolean): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(SOUND_STORAGE_KEY, enabled ? "true" : "false");
  } catch {
    // Ignore storage errors (private mode / quota)
  }
}

function playTone(
  startFreq: number,
  endFreq: number,
  durationSec: number,
  options?: {
    type?: OscillatorType;
    delaySec?: number;
    gainPeak?: number;
  }
): void {
  if (!isSoundEnabled()) return;
  const ctx = getAudioContext();
  if (!ctx) return;

  try {
    const delay = options?.delaySec ?? 0;
    const peak = options?.gainPeak ?? MASTER_GAIN;
    const now = ctx.currentTime + delay;

    const osc = ctx.createOscillator();
    const gain = ctx.createGain();

    osc.type = options?.type ?? "sine";
    osc.frequency.setValueAtTime(startFreq, now);
    if (endFreq !== startFreq) {
      osc.frequency.exponentialRampToValueAtTime(Math.max(40, endFreq), now + durationSec);
    }

    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.linearRampToValueAtTime(peak, now + 0.008);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + durationSec);

    osc.connect(gain);
    gain.connect(ctx.destination);

    osc.start(now);
    osc.stop(now + durationSec + 0.01);
  } catch {
    // Fail silently if Web Audio API rejects playback
  }
}

export function playClick(): void {
  playTone(820, 680, 0.05, { type: "sine", gainPeak: 0.06 });
}

export function playNav(): void {
  playTone(680, 560, 0.06, { type: "sine", gainPeak: 0.055 });
}

export function playTab(): void {
  playTone(600, 740, 0.07, { type: "triangle", gainPeak: 0.06 });
}

export function playSuccess(): void {
  playTone(587, 587, 0.09, { type: "sine", delaySec: 0, gainPeak: 0.065 });
  playTone(880, 920, 0.14, { type: "sine", delaySec: 0.075, gainPeak: 0.07 });
}

export function playError(): void {
  playTone(460, 420, 0.095, { type: "triangle", delaySec: 0, gainPeak: 0.065 });
  playTone(390, 350, 0.12, { type: "triangle", delaySec: 0.09, gainPeak: 0.06 });
}

export function playIncoming(): void {
  playTone(660, 660, 0.09, { type: "sine", delaySec: 0, gainPeak: 0.075 });
  playTone(784, 784, 0.11, { type: "sine", delaySec: 0.11, gainPeak: 0.075 });
}

export function playRingOut(): void {
  playTone(520, 560, 0.08, { type: "sine", delaySec: 0, gainPeak: 0.06 });
  playTone(560, 600, 0.1, { type: "sine", delaySec: 0.095, gainPeak: 0.06 });
}
