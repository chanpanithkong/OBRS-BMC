"use client";

import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Inbox,
  Search,
  X,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";

export function useDismissPopover(open: boolean, onClose: () => void, refs: React.RefObject<HTMLElement | null>[]) {
  useEffect(() => {
    if (!open) return;
    const onMouseDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (refs.some((r) => r.current && r.current.contains(target))) return;
      onClose();
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        onClose();
      }
    };
    document.addEventListener("mousedown", onMouseDown);
    document.addEventListener("keydown", onKeyDown, true);
    return () => {
      document.removeEventListener("mousedown", onMouseDown);
      document.removeEventListener("keydown", onKeyDown, true);
    };
  }, [open, onClose, refs]);
}

/* ─── GMS Portal Tooltip ─── */
export type TooltipSide = "top" | "bottom" | "left" | "right";

export function Tooltip({
  content,
  text,
  side = "top",
  delay = 140,
  className = "",
  children,
}: {
  content?: React.ReactNode;
  text?: string;
  side?: TooltipSide;
  delay?: number;
  className?: string;
  children: React.ReactElement;
}) {
  const { tr } = useAuth();
  const resolvedContent = content ?? (text ? tr(text) : undefined);
  const [open, setOpen] = useState(false);
  const [coords, setCoords] = useState<{ top: number; left: number; visible: boolean }>({
    top: 0,
    left: 0,
    visible: false,
  });
  const targetRef = useRef<HTMLElement | null>(null);
  const tipRef = useRef<HTMLDivElement | null>(null);
  const timerRef = useRef<number | null>(null);

  const clearTimer = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const hide = useCallback(() => {
    clearTimer();
    setOpen(false);
    setCoords((prev) => (prev.visible ? { ...prev, visible: false } : prev));
  }, [clearTimer]);

  const showSoon = useCallback(
    (el: HTMLElement) => {
      targetRef.current = el;
      clearTimer();
      timerRef.current = window.setTimeout(() => {
        setOpen(true);
      }, delay);
    },
    [clearTimer, delay]
  );

  useEffect(() => clearTimer, [clearTimer]);

  useEffect(() => {
    if (!open) return;
    const onScrollOrResize = () => hide();
    window.addEventListener("scroll", onScrollOrResize, true);
    window.addEventListener("resize", onScrollOrResize);
    return () => {
      window.removeEventListener("scroll", onScrollOrResize, true);
      window.removeEventListener("resize", onScrollOrResize);
    };
  }, [open, hide]);

  useLayoutEffect(() => {
    if (!open || !targetRef.current || !tipRef.current) return;
    const rect = targetRef.current.getBoundingClientRect();
    const tipRect = tipRef.current.getBoundingClientRect();
    const gap = 8;
    const pad = 8;

    let placement = side;
    if (side === "top" && rect.top < tipRect.height + gap + pad) placement = "bottom";
    else if (side === "bottom" && window.innerHeight - rect.bottom < tipRect.height + gap + pad) placement = "top";
    else if (side === "left" && rect.left < tipRect.width + gap + pad) placement = "right";
    else if (side === "right" && window.innerWidth - rect.right < tipRect.width + gap + pad) placement = "left";

    let top = 0;
    let left = 0;
    if (placement === "top" || placement === "bottom") {
      top = placement === "top" ? rect.top - tipRect.height - gap : rect.bottom + gap;
      left = rect.left + rect.width / 2 - tipRect.width / 2;
      left = Math.max(pad, Math.min(left, window.innerWidth - tipRect.width - pad));
      top = Math.max(pad, Math.min(top, window.innerHeight - tipRect.height - pad));
    } else {
      left = placement === "left" ? rect.left - tipRect.width - gap : rect.right + gap;
      top = rect.top + rect.height / 2 - tipRect.height / 2;
      top = Math.max(pad, Math.min(top, window.innerHeight - tipRect.height - pad));
      left = Math.max(pad, Math.min(left, window.innerWidth - tipRect.width - pad));
    }

    setCoords({ top, left, visible: true });
  }, [open, side, resolvedContent]);

  if (resolvedContent === undefined || resolvedContent === null || resolvedContent === "") {
    return children;
  }

  const childProps = (children.props ?? {}) as Record<string, unknown>;
  const isDisabled = Boolean(childProps.disabled);

  const handlers = {
    onMouseEnter: (e: React.MouseEvent<HTMLElement>) => {
      showSoon(e.currentTarget);
      if (typeof childProps.onMouseEnter === "function")
        (childProps.onMouseEnter as (ev: React.MouseEvent<HTMLElement>) => void)(e);
    },
    onMouseLeave: (e: React.MouseEvent<HTMLElement>) => {
      hide();
      if (typeof childProps.onMouseLeave === "function")
        (childProps.onMouseLeave as (ev: React.MouseEvent<HTMLElement>) => void)(e);
    },
    onFocus: (e: React.FocusEvent<HTMLElement>) => {
      targetRef.current = e.currentTarget;
      clearTimer();
      setOpen(true);
      if (typeof childProps.onFocus === "function")
        (childProps.onFocus as (ev: React.FocusEvent<HTMLElement>) => void)(e);
    },
    onBlur: (e: React.FocusEvent<HTMLElement>) => {
      hide();
      if (typeof childProps.onBlur === "function")
        (childProps.onBlur as (ev: React.FocusEvent<HTMLElement>) => void)(e);
    },
    onPointerDown: (e: React.PointerEvent<HTMLElement>) => {
      hide();
      if (typeof childProps.onPointerDown === "function")
        (childProps.onPointerDown as (ev: React.PointerEvent<HTMLElement>) => void)(e);
    },
  };

  const trigger = isDisabled ? (
    <span
      className={`inline-flex shrink-0 ${
        typeof childProps.className === "string" && childProps.className.includes("w-full") ? "w-full" : ""
      }`}
      onMouseEnter={(e) => showSoon(e.currentTarget)}
      onMouseLeave={hide}
      onPointerDown={hide}
    >
      {children}
    </span>
  ) : (
    React.cloneElement(children, handlers as Partial<unknown>)
  );

  const portal =
    open && typeof document !== "undefined"
      ? createPortal(
          <div
            ref={tipRef}
            role="tooltip"
            style={{ top: coords.top, left: coords.left }}
            className={`khmer-safe pointer-events-none fixed z-[100] max-w-xs rounded-lg border border-white/10 bg-slate-900 px-2.5 py-1.5 text-[11px] font-medium leading-snug text-white shadow-lg transition-opacity duration-100 dark:border-border dark:bg-card dark:text-foreground ${
              coords.visible ? "opacity-100" : "opacity-0"
            } ${className}`}
          >
            {resolvedContent}
          </div>,
          document.body
        )
      : null;

  return (
    <>
      {trigger}
      {portal}
    </>
  );
}

/* ─── PageHeader ─── */
export function PageHeader({
  icon,
  title,
  subtitle,
  action,
}: {
  icon?: React.ReactNode;
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
}) {
  const { tr } = useAuth();
  return (
    <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex min-w-0 items-center gap-3.5">
        {icon && (
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-primary/20 bg-accent text-primary shadow-sm">
            {icon}
          </div>
        )}
        <div className="min-w-0">
          <h1 className="khmer-safe break-words text-xl font-bold tracking-tight text-foreground sm:text-2xl">
            {tr(title)}
          </h1>
          {subtitle && (
            <p className="khmer-safe mt-0.5 text-sm text-muted-fg">{tr(subtitle)}</p>
          )}
        </div>
      </div>
      {action && <div className="flex shrink-0 flex-wrap items-center gap-2.5">{action}</div>}
    </div>
  );
}

/* ─── StatCard (GMS Interactive Gradient Card) ─── */
export function StatCard({
  label,
  value,
  subvalue,
  footer,
  icon,
  accent = "primary",
}: {
  label: string;
  value: React.ReactNode;
  subvalue?: React.ReactNode;
  footer?: React.ReactNode;
  icon?: React.ReactNode;
  accent?: "primary" | "success" | "warning" | "danger" | "info";
}) {
  const { tr } = useAuth();
  const toneMap: Record<string, string> = {
    primary: "bg-accent text-primary",
    success: "bg-success-soft text-success",
    warning: "bg-warning-soft text-warning",
    danger: "bg-danger-soft text-danger",
    info: "bg-info-soft text-info",
  };
  return (
    <div className="relative h-full overflow-hidden rounded-xl border border-border bg-gradient-to-b from-card to-muted/30 p-4 shadow-[0_1px_2px_0_rgb(0_0_0/0.04)] transition-all hover:-translate-y-px hover:border-primary/30 hover:shadow-md">
      <div className="flex items-start justify-between gap-3">
        <p className="khmer-safe text-[13px] font-medium text-muted-fg">{tr(label)}</p>
        {icon && (
          <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-lg ${toneMap[accent] || toneMap.primary}`}>
            {icon}
          </span>
        )}
      </div>
      <div className="mt-2 text-[1.65rem] font-semibold tracking-tight text-foreground tabular-nums">
        {value}
      </div>
      {subvalue && (
        <p className="khmer-safe mt-0.5 text-xs font-medium text-muted-fg tabular-nums">
          {typeof subvalue === "string" ? tr(subvalue) : subvalue}
        </p>
      )}
      {footer && (
        <div className="khmer-safe mt-2.5 border-t border-border/60 pt-2 text-xs text-muted-fg">
          {footer}
        </div>
      )}
    </div>
  );
}

/* ─── Section ─── */
export function Section({
  title,
  description,
  actions,
  flush = false,
  children,
  className = "",
}: {
  title?: string;
  description?: string;
  actions?: React.ReactNode;
  flush?: boolean;
  children: React.ReactNode;
  className?: string;
}) {
  const { tr } = useAuth();
  return (
    <section className={`overflow-hidden rounded-xl border border-border bg-card shadow-sm ${className}`}>
      {(title || description || actions) && (
        <div className="flex flex-col gap-2 border-b border-border px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            {title && <h2 className="khmer-safe text-[15px] font-semibold text-foreground">{tr(title)}</h2>}
            {description && <p className="khmer-safe mt-0.5 text-xs text-muted-fg">{tr(description)}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className={flush ? "" : "p-5"}>{children}</div>
    </section>
  );
}

/* ─── Badge ─── */
export type BadgeTone = "neutral" | "primary" | "success" | "warning" | "danger" | "info";

export function statusToTone(status: string): BadgeTone {
  const s = (status || "").toLowerCase();
  if (
    ["published", "confirmed", "completed", "captured", "paid", "issued", "boarded", "resolved", "committed", "accepted", "sent", "active", "healthy", "true", "balanced"].includes(s)
  )
    return "success";
  if (
    ["pending", "held", "proposed", "secured", "requested", "counted", "staged", "validated", "queued", "investigating", "frozen", "open"].includes(s)
  )
    return "warning";
  if (
    ["cancelled", "expired", "failed", "rejected", "void", "aborted", "revoked", "disabled", "false", "wrong_trip", "wrong_stop"].includes(s)
  )
    return "danger";
  if (["boarding", "departed", "approved", "submitted", "superseded", "released"].includes(s))
    return "info";
  return "neutral";
}

export function Badge({
  children,
  tone = "neutral",
  dot = false,
  className = "",
}: {
  children: React.ReactNode;
  tone?: BadgeTone;
  dot?: boolean;
  className?: string;
}) {
  const { tr } = useAuth();
  const classes: Record<BadgeTone, string> = {
    neutral: "border-border bg-muted text-muted-fg",
    primary: "border-primary/25 bg-accent text-primary",
    success: "border-success/25 bg-success-soft text-success",
    warning: "border-warning/30 bg-warning-soft text-warning",
    danger: "border-danger/25 bg-danger-soft text-danger",
    info: "border-info/25 bg-info-soft text-info",
  };
  const dotColor: Record<BadgeTone, string> = {
    neutral: "bg-muted-fg",
    primary: "bg-primary",
    success: "bg-success",
    warning: "bg-warning",
    danger: "bg-danger",
    info: "bg-info",
  };
  const content = typeof children === "string" ? tr(children) : children;
  return (
    <span
      className={`khmer-safe inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-1 text-xs font-medium ${classes[tone]} ${className}`}
    >
      {dot && <span className={`h-1.5 w-1.5 rounded-full ${dotColor[tone]}`} />}
      {content}
    </span>
  );
}

/* ─── Button ─── */
export function Button({
  children,
  variant = "primary",
  size = "md",
  className = "",
  tooltip,
  tooltipSide = "top",
  title,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "outline" | "danger" | "ghost";
  size?: "sm" | "md" | "lg";
  tooltip?: React.ReactNode;
  tooltipSide?: TooltipSide;
}) {
  const variants: Record<string, string> = {
    primary: "bg-primary text-primary-fg hover:opacity-90 border border-primary/20 shadow-sm",
    secondary: "bg-accent text-primary hover:opacity-90 border border-primary/20",
    outline: "bg-card text-foreground border border-border hover:bg-card-hover",
    danger: "bg-danger-soft text-danger border border-danger/25 hover:opacity-90",
    ghost: "text-muted-fg hover:bg-muted hover:text-foreground",
  };
  const sizes: Record<string, string> = {
    sm: "min-h-[34px] px-3 py-1.5 text-xs rounded-lg",
    md: "min-h-[42px] px-3.5 py-2 text-sm rounded-lg",
    lg: "min-h-[46px] px-5 py-2.5 text-sm rounded-xl",
  };
  const tipContent = tooltip ?? title;
  const resolvedAriaLabel = props["aria-label"] ?? (typeof tipContent === "string" ? tipContent : undefined);
  const btn = (
    <button
      type="button"
      aria-label={resolvedAriaLabel}
      className={`khmer-safe inline-flex items-center justify-center gap-2 whitespace-nowrap font-medium transition-all disabled:cursor-not-allowed disabled:opacity-50 ${variants[variant]} ${sizes[size]} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
  if (!tipContent) return btn;
  return (
    <Tooltip content={tipContent} side={tooltipSide}>
      {btn}
    </Tooltip>
  );
}

/* ─── FieldLabel & Input ─── */
export function FieldLabel({
  children,
  required,
}: {
  children: React.ReactNode;
  required?: boolean;
}) {
  const { tr } = useAuth();
  return (
    <label className="khmer-safe mb-1.5 block text-xs font-semibold text-foreground">
      {typeof children === "string" ? tr(children) : children}
      {required && <span className="ml-1 text-danger">*</span>}
    </label>
  );
}

export const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement>
>(function Input({ placeholder, className = "", ...props }, ref) {
  const { tr } = useAuth();
  return (
    <input
      ref={ref}
      placeholder={placeholder ? tr(placeholder) : undefined}
      className={`khmer-safe min-h-[42px] w-full rounded-lg border border-border bg-card px-3 py-2 text-sm text-foreground placeholder:text-muted-fg focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/20 disabled:opacity-60 ${className}`}
      {...props}
    />
  );
});

/* ─── Custom Portal Select (Zero OS <select> Popups) ─── */
export interface SelectOption {
  value: string;
  label: string;
  group?: string;
  disabled?: boolean;
}

export function Select({
  value,
  onChange,
  options,
  placeholder = "Select...",
  searchable,
  compact = false,
  required = false,
  disabled = false,
  className = "",
}: {
  value: string;
  onChange: (value: string) => void;
  options: SelectOption[];
  placeholder?: string;
  searchable?: boolean;
  compact?: boolean;
  required?: boolean;
  disabled?: boolean;
  className?: string;
}) {
  const { tr } = useAuth();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [coords, setCoords] = useState<{ top: number; left: number; width: number; flipUp: boolean }>({
    top: 0,
    left: 0,
    width: 220,
    flipUp: false,
  });

  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);
  useDismissPopover(open, () => setOpen(false), [triggerRef, menuRef]);

  const showSearch = searchable ?? options.length >= 8;

  const selectedOption = useMemo(
    () => options.find((o) => o.value === value) || null,
    [options, value]
  );

  const filteredOptions = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return options;
    return options.filter(
      (o) =>
        o.label.toLowerCase().includes(q) ||
        tr(o.label).toLowerCase().includes(q) ||
        o.value.toLowerCase().includes(q)
    );
  }, [options, query, tr]);

  const openMenu = () => {
    if (disabled) return;
    if (triggerRef.current) {
      const rect = triggerRef.current.getBoundingClientRect();
      const spaceBelow = window.innerHeight - rect.bottom;
      const flipUp = spaceBelow < 240 && rect.top > 240;
      setCoords({
        top: flipUp ? rect.top - 6 : rect.bottom + 6,
        left: rect.left,
        width: Math.max(rect.width, compact ? 110 : 200),
        flipUp,
      });
    }
    setQuery("");
    setOpen((prev) => !prev);
  };

  useEffect(() => {
    if (!open) return;
    const onScrollOrResize = () => {
      if (!triggerRef.current) return;
      const rect = triggerRef.current.getBoundingClientRect();
      const spaceBelow = window.innerHeight - rect.bottom;
      const flipUp = spaceBelow < 240 && rect.top > 240;
      setCoords({
        top: flipUp ? rect.top - 6 : rect.bottom + 6,
        left: rect.left,
        width: Math.max(rect.width, compact ? 110 : 200),
        flipUp,
      });
    };
    window.addEventListener("resize", onScrollOrResize);
    window.addEventListener("scroll", onScrollOrResize, true);
    return () => {
      window.removeEventListener("resize", onScrollOrResize);
      window.removeEventListener("scroll", onScrollOrResize, true);
    };
  }, [open, compact]);

  return (
    <div className={`relative ${className}`}>
      <button
        ref={triggerRef}
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-required={required}
        disabled={disabled}
        onClick={openMenu}
        className={`khmer-safe flex w-full items-center justify-between gap-2 rounded-lg border border-border bg-card text-left text-foreground transition-colors hover:border-primary/40 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/20 disabled:opacity-50 ${
          compact ? "min-h-[34px] px-2.5 py-1 text-xs" : "min-h-[42px] px-3 py-2 text-sm"
        }`}
      >
        <span className={`truncate ${selectedOption ? "text-foreground" : "text-muted-fg"}`}>
          {selectedOption ? tr(selectedOption.label) : tr(placeholder)}
        </span>
        <ChevronDown className={`h-4 w-4 shrink-0 text-muted-fg transition-transform ${open ? "rotate-180" : ""}`} />
      </button>

      {open &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            ref={menuRef}
            role="listbox"
            style={{
              position: "fixed",
              left: Math.min(coords.left, window.innerWidth - coords.width - 12),
              top: coords.top,
              width: coords.width,
              transform: coords.flipUp ? "translateY(-100%)" : undefined,
            }}
            className="z-[130] overflow-hidden rounded-xl border border-border bg-card shadow-xl"
          >
            {showSearch && (
              <div className="border-b border-border p-2">
                <div className="relative">
                  <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-fg" />
                  <input
                    autoFocus
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder={tr("Search options...")}
                    className="khmer-safe w-full rounded-md border border-border bg-muted/50 py-1.5 pl-8 pr-2.5 text-xs text-foreground placeholder:text-muted-fg focus:border-primary focus:outline-none"
                  />
                </div>
              </div>
            )}
            <div className="max-h-60 overflow-y-auto p-1">
              {filteredOptions.length === 0 ? (
                <div className="khmer-safe px-3 py-2 text-xs text-muted-fg">{tr("No options found")}</div>
              ) : (
                filteredOptions.map((opt) => {
                  const active = opt.value === value;
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      role="option"
                      aria-selected={active}
                      disabled={opt.disabled}
                      onClick={() => {
                        onChange(opt.value);
                        setOpen(false);
                      }}
                      className={`khmer-safe flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs transition-colors ${
                        active
                          ? "bg-accent font-semibold text-primary"
                          : "text-foreground hover:bg-card-hover"
                      } disabled:opacity-40`}
                    >
                      <span className="truncate">{tr(opt.label)}</span>
                      {active && <Check className="h-3.5 w-3.5 shrink-0 text-primary" />}
                    </button>
                  );
                })
              )}
            </div>
          </div>,
          document.body
        )}
    </div>
  );
}

/* ─── Pill Toggle Switch ─── */
export function PillSwitch({
  checked,
  onChange,
  label,
  description,
  disabled = false,
}: {
  checked: boolean;
  onChange: (next: boolean) => void;
  label?: string;
  description?: string;
  disabled?: boolean;
}) {
  const { tr } = useAuth();
  return (
    <div className="flex items-center justify-between gap-3">
      {(label || description) && (
        <div>
          {label && <p className="khmer-safe text-sm font-medium text-foreground">{tr(label)}</p>}
          {description && <p className="khmer-safe text-xs text-muted-fg">{tr(description)}</p>}
        </div>
      )}
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full border transition-colors disabled:opacity-50 ${
          checked ? "border-primary bg-primary" : "border-border bg-muted"
        }`}
      >
        <span
          className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform ${
            checked ? "translate-x-5" : "translate-x-1"
          }`}
        />
      </button>
    </div>
  );
}

/* ─── Modal ─── */
export function Modal({
  open,
  onClose,
  title,
  subtitle,
  size = "md",
  footer,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  size?: "sm" | "md" | "lg" | "xl";
  footer?: React.ReactNode;
  children: React.ReactNode;
}) {
  const { tr } = useAuth();

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open || typeof document === "undefined") return null;

  const sizeMap: Record<string, string> = {
    sm: "max-w-md",
    md: "max-w-xl",
    lg: "max-w-3xl",
    xl: "max-w-5xl",
  };

  return createPortal(
    <div className="fixed inset-0 z-[110] flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs">
      <div
        className={`flex max-h-[90vh] w-full flex-col overflow-hidden rounded-2xl border border-border bg-card shadow-2xl ${sizeMap[size]}`}
      >
        <div className="flex items-start justify-between gap-4 border-b border-border px-5 py-4">
          <div>
            <h3 className="khmer-safe text-base font-bold text-foreground">{tr(title)}</h3>
            {subtitle && <p className="khmer-safe mt-0.5 text-xs text-muted-fg">{tr(subtitle)}</p>}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={tr("Close")}
            className="rounded-lg p-1.5 text-muted-fg hover:bg-muted hover:text-foreground"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-5">{children}</div>
        {footer && (
          <div className="flex flex-wrap items-center justify-end gap-2.5 border-t border-border bg-muted/30 px-5 py-3.5">
            {footer}
          </div>
        )}
      </div>
    </div>,
    document.body
  );
}

/* ─── Sortable Table Header <Th> ─── */
export function Th({
  children,
  sortKey,
  currentSort,
  onSort,
  align = "left",
  className = "",
}: {
  children: React.ReactNode;
  sortKey?: string;
  currentSort?: string;
  onSort?: (nextSort: string) => void;
  align?: "left" | "right" | "center";
  className?: string;
}) {
  const { tr } = useAuth();
  const isAsc = sortKey && currentSort === sortKey;
  const isDesc = sortKey && currentSort === `-${sortKey}`;
  const alignCls = align === "right" ? "text-right justify-end" : align === "center" ? "text-center justify-center" : "text-left";
  const label = typeof children === "string" ? tr(children) : children;

  const handleClick = () => {
    if (!sortKey || !onSort) return;
    if (isAsc) onSort(`-${sortKey}`);
    else if (isDesc) onSort("");
    else onSort(sortKey);
  };

  return (
    <th
      className={`khmer-safe whitespace-nowrap border-b border-border bg-muted/50 px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-muted-fg ${alignCls} ${className}`}
    >
      {sortKey && onSort ? (
        <button
          type="button"
          onClick={handleClick}
          className={`inline-flex items-center gap-1 hover:text-foreground ${alignCls}`}
        >
          <span>{label}</span>
          {isAsc ? (
            <ArrowUp className="h-3.5 w-3.5 text-primary" />
          ) : isDesc ? (
            <ArrowDown className="h-3.5 w-3.5 text-primary" />
          ) : (
            <ArrowUpDown className="h-3.5 w-3.5 opacity-40" />
          )}
        </button>
      ) : (
        label
      )}
    </th>
  );
}

/* ─── TableEmpty ─── */
export function TableEmpty({ message = "No matching records found" }: { message?: string }) {
  const { tr } = useAuth();
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-muted text-muted-fg">
        <Inbox className="h-5 w-5" />
      </div>
      <p className="khmer-safe text-sm font-medium text-muted-fg">{tr(message)}</p>
    </div>
  );
}

/* ─── PaginationBar (uses Portal <Select compact> — Zero OS <select>) ─── */
export function PaginationBar({
  page,
  pageSize,
  total,
  onPageChange,
  onPageSizeChange,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (nextPage: number) => void;
  onPageSizeChange?: (nextSize: number) => void;
}) {
  const { tr } = useAuth();
  const totalPages = Math.max(Math.ceil(total / pageSize), 1);
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(page * pageSize, total);

  return (
    <div className="flex flex-col gap-2.5 border-t border-border bg-muted/20 px-4 py-3 text-xs text-muted-fg sm:flex-row sm:items-center sm:justify-between">
      <div className="khmer-safe flex items-center gap-3 tabular-nums">
        <span>
          {tr("Showing")} {from}–{to} {tr("of")} {total}
        </span>
        {onPageSizeChange && (
          <div className="flex items-center gap-1.5">
            <span>{tr("Rows")}:</span>
            <Select
              compact
              value={String(pageSize)}
              onChange={(v) => onPageSizeChange(Number(v))}
              options={[
                { value: "10", label: "10" },
                { value: "25", label: "25" },
                { value: "50", label: "50" },
              ]}
            />
          </div>
        )}
      </div>
      <div className="flex items-center gap-1.5">
        <Button
          variant="outline"
          size="sm"
          disabled={page <= 1}
          onClick={() => onPageChange(page - 1)}
        >
          <ChevronLeft className="h-3.5 w-3.5" />
          {tr("Previous")}
        </Button>
        <span className="px-2 font-medium text-foreground tabular-nums">
          {page} / {totalPages}
        </span>
        <Button
          variant="outline"
          size="sm"
          disabled={page >= totalPages}
          onClick={() => onPageChange(page + 1)}
        >
          {tr("Next")}
          <ChevronRight className="h-3.5 w-3.5" />
        </Button>
      </div>
    </div>
  );
}

/** For the message of a page: an action far down the page must still show its result. */
export function revealMessage(el: HTMLElement | null) {
  if (!el) return;
  const { top, bottom } = el.getBoundingClientRect();
  if (top < 64 || bottom > window.innerHeight) el.scrollIntoView({ block: "center" });
}
