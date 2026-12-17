"use client";

import { useEffect } from "react";
import { isSoundEnabled, playClick, playNav, playTab } from "@/lib/sound";

export const INTERACTIVE_SOUND_SELECTOR = [
  "button",
  "a[href]",
  '[role="button"]',
  '[role="tab"]',
  '[role="menuitem"]',
  '[role="option"]',
  '[data-sound="click"]',
].join(", ");

const FORM_FIELD_SELECTOR = "input, textarea, select";

function isElementDisabled(el: Element): boolean {
  if (el.hasAttribute("disabled")) return true;
  if (el.getAttribute("aria-disabled") === "true") return true;
  if (el instanceof HTMLButtonElement && el.disabled) return true;
  return Boolean(el.closest('[disabled], [aria-disabled="true"]'));
}

export function SoundProvider() {
  useEffect(() => {
    const handleClick = (event: MouseEvent) => {
      if (event.button !== 0) return;
      if (!isSoundEnabled()) return;
      if (!(event.target instanceof Element)) return;

      // Never trigger sound on form fields or modal backdrop dismissals
      if (event.target.closest(FORM_FIELD_SELECTOR)) return;
      if (event.target.hasAttribute("data-modal-backdrop")) return;

      const interactive = event.target.closest(INTERACTIVE_SOUND_SELECTOR);
      if (!interactive) return;
      if (isElementDisabled(interactive)) return;

      const soundOverride = interactive.getAttribute("data-sound");
      if (soundOverride === "none" || soundOverride === "ringout") return;

      if (soundOverride === "tab" || interactive.getAttribute("role") === "tab") {
        playTab();
        return;
      }

      if (
        soundOverride === "nav" ||
        (interactive.tagName === "A" && soundOverride !== "click")
      ) {
        playNav();
        return;
      }

      playClick();
    };

    document.addEventListener("click", handleClick);
    return () => document.removeEventListener("click", handleClick);
  }, []);

  return null;
}
