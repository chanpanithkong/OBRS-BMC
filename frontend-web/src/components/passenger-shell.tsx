"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Bus,
  Check,
  Compass,
  LogOut,
  Menu,
  Moon,
  QrCode,
  Sun,
  Ticket,
  UserCircle2,
  X,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { LanguageFlagSwitcher } from "@/components/language-switcher";
import { Tooltip } from "@/components/ui";
import {
  PassengerLoginRefreshSkeleton,
  PassengerWorkspaceSkeleton,
  Skeleton,
  StorefrontRefreshSkeleton,
} from "@/components/skeletons";

const BOOKING_STEPS = [
  { key: "search", label: "Search", match: ["/search"] },
  { key: "seats", label: "Choose Seats", match: ["/seats"] },
  { key: "quote", label: "Price", match: ["/checkout/quote"] },
  { key: "pay", label: "Payment", match: ["/checkout/pay", "/checkout/return"] },
  { key: "ticket", label: "Boarding Pass", match: ["/ticket"] },
];

export function PassengerShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() || "/";
  const cleanPath = pathname.replace(/^\/(en|km|zh)(?=\/|$)/, "") || "/";
  const { loading: authLoading, authenticated, user, operator, theme, setTheme, tr, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [bootReady, setBootReady] = useState(false);

  useEffect(() => {
    const timer = window.setTimeout(() => setBootReady(true), 240);
    return () => window.clearTimeout(timer);
  }, []);

  const showRefreshSkeleton = !bootReady || authLoading;

  // Full-bleed dedicated consumer storefront (/) and passenger login (/login)
  if (cleanPath === "/") {
    return showRefreshSkeleton ? <StorefrontRefreshSkeleton /> : <>{children}</>;
  }
  if (cleanPath === "/login") {
    return showRefreshSkeleton ? <PassengerLoginRefreshSkeleton /> : <>{children}</>;
  }

  const rateKhr = Number(operator?.exchange_rate_khr || 4000);
  const activeStepIdx = BOOKING_STEPS.findIndex((s) =>
    s.match.some((m) => cleanPath === m || cleanPath.startsWith(`${m}/`))
  );

  if (showRefreshSkeleton) {
    return (
      <div className="flex min-h-screen flex-col bg-background text-foreground">
        <header className="sticky top-0 z-40 border-b border-border bg-card/95 backdrop-blur-md">
          <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
            <div className="flex items-center gap-5">
              <div className="flex items-center gap-2.5">
                <Skeleton className="h-9 w-9 rounded-xl" />
                <Skeleton className="h-4 w-32" />
              </div>
              <div className="hidden items-center gap-2 lg:flex">
                {Array.from({ length: 4 }).map((_, i) => (
                  <Skeleton key={i} className="h-7 w-24 rounded-xl" />
                ))}
              </div>
            </div>
            <div className="flex items-center gap-2">
              <Skeleton className="hidden h-7 w-28 rounded-full xl:block" />
              <Skeleton className="h-9 w-16 rounded-full" />
              <Skeleton className="h-8 w-8 rounded-full" />
              <Skeleton className="hidden h-8 w-24 rounded-full sm:block" />
            </div>
          </div>
          {activeStepIdx >= 0 && (
            <div className="border-t border-border/70 bg-muted/30">
              <div className="mx-auto flex max-w-7xl items-center gap-3 px-4 py-2.5 sm:px-6 lg:px-8">
                {Array.from({ length: 5 }).map((_, idx) => (
                  <Skeleton key={idx} className="h-6 w-28 rounded-full" />
                ))}
              </div>
            </div>
          )}
        </header>
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <PassengerWorkspaceSkeleton pathname={cleanPath} />
        </main>
      </div>
    );
  }

  const navLinks = [
    { href: "/", label: "Home", icon: <Bus className="h-4 w-4" />, active: cleanPath === "/" },
    {
      href: "/search",
      label: "Find a Bus",
      icon: <Compass className="h-4 w-4" />,
      active: cleanPath.startsWith("/search") || cleanPath.startsWith("/seats") || cleanPath.startsWith("/checkout"),
    },
    {
      href: "/my-trips",
      label: "Manage Booking",
      icon: <Ticket className="h-4 w-4" />,
      active: cleanPath.startsWith("/my-trips"),
    },
    {
      href: "/ticket",
      label: "Mobile Ticket",
      icon: <QrCode className="h-4 w-4" />,
      active: cleanPath.startsWith("/ticket"),
    },
  ];

  return (
    <div className="flex min-h-screen flex-col bg-background text-foreground">
      {/* Sticky Single-Line Passenger Top Navigation Bar */}
      <header className="sticky top-0 z-40 border-b border-border bg-card/95 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl flex-nowrap items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
          {/* Brand + Nav */}
          <div className="flex min-w-0 flex-nowrap items-center gap-5">
            <Link href="/" className="flex shrink-0 items-center gap-2.5 whitespace-nowrap">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#0F172A] text-[#F97316] shadow-xs dark:bg-[#EA580C] dark:text-white">
                <Bus className="h-5 w-5" />
              </div>
              <span className="khmer-safe hidden whitespace-nowrap text-sm font-extrabold text-foreground min-[420px]:inline">
                {tr("ICT BMC Express")}
              </span>
            </Link>

            <nav className="hidden flex-nowrap items-center gap-1 lg:flex">
              {navLinks.map((lnk) => (
                <Link
                  key={lnk.href}
                  href={lnk.href}
                  className={`khmer-safe inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-xl px-3 py-1.5 text-xs font-semibold transition-colors ${
                    lnk.active
                      ? "bg-[#EA580C]/12 text-[#EA580C]"
                      : "text-muted-fg hover:bg-muted/60 hover:text-foreground"
                  }`}
                >
                  <span className="shrink-0">{lnk.icon}</span>
                  <span className="whitespace-nowrap">{tr(lnk.label)}</span>
                </Link>
              ))}
            </nav>
          </div>

          {/* Right Passenger Controls */}
          <div className="flex shrink-0 items-center gap-2">
            <Tooltip content={tr("Exchange Rate (KHR per USD)")} side="bottom">
              <span className="hidden cursor-default whitespace-nowrap rounded-full border border-border bg-muted/40 px-2.5 py-1 text-[11px] font-semibold text-muted-fg tabular-nums xl:inline-flex">
                1 USD = ៛{rateKhr.toLocaleString("en-US")}
              </span>
            </Tooltip>

            <LanguageFlagSwitcher />

            <Tooltip content={tr("Toggle Theme")} side="bottom">
              <button
                type="button"
                onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
                aria-label={tr("Toggle Theme")}
                className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-border bg-card text-muted-fg hover:bg-card-hover hover:text-foreground"
              >
                {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              </button>
            </Tooltip>

            {authenticated && user ? (
              <div className="hidden items-center gap-1.5 sm:flex">
                <Link
                  href="/account"
                  className={`khmer-safe inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-3 py-1.5 text-xs font-semibold transition-colors ${
                    cleanPath.startsWith("/account")
                      ? "border-[#EA580C] bg-[#EA580C] text-white"
                      : "border-border bg-card text-foreground hover:bg-card-hover"
                  }`}
                >
                  <UserCircle2 className="h-3.5 w-3.5 shrink-0" />
                  <span className="max-w-[130px] truncate">{user.full_name || tr("My Account")}</span>
                </Link>
                <Tooltip content={tr("Sign Out")} side="bottom">
                  <button
                    type="button"
                    onClick={() => logout()}
                    aria-label={tr("Sign Out")}
                    className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-border bg-card text-muted-fg hover:border-danger/40 hover:bg-danger-soft hover:text-danger"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                  </button>
                </Tooltip>
              </div>
            ) : (
              <Link
                href="/login"
                className="khmer-safe hidden shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full bg-[#EA580C] px-4 py-1.5 text-xs font-semibold text-white shadow-xs transition-colors hover:bg-[#C2410C] sm:inline-flex"
              >
                <UserCircle2 className="h-3.5 w-3.5 shrink-0" />
                <span>{tr("Sign In")}</span>
              </Link>
            )}

            <button
              type="button"
              onClick={() => setMobileOpen((v) => !v)}
              aria-label={tr("Toggle Menu")}
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-border bg-card text-foreground lg:hidden"
            >
              {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>
          </div>
        </div>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div className="space-y-1 border-t border-border bg-card px-4 py-3 lg:hidden">
            {navLinks.map((lnk) => (
              <Link
                key={lnk.href}
                href={lnk.href}
                onClick={() => setMobileOpen(false)}
                className={`khmer-safe flex items-center gap-2.5 rounded-xl px-3 py-2.5 text-xs font-semibold ${
                  lnk.active ? "bg-[#EA580C]/12 text-[#EA580C]" : "text-foreground hover:bg-muted/50"
                }`}
              >
                {lnk.icon}
                <span>{tr(lnk.label)}</span>
              </Link>
            ))}
            {authenticated && user ? (
              <>
                <Link
                  href="/account"
                  onClick={() => setMobileOpen(false)}
                  className="khmer-safe flex items-center gap-2.5 rounded-xl px-3 py-2.5 text-xs font-semibold text-foreground hover:bg-muted/50"
                >
                  <UserCircle2 className="h-4 w-4 text-[#EA580C]" />
                  <span>{tr("My Account")}</span>
                </Link>
                <button
                  type="button"
                  onClick={() => {
                    setMobileOpen(false);
                    logout();
                  }}
                  className="khmer-safe flex w-full items-center gap-2.5 rounded-xl px-3 py-2.5 text-left text-xs font-semibold text-danger hover:bg-danger-soft"
                >
                  <LogOut className="h-4 w-4" />
                  <span>{tr("Sign Out")}</span>
                </button>
              </>
            ) : (
              <Link
                href="/login"
                onClick={() => setMobileOpen(false)}
                className="khmer-safe mt-1 flex items-center justify-center gap-2 rounded-xl bg-[#EA580C] px-3 py-2.5 text-xs font-semibold text-white"
              >
                <UserCircle2 className="h-4 w-4" />
                <span>{tr("Sign In")}</span>
              </Link>
            )}
          </div>
        )}

        {/* Booking Funnel Step Indicator */}
        {activeStepIdx >= 0 && (
          <div className="border-t border-border/70 bg-muted/30">
            <div className="mx-auto flex max-w-7xl items-center justify-between gap-1 px-4 py-2.5 text-xs sm:justify-start sm:gap-2 sm:px-6 lg:px-8">
              {BOOKING_STEPS.map((step, idx) => {
                const done = idx < activeStepIdx;
                const current = idx === activeStepIdx;
                return (
                  <React.Fragment key={step.key}>
                    <div
                      className={`khmer-safe inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-1 font-semibold ${
                        current
                          ? "bg-[#EA580C] text-white shadow-2xs"
                          : done
                            ? "bg-success-soft text-success"
                            : "text-muted-fg"
                      }`}
                    >
                      <span className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-black/10 text-[10px] font-bold">
                        {done ? <Check className="h-3 w-3" /> : idx + 1}
                      </span>
                      {/* A phone has room for one name: the step you are on */}
                      <span className={`whitespace-nowrap ${current ? "" : "hidden sm:inline"}`}>{tr(step.label)}</span>
                    </div>
                    {idx < BOOKING_STEPS.length - 1 && <span className="hidden text-muted-fg/50 sm:inline">→</span>}
                  </React.Fragment>
                );
              })}
            </div>
          </div>
        )}
      </header>

      {/* Main Passenger Page Container */}
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">{children}</main>

      {/* Clean Consumer Travel Footer */}
      <footer className="border-t border-border bg-card/80">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-3 px-4 py-5 text-xs text-muted-fg sm:flex-row sm:px-6 lg:px-8">
          <div className="flex items-center gap-2">
            <Bus className="h-4 w-4 text-[#EA580C]" />
            <span className="khmer-safe font-semibold text-foreground">{tr("ICT BMC Express")}</span>
            <span>·</span>
            <span className="khmer-safe">{tr("Online Bus Booking across Cambodia")}</span>
          </div>
          <div className="flex flex-wrap items-center gap-4">
            <Link href="/" className="khmer-safe hover:text-[#EA580C]">
              {tr("Home")}
            </Link>
            <Link href="/search" className="khmer-safe hover:text-[#EA580C]">
              {tr("Find a Bus")}
            </Link>
            <Link href="/my-trips" className="khmer-safe hover:text-[#EA580C]">
              {tr("Manage Booking")}
            </Link>
            <Link href="/ticket" className="khmer-safe hover:text-[#EA580C]">
              {tr("Mobile Ticket")}
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
