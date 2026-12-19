"use client";

import React, { useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { Input } from "@/components/ui";

const KEEP_UPPERCASE = new Set(["KHQR"]);

/** "CHANGE_OF_PLANS" → "Change of plans". Short codes such as USD, SMS or VIP stay as they are. */
export function readableCode(text: string): string {
  const clean = text.replace(/_/g, " ").trim();
  if (clean.length <= 3 || KEEP_UPPERCASE.has(clean)) return clean;
  const isCode = /^[A-Z][A-Z0-9 ]*$/.test(clean) && !/\d/.test(clean);
  const base = isCode ? clean.toLowerCase() : clean;
  return base.charAt(0).toUpperCase() + base.slice(1);
}

const chipClass = (active: boolean) =>
  `khmer-safe min-h-[38px] rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-primary/30 disabled:opacity-50 ${
    active
      ? "border-primary bg-accent text-primary"
      : "border-border bg-card text-foreground hover:border-primary/40 hover:bg-card-hover"
  }`;

/** One-tap choice. With allowOther, anything not listed can still be typed. */
export function ChoiceInput({
  value,
  onChange,
  options,
  allowOther = false,
  placeholder,
  label,
}: {
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
  allowOther?: boolean;
  placeholder?: string;
  label?: string;
}) {
  const { tr } = useAuth();
  const listed = options.some((o) => o.value === value);
  const [typing, setTyping] = useState(false);
  const showInput = allowOther && (typing || (Boolean(value) && !listed));

  return (
    <div className="space-y-2">
      <div role="radiogroup" aria-label={label ? tr(label) : undefined} className="flex flex-wrap gap-2">
        {options.map((o) => {
          const active = !showInput && o.value === value;
          return (
            <button
              key={o.value}
              type="button"
              role="radio"
              aria-checked={active}
              onClick={() => {
                setTyping(false);
                onChange(o.value);
              }}
              className={chipClass(active)}
            >
              {tr(o.label)}
            </button>
          );
        })}
        {allowOther && (
          <button
            type="button"
            role="radio"
            aria-checked={showInput}
            onClick={() => {
              setTyping(true);
              if (listed) onChange("");
            }}
            className={chipClass(showInput)}
          >
            {tr("Other...")}
          </button>
        )}
      </div>
      {showInput && (
        <Input autoFocus={typing} value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} />
      )}
    </div>
  );
}
