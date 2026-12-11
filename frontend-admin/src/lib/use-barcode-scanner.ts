"use client";

import { useEffect, useRef } from "react";

/**
 * <50ms HID Keyboard-Wedge QR / Barcode Scanner Hook (INT-05, Counter & Gate Boarding).
 * Detects rapid consecutive keystrokes terminated by Enter without stealing normal typing.
 */
export function useBarcodeScanner(onScan: (code: string) => void, enabled = true) {
  const bufferRef = useRef<string>("");
  const lastKeyTimeRef = useRef<number>(0);
  const callbackRef = useRef(onScan);
  callbackRef.current = onScan;

  useEffect(() => {
    if (!enabled) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isInput =
        target &&
        (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable) &&
        !target.dataset.scannerAllow;

      const now = performance.now();
      const delta = now - lastKeyTimeRef.current;
      lastKeyTimeRef.current = now;

      if (e.key === "Enter") {
        if (bufferRef.current.length >= 5 && delta < 80) {
          e.preventDefault();
          const scanned = bufferRef.current;
          bufferRef.current = "";
          callbackRef.current(scanned);
          return;
        }
        bufferRef.current = "";
        return;
      }

      if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
        if (delta > 55) {
          bufferRef.current = e.key;
        } else {
          bufferRef.current += e.key;
        }
        if (isInput && bufferRef.current.length > 8 && delta < 35) {
          // Rapid HID burst detected
        }
      }
    };

    window.addEventListener("keydown", handleKeyDown, true);
    return () => window.removeEventListener("keydown", handleKeyDown, true);
  }, [enabled]);
}
