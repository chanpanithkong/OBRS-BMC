"use client";

import React, { useEffect, useId, useRef, useState } from "react";
import { Check, ChevronDown } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { Tooltip } from "@/components/ui";
import type { Locale } from "@/lib/i18n";

const LOCALE_FLAGS: { code: Locale; label: string }[] = [
  { code: "en", label: "English" },
  { code: "km", label: "ភាសាខ្មែរ" },
  { code: "zh", label: "中文" },
];

export function CountryFlagSvg({ locale, className = "h-4 w-6" }: { locale: Locale; className?: string }) {
  const clipId = useId();

  if (locale === "en") {
    return (
      <svg
        viewBox="0 0 24 16"
        aria-hidden="true"
        className={`${className} shrink-0 overflow-hidden rounded-[3px] ring-1 ring-black/15`}
      >
        <defs>
          <clipPath id={clipId}>
            <rect width="24" height="16" rx="2" />
          </clipPath>
        </defs>
        <g clipPath={`url(#${clipId})`}>
          <rect width="24" height="16" fill="#012169" />
          <path d="M0,0 L24,16 M24,0 L0,16" stroke="#FFFFFF" strokeWidth="3.2" />
          <path d="M0,0 L24,16 M24,0 L0,16" stroke="#C8102E" strokeWidth="1.6" />
          <path d="M12,0 V16 M0,8 H24" stroke="#FFFFFF" strokeWidth="5.2" />
          <path d="M12,0 V16 M0,8 H24" stroke="#C8102E" strokeWidth="3" />
        </g>
      </svg>
    );
  }

  if (locale === "km") {
    return (
      <svg
        viewBox="0 0 24 16"
        aria-hidden="true"
        className={`${className} shrink-0 overflow-hidden rounded-[3px] ring-1 ring-black/15`}
      >
        <rect width="24" height="4" y="0" fill="#032EA1" />
        <rect width="24" height="8" y="4" fill="#E00025" />
        <rect width="24" height="4" y="12" fill="#032EA1" />
        {/* Angkor Wat 3-tower silhouette */}
        <rect x="6.2" y="10.1" width="11.6" height="1.1" fill="#FFFFFF" />
        <rect x="7.2" y="9.1" width="9.6" height="1.05" fill="#FFFFFF" />
        <polygon points="10.6,9.1 12,4.9 13.4,9.1" fill="#FFFFFF" />
        <polygon points="7.9,9.1 9.05,6.1 10.2,9.1" fill="#FFFFFF" />
        <polygon points="13.8,9.1 14.95,6.1 16.1,9.1" fill="#FFFFFF" />
      </svg>
    );
  }

  return (
    <svg
      viewBox="0 0 24 16"
      aria-hidden="true"
      className={`${className} shrink-0 overflow-hidden rounded-[3px] ring-1 ring-black/15`}
    >
      <rect width="24" height="16" fill="#DE2910" />
      {/* Principal five-pointed gold star */}
      <polygon
        points="5.2,2.1 5.9,4.2 8.1,4.2 6.3,5.5 7.0,7.6 5.2,6.3 3.4,7.6 4.1,5.5 2.3,4.2 4.5,4.2"
        fill="#FFDE00"
      />
      {/* Four smaller gold stars in arc */}
      <polygon points="9.8,1.3 10.05,2.0 10.8,2.0 10.2,2.45 10.4,3.15 9.8,2.7 9.2,3.15 9.4,2.45 8.8,2.0 9.55,2.0" fill="#FFDE00" />
      <polygon points="11.5,3.0 11.75,3.7 12.5,3.7 11.9,4.15 12.1,4.85 11.5,4.4 10.9,4.85 11.1,4.15 10.5,3.7 11.25,3.7" fill="#FFDE00" />
      <polygon points="11.5,5.5 11.75,6.2 12.5,6.2 11.9,6.65 12.1,7.35 11.5,6.9 10.9,7.35 11.1,6.65 10.5,6.2 11.25,6.2" fill="#FFDE00" />
      <polygon points="9.8,7.2 10.05,7.9 10.8,7.9 10.2,8.35 10.4,9.05 9.8,8.6 9.2,9.05 9.4,8.35 8.8,7.9 9.55,7.9" fill="#FFDE00" />
    </svg>
  );
}

export function LanguageFlagSwitcher({ className = "" }: { className?: string }) {
  const { locale, setLocale, tr } = useAuth();
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const handlePointerDown = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  const currentItem = LOCALE_FLAGS.find((item) => item.code === locale) || LOCALE_FLAGS[0];

  return (
    <div ref={containerRef} className={`relative inline-flex shrink-0 ${className}`}>
      <Tooltip content={`${tr("Switch Language")} (${currentItem.label})`} side="bottom">
        <button
          type="button"
          onClick={() => setOpen((prev) => !prev)}
          aria-label={tr("Switch Language")}
          aria-haspopup="listbox"
          aria-expanded={open}
          className="inline-flex h-9 shrink-0 flex-nowrap items-center gap-1.5 rounded-full border border-border bg-card px-2.5 text-foreground shadow-2xs transition-colors hover:bg-muted"
        >
          <CountryFlagSvg locale={locale} className="h-4 w-6" />
          <ChevronDown
            className={`h-3.5 w-3.5 shrink-0 text-muted-fg transition-transform duration-150 ${open ? "rotate-180" : ""}`}
          />
        </button>
      </Tooltip>

      {open && (
        <div
          role="listbox"
          aria-label={tr("Switch Language")}
          className="absolute right-0 top-full z-50 mt-1.5 min-w-[78px] space-y-1 rounded-xl border border-border bg-card p-1.5 shadow-xl"
        >
          {LOCALE_FLAGS.map((item) => {
            const active = locale === item.code;
            return (
              <Tooltip key={item.code} content={item.label} side="left">
                <button
                  type="button"
                  role="option"
                  aria-selected={active}
                  aria-label={item.label}
                  onClick={() => {
                    setLocale(item.code);
                    setOpen(false);
                  }}
                  className={`flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 transition-colors ${
                    active
                      ? "bg-[#EA580C]/12 text-[#EA580C]"
                      : "text-muted-fg hover:bg-muted hover:text-foreground"
                  }`}
                >
                  <CountryFlagSvg locale={item.code} className="h-4 w-6" />
                  {active ? (
                    <Check className="h-3.5 w-3.5 shrink-0 text-[#EA580C]" />
                  ) : (
                    <span className="h-3.5 w-3.5 shrink-0" />
                  )}
                </button>
              </Tooltip>
            );
          })}
        </div>
      )}
    </div>
  );
}
