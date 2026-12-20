"use client";

import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  AlertTriangle,
  Armchair,
  BadgePercent,
  Bell,
  Building2,
  Bus,
  CalendarClock,
  Check,
  ChevronDown,
  ChevronRight,
  Compass,
  CreditCard,
  FileBarChart2,
  Globe,
  Headphones,
  LayoutDashboard,
  LogOut,
  MapPin,
  Maximize2,
  Menu,
  Moon,
  PanelLeft,
  Plus,
  QrCode,
  Receipt,
  Repeat,
  Search,
  Settings,
  ShieldCheck,
  Sun,
  Tag,
  Ticket,
  UserCircle2,
  Users,
  Wallet,
  X,
} from "lucide-react";
import { AccentPreset, TextSizeScale, useAuth } from "@/components/auth-provider";
import { LanguageFlagSwitcher } from "@/components/language-switcher";
import { AdminLoginRefreshSkeleton, AdminShellRefreshSkeleton } from "@/components/skeletons";
import { Badge, Modal, Tooltip, useDismissPopover } from "@/components/ui";
import { OPS_MODULE_GROUPS, OPS_RESOURCES } from "@/lib/ops-catalog";
import { apiFetch } from "@/lib/api";

const MODULE_GROUP_ICONS: Record<string, React.ReactNode> = {
  IAM: <ShieldCheck className="h-4 w-4 shrink-0" />,
  NET: <MapPin className="h-4 w-4 shrink-0" />,
  FLT: <Bus className="h-4 w-4 shrink-0" />,
  SCH: <CalendarClock className="h-4 w-4 shrink-0" />,
  FAR: <Tag className="h-4 w-4 shrink-0" />,
  INV: <Armchair className="h-4 w-4 shrink-0" />,
  CUS: <Users className="h-4 w-4 shrink-0" />,
  BKG: <Receipt className="h-4 w-4 shrink-0" />,
  PAY: <CreditCard className="h-4 w-4 shrink-0" />,
  TKT: <Ticket className="h-4 w-4 shrink-0" />,
  CHG: <Repeat className="h-4 w-4 shrink-0" />,
  BRD: <QrCode className="h-4 w-4 shrink-0" />,
  OPS: <AlertTriangle className="h-4 w-4 shrink-0" />,
  FIN: <Wallet className="h-4 w-4 shrink-0" />,
  AUD: <FileBarChart2 className="h-4 w-4 shrink-0" />,
};

const ROLE_TITLES: Record<string, string> = {
  SYS: "Operations Director",
  ADM: "Operator Administrator",
  SUP: "Station Supervisor",
  FIN: "Finance Officer",
  PLAN: "Service Planner",
  PRICE: "Pricing Manager",
  AGENT: "Counter Sales Agent",
  CREW: "Boarding Crew",
  DISP: "Operations Dispatcher",
  CARE: "Customer Support",
  AUD: "Internal Auditor",
};

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() || "/";
  const router = useRouter();
  const {
    loading: authLoading,
    authenticated,
    principalType,
    roleCode,
    mfaVerified,
    user,
    operator,
    stations,
    activeStation,
    setActiveStationId,
    locale,
    setLocale,
    theme,
    setTheme,
    accent,
    setAccent,
    textSize,
    setTextSize,
    tr,
    can,
    logout,
  } = useAuth();

  const cleanPath = pathname.replace(/^\/(en|km|zh)(?=\/|$)/, "") || "/";

  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [bootReady, setBootReady] = useState(false);

  useEffect(() => {
    try {
      if (window.localStorage.getItem("obrs_admin_sidebar") === "collapsed") {
        setSidebarCollapsed(true);
      }
    } catch {
      // ignore
    }
    const timer = window.setTimeout(() => setBootReady(true), 240);
    return () => window.clearTimeout(timer);
  }, []);

  const toggleSidebar = () => {
    setSidebarCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem("obrs_admin_sidebar", next ? "collapsed" : "open");
      } catch {
        // ignore
      }
      return next;
    });
  };

  const showRefreshSkeleton = !bootReady || authLoading;
  const [expandedGroups, setExpandedGroups] = useState<Record<string, boolean>>({
    SCH: true,
    BKG: true,
    BRD: true,
    FIN: true,
  });

  const [cmdOpen, setCmdOpen] = useState(false);
  const [cmdQuery, setCmdQuery] = useState("");

  const [quickOpen, setQuickOpen] = useState(false);
  const [stationOpen, setStationOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [userOpen, setUserOpen] = useState(false);

  const [notifications, setNotifications] = useState<any[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);

  const sidebarNavRef = useRef<HTMLElement | null>(null);
  const sidebarScrollTopRef = useRef<number>(0);

  const quickBtnRef = useRef<HTMLButtonElement | null>(null);
  const quickMenuRef = useRef<HTMLDivElement | null>(null);
  const stationBtnRef = useRef<HTMLButtonElement | null>(null);
  const stationMenuRef = useRef<HTMLDivElement | null>(null);
  const notifBtnRef = useRef<HTMLButtonElement | null>(null);
  const notifMenuRef = useRef<HTMLDivElement | null>(null);
  const userBtnRef = useRef<HTMLButtonElement | null>(null);
  const userMenuRef = useRef<HTMLDivElement | null>(null);

  useDismissPopover(quickOpen, () => setQuickOpen(false), [quickBtnRef, quickMenuRef]);
  useDismissPopover(stationOpen, () => setStationOpen(false), [stationBtnRef, stationMenuRef]);
  useDismissPopover(notifOpen, () => setNotifOpen(false), [notifBtnRef, notifMenuRef]);
  useDismissPopover(userOpen, () => setUserOpen(false), [userBtnRef, userMenuRef]);

  // Ctrl+K Global Command Palette
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Restore persisted sidebar scroll position on mount & lock it across route changes
  useEffect(() => {
    try {
      const saved = window.sessionStorage.getItem("obrs_sidebar_scroll");
      if (saved !== null) {
        const parsed = Number(saved);
        if (!Number.isNaN(parsed)) {
          sidebarScrollTopRef.current = parsed;
          if (sidebarNavRef.current) {
            sidebarNavRef.current.scrollTop = parsed;
          }
        }
      }
    } catch {
      // ignore storage restrictions
    }
  }, []);

  // Keep any visited active group expanded so navigating to a lower menu never collapses groups above it
  useEffect(() => {
    const activeResource = OPS_RESOURCES.find(
      (r) => cleanPath === `/ops/${r.slug}` || cleanPath.startsWith(`/ops/${r.slug}/`)
    );
    if (activeResource) {
      setExpandedGroups((prev) =>
        prev[activeResource.moduleCode] ? prev : { ...prev, [activeResource.moduleCode]: true }
      );
    }
  }, [cleanPath]);

  useLayoutEffect(() => {
    const navEl = sidebarNavRef.current;
    if (!navEl) return;
    navEl.scrollTop = sidebarScrollTopRef.current;
    const raf = window.requestAnimationFrame(() => {
      if (sidebarNavRef.current) {
        sidebarNavRef.current.scrollTop = sidebarScrollTopRef.current;
      }
    });
    return () => window.cancelAnimationFrame(raf);
  }, [cleanPath, showRefreshSkeleton]);

  useEffect(() => {
    if (!authenticated) return;
    apiFetch("/notifications")
      .then((res) => {
        setNotifications(res.items || []);
        setUnreadCount(res.unread_count || 0);
      })
      .catch(() => {});
  }, [authenticated, cleanPath]);

  const markAllRead = async () => {
    try {
      await apiFetch("/notifications/mark-all-read", { method: "POST" });
      setUnreadCount(0);
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
    } catch {
      // ignore
    }
  };

  const toggleFullscreen = () => {
    if (typeof document === "undefined") return;
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.().catch(() => {});
    } else {
      document.exitFullscreen?.().catch(() => {});
    }
  };

  const visibleModuleGroups = useMemo(() => {
    if (!authenticated || principalType !== "staff") return [];
    return OPS_MODULE_GROUPS.map((g) => ({
      ...g,
      items: OPS_RESOURCES.filter((r) => r.moduleCode === g.code && can(g.code, "view")),
    })).filter((g) => g.items.length > 0);
  }, [authenticated, principalType, can]);

  const commandItems = useMemo(() => {
    const base = [
      { label: "Dashboard", sub: "Executive Overview", href: "/dashboard" },
      ...(can("NET", "view") || can("FLT", "view") || can("SCH", "view")
        ? [{ label: "Service Planner Studio", sub: "Visual Routes, Coach Layouts, Calendars & Weekly Timetable", href: "/planner" }]
        : []),
      ...(can("OPS", "view") || can("BRD", "view") || can("FIN", "view")
        ? [{ label: "Station Supervisor Desk", sub: "Cash Tills, Variances, Coach Swaps, Refunds & Gate Manifests", href: "/supervisor" }]
        : []),
      ...(can("BKG", "view") || can("FIN", "view")
        ? [{ label: "Counter Agent POS Desk", sub: "Visual Walk-In Seat Selection, Cash Till & Instant QR Tickets", href: "/counter" }]
        : []),
      ...(can("FAR", "view")
        ? [{ label: "Pricing & Tax Studio", sub: "Segment Fare Matrix, Promo Codes, Fee Rules & Tax History", href: "/pricing" }]
        : []),
      ...(can("BRD", "view")
        ? [{ label: "Gate Boarding Desk", sub: "HID QR Scanner, Live Manifest Roster & Instant Boarding", href: "/boarding" }]
        : []),
      ...(can("CUS", "view") || can("CHG", "view")
        ? [{ label: "Customer Care Desk", sub: "PNR Lookup, E-Ticket Resend, Cancellations & Passenger Directory", href: "/care" }]
        : []),
      { label: "Reports & Journal", sub: "Operational Reports & Trial Balance", href: "/reports" },
      { label: "Settings & RBAC Matrix", sub: "Operator Profile, Roles & Permissions", href: "/settings" },
      { label: "My Account", sub: "Profile, Security & Active Sessions", href: "/account" },
    ];
    for (const r of OPS_RESOURCES) {
      if (!authenticated || principalType !== "staff" || can(r.moduleCode, "view")) {
        base.push({
          label: r.title,
          sub: r.moduleName,
          href: `/ops/${r.slug}`,
        });
      }
    }
    const q = cmdQuery.trim().toLowerCase();
    if (!q) return base.slice(0, 20);
    return base.filter(
      (i) =>
        i.label.toLowerCase().includes(q) ||
        tr(i.label).toLowerCase().includes(q) ||
        i.sub.toLowerCase().includes(q) ||
        i.href.toLowerCase().includes(q)
    );
  }, [cmdQuery, authenticated, principalType, can, tr]);

  const rateKhr = Number(operator?.exchange_rate_khr || 4000);

  // Dedicated full-bleed Login layout & full AppShell refresh skeleton (after all hooks to keep hook order stable)
  if (cleanPath === "/login") {
    return showRefreshSkeleton ? <AdminLoginRefreshSkeleton /> : <>{children}</>;
  }
  if (showRefreshSkeleton || cleanPath === "/") {
    return <AdminShellRefreshSkeleton pathname={cleanPath} />;
  }

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      {/* Mobile Sidebar Backdrop */}
      {sidebarOpen && (
        <div
          onClick={() => setSidebarOpen(false)}
          className="fixed inset-0 z-40 bg-black/50 lg:hidden"
        />
      )}

      {/* Left Collapsible Sidebar — sticky 100vh on desktop so sidebar scroll stays independent of page scroll */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex h-screen shrink-0 flex-col border-r border-border bg-card transition-[width,transform] duration-200 lg:sticky lg:top-0 ${
          sidebarCollapsed ? "w-[4.25rem]" : "w-72 xl:w-[300px]"
        } ${sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"}`}
      >
        {/* Brand Header (Single-Line) */}
        <div
          className={`flex h-16 flex-nowrap items-center border-b border-border ${
            sidebarCollapsed ? "justify-center px-2" : "justify-between px-4"
          }`}
        >
          <Link href="/dashboard" className="flex min-w-0 items-center gap-2.5 whitespace-nowrap">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-primary text-primary-fg shadow-sm">
              <Bus className="h-5 w-5" />
            </div>
            {!sidebarCollapsed && (
              <div className="flex min-w-0 items-center gap-2 whitespace-nowrap">
                <span className="khmer-safe truncate text-sm font-bold text-foreground">
                  {tr("ICT BMC OBRS")}
                </span>
                <span className="shrink-0 rounded bg-accent px-1.5 py-0.5 font-mono text-[10px] font-bold text-primary">
                  {operator?.operator_code || "PP01"}
                </span>
              </div>
            )}
          </Link>
          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            aria-label={tr("Close")}
            className="rounded-lg p-1.5 text-muted-fg hover:bg-muted lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Navigation Links */}
        <nav
          ref={sidebarNavRef}
          onScroll={(e) => {
            const top = e.currentTarget.scrollTop;
            sidebarScrollTopRef.current = top;
            try {
              window.sessionStorage.setItem("obrs_sidebar_scroll", String(top));
            } catch {
              // ignore
            }
          }}
          className="flex-1 space-y-5 overflow-y-auto overscroll-contain px-3 py-4"
        >
          {/* Staff Workspaces */}
          <div>
            {!sidebarCollapsed && (
              <p className="khmer-safe mb-1.5 px-2.5 text-[11px] font-semibold uppercase tracking-wider text-muted-fg">
                {tr("Workspaces")}
              </p>
            )}
            <div className="space-y-1">
              <NavItem
                href="/dashboard"
                active={cleanPath === "/dashboard"}
                icon={<LayoutDashboard className="h-4 w-4" />}
                label={tr("Dashboard")}
                collapsed={sidebarCollapsed}
              />
              {(can("NET", "view") || can("FLT", "view") || can("SCH", "view")) && (
                <NavItem
                  href="/planner"
                  active={cleanPath.startsWith("/planner")}
                  icon={<Compass className="h-4 w-4" />}
                  label={tr("Planner Studio")}
                  collapsed={sidebarCollapsed}
                />
              )}
              {(can("OPS", "view") || can("BRD", "view") || can("FIN", "view")) && (
                <NavItem
                  href="/supervisor"
                  active={cleanPath.startsWith("/supervisor")}
                  icon={<ShieldCheck className="h-4 w-4" />}
                  label={tr("Supervisor Desk")}
                  collapsed={sidebarCollapsed}
                />
              )}
              {(can("BKG", "view") || can("FIN", "view")) && (
                <NavItem
                  href="/counter"
                  active={cleanPath.startsWith("/counter")}
                  icon={<Wallet className="h-4 w-4" />}
                  label={tr("Counter POS")}
                  collapsed={sidebarCollapsed}
                />
              )}
              {can("FAR", "view") && (
                <NavItem
                  href="/pricing"
                  active={cleanPath.startsWith("/pricing")}
                  icon={<BadgePercent className="h-4 w-4" />}
                  label={tr("Pricing Studio")}
                  collapsed={sidebarCollapsed}
                />
              )}
              {can("BRD", "view") && (
                <NavItem
                  href="/boarding"
                  active={cleanPath.startsWith("/boarding")}
                  icon={<QrCode className="h-4 w-4" />}
                  label={tr("Gate Boarding")}
                  collapsed={sidebarCollapsed}
                />
              )}
              {(can("CUS", "view") || can("CHG", "view")) && (
                <NavItem
                  href="/care"
                  active={cleanPath.startsWith("/care")}
                  icon={<Headphones className="h-4 w-4" />}
                  label={tr("Customer Care")}
                  collapsed={sidebarCollapsed}
                />
              )}
              <NavItem
                href="/reports"
                active={cleanPath.startsWith("/reports")}
                icon={<FileBarChart2 className="h-4 w-4" />}
                label={tr("Reports")}
                collapsed={sidebarCollapsed}
              />
              <NavItem
                href="/settings"
                active={cleanPath.startsWith("/settings")}
                icon={<Settings className="h-4 w-4" />}
                label={tr("Settings")}
                collapsed={sidebarCollapsed}
              />
              <NavItem
                href="/account"
                active={cleanPath.startsWith("/account")}
                icon={<UserCircle2 className="h-4 w-4" />}
                label={tr("My Account")}
                collapsed={sidebarCollapsed}
              />
            </div>
          </div>

          {/* Operational Module Groups (gated by can(module, "view")) */}
          {visibleModuleGroups.length > 0 && (
            <div>
              {sidebarCollapsed ? (
                <div className="mx-2 mb-2 h-px bg-border" />
              ) : (
                <p className="khmer-safe mb-2 px-2.5 text-[11px] font-semibold uppercase tracking-wider text-muted-fg">
                  {tr("Operations")}
                </p>
              )}
              <div className="space-y-1">
                {visibleModuleGroups.map((grp) => {
                  const isGroupActive = grp.items.some((it) => cleanPath === `/ops/${it.slug}` || cleanPath.startsWith(`/ops/${it.slug}/`));
                  const isOpen = expandedGroups[grp.code] ?? isGroupActive;
                  return (
                    <div key={grp.code} className="rounded-xl">
                      <Tooltip content={sidebarCollapsed ? tr(grp.label) : undefined} side="right">
                        <button
                          type="button"
                          onClick={() => {
                            if (sidebarCollapsed) {
                              toggleSidebar();
                              setExpandedGroups((prev) => ({ ...prev, [grp.code]: true }));
                            } else {
                              setExpandedGroups((prev) => ({ ...prev, [grp.code]: !isOpen }));
                            }
                          }}
                          aria-label={tr(grp.label)}
                          className={`khmer-safe flex w-full items-center rounded-lg px-2.5 py-2 text-left text-xs font-semibold transition-colors ${
                            sidebarCollapsed ? "justify-center" : "justify-between"
                          } ${
                            isGroupActive
                              ? "bg-accent text-primary"
                              : "text-foreground hover:bg-card-hover"
                          }`}
                        >
                          <span className="flex min-w-0 items-center gap-2.5">
                            <span className={isGroupActive ? "text-primary" : "text-muted-fg"}>
                              {MODULE_GROUP_ICONS[grp.code] || <Building2 className="h-4 w-4 shrink-0" />}
                            </span>
                            {!sidebarCollapsed && <span className="break-words leading-snug">{tr(grp.label)}</span>}
                          </span>
                          {!sidebarCollapsed && (
                            <ChevronRight
                              className={`h-3.5 w-3.5 shrink-0 text-muted-fg transition-transform ${
                                isOpen ? "rotate-90" : ""
                              }`}
                            />
                          )}
                        </button>
                      </Tooltip>
                      {isOpen && !sidebarCollapsed && (
                        <div className="mt-0.5 ml-4 space-y-0.5 border-l border-border pl-2.5">
                          {grp.items.map((item) => {
                            const act = cleanPath === `/ops/${item.slug}` || cleanPath.startsWith(`/ops/${item.slug}/`);
                            return (
                              <Link
                                key={item.slug}
                                href={`/ops/${item.slug}`}
                                onClick={() => setSidebarOpen(false)}
                                className={`khmer-safe flex items-center rounded-md px-2.5 py-2 text-xs transition-colors ${
                                  act
                                    ? "bg-primary font-semibold text-primary-fg"
                                    : "text-muted-fg hover:bg-card-hover hover:text-foreground"
                                }`}
                              >
                                <span className="break-words leading-snug">{tr(item.title)}</span>
                              </Link>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </nav>

        {/* GMS-Style Bottom Identity Card (User Name, Role & Active Station) */}
        {!sidebarCollapsed && user && (
          <div className="p-2.5 pt-1">
            <div className="rounded-xl border border-border bg-muted/40 px-3 py-2.5 shadow-[0_1px_2px_0_rgb(0_0_0/0.04)]">
              <div className="flex min-w-0 items-center gap-2">
                <span className="khmer-safe min-w-0 truncate text-sm font-semibold text-foreground">
                  {locale === "km" && user.full_name_km ? user.full_name_km : user.full_name || user.email}
                </span>
                <span className="khmer-safe ml-auto shrink-0 whitespace-nowrap rounded-md bg-accent px-1.5 py-0.5 text-[10.5px] font-medium text-primary">
                  {tr(ROLE_TITLES[roleCode] || roleCode || "Staff")}
                </span>
              </div>
              <div className="mt-2 flex items-baseline gap-2 border-t border-border pt-2 text-xs">
                <span className="khmer-safe min-w-0 flex-1 truncate text-muted-fg">
                  {locale === "km" && activeStation?.display_name_km
                    ? activeStation.display_name_km
                    : tr(activeStation?.display_name || "Phnom Penh Central Terminal")}
                </span>
                <span className="shrink-0 font-mono text-[10.5px] text-muted-fg">
                  {activeStation?.code || "PP"}
                </span>
              </div>
            </div>
          </div>
        )}
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Enterprise Single-Line Header */}
        <header className="sticky top-0 z-30 flex h-16 flex-nowrap items-center justify-between gap-2 border-b border-border bg-card/95 px-3 sm:gap-3 backdrop-blur-xs sm:px-6">
          <div className="flex min-w-0 flex-nowrap items-center gap-2.5">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              aria-label={tr("Open Menu")}
              className="shrink-0 rounded-lg border border-border p-2 text-muted-fg hover:bg-muted lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>

            {/* GMS-Style Desktop Collapse / Expand Sidebar Toggle beside Search */}
            <Tooltip content={sidebarCollapsed ? tr("Expand Sidebar") : tr("Collapse Sidebar")} side="bottom">
              <button
                type="button"
                onClick={toggleSidebar}
                aria-label={sidebarCollapsed ? tr("Expand Sidebar") : tr("Collapse Sidebar")}
                className="hidden h-8 w-8 shrink-0 cursor-pointer place-items-center rounded-lg text-muted-fg transition-colors hover:bg-accent hover:text-foreground lg:grid"
              >
                <PanelLeft className="h-4 w-4" />
              </button>
            </Tooltip>
            <div className="hidden h-4 w-px shrink-0 bg-border lg:block" />

            {/* Ctrl+K Global Search Command Trigger */}
            <Tooltip content={`${tr("Command Palette")} (Ctrl+K)`} side="bottom">
              <button
                type="button"
                onClick={() => setCmdOpen(true)}
                aria-label={tr("Search screens, PNRs...")}
                className="khmer-safe flex h-9 min-w-0 flex-nowrap items-center gap-2 rounded-xl border border-border bg-muted/40 px-3 text-xs text-muted-fg transition-colors hover:border-primary/40 hover:text-foreground sm:w-60 lg:w-64"
              >
                <Search className="h-3.5 w-3.5 shrink-0" />
                <span className="hidden truncate whitespace-nowrap sm:inline">{tr("Search screens, PNRs...")}</span>
                <kbd className="ml-auto hidden shrink-0 whitespace-nowrap rounded border border-border bg-card px-1.5 py-0.5 text-[10px] font-semibold text-muted-fg xl:inline-block">
                  Ctrl+K
                </kbd>
              </button>
            </Tooltip>
          </div>

          <div className="flex shrink-0 flex-nowrap items-center gap-1.5 sm:gap-2.5">
            {/* Quick Create Popover */}
            {authenticated && principalType === "staff" && (
              <div className="relative hidden sm:block">
                <Tooltip content={tr("Quick Create")} side="bottom">
                  <button
                    ref={quickBtnRef}
                    type="button"
                    onClick={() => setQuickOpen((v) => !v)}
                    className="khmer-safe inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full bg-primary px-3 py-2 text-xs font-semibold text-primary-fg shadow-sm hover:opacity-90"
                    aria-label={tr("Quick Create")}
                  >
                    <Plus className="h-3.5 w-3.5" />
                    <span className="hidden 2xl:inline">{tr("Quick Create")}</span>
                  </button>
                </Tooltip>
                {quickOpen && (
                  <div
                    ref={quickMenuRef}
                    className="absolute right-0 mt-2 w-56 rounded-xl border border-border bg-card p-1.5 shadow-xl"
                  >
                    {[
                      { label: "Counter Cash Sale", href: "/counter", show: can("BKG", "manage"), icon: <Wallet className="h-3.5 w-3.5" /> },
                      { label: "Gate Boarding Scan", href: "/boarding", show: can("BRD", "manage"), icon: <QrCode className="h-3.5 w-3.5" /> },
                      { label: "Schedule New Trip", href: "/planner", show: can("SCH", "create"), icon: <Bus className="h-3.5 w-3.5" /> },
                      { label: "Open Cash Shift", href: "/ops/shifts", show: can("FIN", "manage"), icon: <CreditCard className="h-3.5 w-3.5" /> },
                      { label: "Financial & Ops Reports", href: "/reports", show: true, icon: <FileBarChart2 className="h-3.5 w-3.5" /> },
                    ].filter((act) => act.show).map((act) => (
                      <button
                        key={act.href}
                        type="button"
                        onClick={() => {
                          setQuickOpen(false);
                          router.push(act.href);
                        }}
                        className="khmer-safe flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-xs font-medium text-foreground hover:bg-card-hover"
                      >
                        <span className="text-primary">{act.icon}</span>
                        <span>{tr(act.label)}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Custom Branch / Station Switcher Popover (Zero OS <select>) */}
            {stations.length > 0 && (
              <div className="relative">
                <Tooltip content={tr("Active Terminal Scope")} side="bottom">
                  <button
                    ref={stationBtnRef}
                    type="button"
                    onClick={() => setStationOpen((v) => !v)}
                    className="khmer-safe inline-flex h-9 shrink-0 flex-nowrap items-center gap-2 whitespace-nowrap rounded-full border border-border bg-card px-2 text-xs font-medium text-foreground transition-colors hover:border-primary/40 sm:px-3"
                  >
                    <Building2 className="hidden h-3.5 w-3.5 shrink-0 text-primary sm:block" />
                    <span className="shrink-0 rounded bg-accent px-1.5 py-0.5 text-[10px] font-bold text-primary">
                      {activeStation?.code || "PP"}
                    </span>
                    <span className="hidden max-w-32 truncate whitespace-nowrap xl:inline">
                      {locale === "km" && activeStation?.display_name_km
                        ? activeStation.display_name_km
                        : tr(activeStation?.display_name || "Phnom Penh")}
                    </span>
                    <ChevronDown className={`h-3.5 w-3.5 shrink-0 text-muted-fg transition-transform ${stationOpen ? "rotate-180" : ""}`} />
                  </button>
                </Tooltip>
                {stationOpen && (
                  <div
                    ref={stationMenuRef}
                    role="listbox"
                    className="max-sm:fixed max-sm:inset-x-3 max-sm:top-16 max-sm:w-auto absolute right-0 mt-2 w-72 rounded-xl border border-border bg-card p-1.5 shadow-xl"
                  >
                    <p className="khmer-safe px-2.5 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-fg">
                      {tr("Active Terminal Scope")}
                    </p>
                    {stations.map((st) => {
                      const isCurrent = st.id === activeStation?.id;
                      return (
                        <button
                          key={st.id}
                          type="button"
                          role="option"
                          aria-selected={isCurrent}
                          onClick={() => {
                            setActiveStationId(st.id);
                            setStationOpen(false);
                          }}
                          className={`khmer-safe flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-xs transition-colors ${
                            isCurrent ? "bg-accent font-semibold text-primary" : "text-foreground hover:bg-card-hover"
                          }`}
                        >
                          <div className="min-w-0">
                            <div className="flex items-center gap-2">
                              <span className="rounded bg-muted px-1.5 py-0.5 text-[10px] font-bold text-foreground">
                                {st.code}
                              </span>
                              <span className="truncate">{tr(st.display_name)}</span>
                            </div>
                            {st.display_name_km && (
                              <p className="mt-0.5 truncate text-[11px] text-muted-fg">{st.display_name_km}</p>
                            )}
                          </div>
                          {isCurrent && <Check className="h-4 w-4 shrink-0 text-primary" />}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {/* Active Dual-Currency Exchange Rate Pill */}
            <Tooltip content={tr("Exchange Rate (KHR per USD)")} side="bottom">
              <div className="hidden h-9 shrink-0 cursor-default items-center gap-1.5 whitespace-nowrap rounded-full border border-info/25 bg-info-soft px-3 text-xs font-semibold text-info tabular-nums 2xl:inline-flex">
                <span className="whitespace-nowrap">$1 = ៛{rateKhr.toLocaleString("en-US")}</span>
              </div>
            </Tooltip>

            {/* EN / KM / ZH Country Flag Switcher */}
            <LanguageFlagSwitcher />

            {/* Notifications Dropdown */}
            {authenticated && (
              <div className="relative">
                <Tooltip
                  content={unreadCount > 0 ? `${unreadCount} ${tr("Notifications")}` : tr("Notifications")}
                  side="bottom"
                >
                  <button
                    ref={notifBtnRef}
                    type="button"
                    aria-label={tr("Notifications")}
                    onClick={() => setNotifOpen((v) => !v)}
                    className="relative rounded-full border border-border bg-card p-2 text-foreground hover:bg-card-hover"
                  >
                    <Bell className="h-4 w-4" />
                    {unreadCount > 0 && (
                      <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-danger px-1 text-[10px] font-bold text-white tabular-nums">
                        {unreadCount}
                      </span>
                    )}
                  </button>
                </Tooltip>
                {notifOpen && (
                  <div
                    ref={notifMenuRef}
                    className="max-sm:fixed max-sm:inset-x-3 max-sm:top-16 max-sm:w-auto absolute right-0 mt-2 w-80 rounded-xl border border-border bg-card shadow-xl"
                  >
                    <div className="flex items-center justify-between border-b border-border px-4 py-3">
                      <span className="khmer-safe text-xs font-bold text-foreground">{tr("Notifications")}</span>
                      {unreadCount > 0 && (
                        <button
                          type="button"
                          onClick={markAllRead}
                          className="khmer-safe text-[11px] font-semibold text-primary hover:underline"
                        >
                          {tr("Mark all read")}
                        </button>
                      )}
                    </div>
                    <div className="max-h-72 divide-y divide-border overflow-y-auto">
                      {notifications.length === 0 ? (
                        <p className="khmer-safe px-4 py-6 text-center text-xs text-muted-fg">
                          {tr("No new operational alerts")}
                        </p>
                      ) : (
                        notifications.map((n) => (
                          <button
                            key={n.id}
                            type="button"
                            onClick={() => {
                              setNotifOpen(false);
                              if (n.link_url) router.push(n.link_url);
                            }}
                            className="khmer-safe block w-full px-4 py-3 text-left transition-colors hover:bg-card-hover"
                          >
                            <p className="text-xs font-semibold text-foreground">
                              {locale === "km" && n.title_km ? n.title_km : n.title}
                            </p>
                            <p className="mt-0.5 text-[11px] text-muted-fg">
                              {locale === "km" && n.body_km ? n.body_km : n.body}
                            </p>
                          </button>
                        ))
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* User Menu / Sign In Button */}
            {authenticated ? (
              <div className="relative">
                <Tooltip content={tr("My Account, Security & Preferences")} side="bottom">
                  <button
                    ref={userBtnRef}
                    type="button"
                    onClick={() => setUserOpen((v) => !v)}
                    className="flex h-9 shrink-0 flex-nowrap items-center gap-2 whitespace-nowrap rounded-full border border-border bg-card p-1 text-xs sm:pl-1.5 sm:pr-3 font-medium text-foreground hover:border-primary/40"
                  >
                    <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-bold text-primary-fg">
                      {(user?.full_name || user?.email || "U")[0].toUpperCase()}
                    </div>
                    <span className="hidden max-w-28 truncate whitespace-nowrap md:inline">
                      {user?.full_name || user?.email}
                    </span>
                    <span className="hidden sm:inline">
                      <Badge tone={mfaVerified ? "success" : "primary"}>{roleCode}</Badge>
                    </span>
                  </button>
                </Tooltip>

                {userOpen && (
                  <div
                    ref={userMenuRef}
                    className="max-sm:fixed max-sm:inset-x-3 max-sm:top-16 max-sm:w-auto absolute right-0 mt-2 w-72 rounded-2xl border border-border bg-card p-3 shadow-2xl"
                  >
                    <div className="border-b border-border pb-3">
                      <p className="khmer-safe truncate text-sm font-bold text-foreground">
                        {user?.full_name || user?.email}
                      </p>
                      <p className="truncate text-xs text-muted-fg">{user?.email}</p>
                      <div className="mt-2 flex flex-wrap items-center gap-1.5">
                        <Badge tone="primary">{roleCode}</Badge>
                        {mfaVerified && (
                          <Badge tone="success" dot>
                            2FA Verified
                          </Badge>
                        )}
                      </div>
                    </div>

                    {/* Theme Light / Dark */}
                    <div className="mt-3 space-y-3 border-b border-border pb-3">
                      <div className="flex items-center justify-between">
                        <span className="khmer-safe text-xs font-medium text-muted-fg">{tr("Theme")}</span>
                        <div className="inline-flex rounded-lg border border-border bg-muted p-0.5">
                          <button
                            type="button"
                            onClick={() => setTheme("light")}
                            className={`khmer-safe inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium ${
                              theme === "light" ? "bg-card text-foreground shadow-xs" : "text-muted-fg"
                            }`}
                          >
                            <Sun className="h-3 w-3" />
                            {tr("Light")}
                          </button>
                          <button
                            type="button"
                            onClick={() => setTheme("dark")}
                            className={`khmer-safe inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium ${
                              theme === "dark" ? "bg-card text-foreground shadow-xs" : "text-muted-fg"
                            }`}
                          >
                            <Moon className="h-3 w-3" />
                            {tr("Dark")}
                          </button>
                        </div>
                      </div>

                      {/* Accent Swatches */}
                      <div className="flex items-center justify-between">
                        <span className="khmer-safe text-xs font-medium text-muted-fg">{tr("Accent")}</span>
                        <div className="flex items-center gap-1.5">
                          {(
                            [
                              ["blue", "bg-blue-600"],
                              ["emerald", "bg-emerald-600"],
                              ["violet", "bg-violet-600"],
                              ["cyan", "bg-cyan-600"],
                              ["amber", "bg-amber-600"],
                            ] as [AccentPreset, string][]
                          ).map(([acc, bgCls]) => (
                            <Tooltip key={acc} content={acc.toUpperCase()} side="top">
                              <button
                                type="button"
                                aria-label={acc}
                                onClick={() => setAccent(acc)}
                                className={`h-5 w-5 rounded-full ${bgCls} ${
                                  accent === acc ? "ring-2 ring-foreground ring-offset-2 ring-offset-card" : ""
                                }`}
                              />
                            </Tooltip>
                          ))}
                        </div>
                      </div>

                      {/* Text Size sm | md | lg | xl */}
                      <div className="flex items-center justify-between">
                        <span className="khmer-safe text-xs font-medium text-muted-fg">{tr("Text Size")}</span>
                        <div className="inline-flex rounded-lg border border-border bg-muted p-0.5">
                          {(["sm", "md", "lg", "xl"] as TextSizeScale[]).map((sz) => (
                            <button
                              key={sz}
                              type="button"
                              onClick={() => setTextSize(sz)}
                              className={`rounded-md px-2 py-0.5 text-[11px] font-semibold uppercase ${
                                textSize === sz ? "bg-card text-foreground shadow-xs" : "text-muted-fg"
                              }`}
                            >
                              {sz}
                            </button>
                          ))}
                        </div>
                      </div>
                    </div>

                    <div className="mt-2 space-y-1">
                      <button
                        type="button"
                        onClick={toggleFullscreen}
                        className="khmer-safe flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium text-foreground hover:bg-card-hover"
                      >
                        <Maximize2 className="h-3.5 w-3.5 text-muted-fg" />
                        {tr("Toggle Fullscreen")}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setUserOpen(false);
                          router.push("/account");
                        }}
                        className="khmer-safe flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium text-foreground hover:bg-card-hover"
                      >
                        <ShieldCheck className="h-3.5 w-3.5 text-primary" />
                        {tr("My Account")}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setUserOpen(false);
                          logout();
                        }}
                        className="khmer-safe flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium text-danger hover:bg-danger-soft"
                      >
                        <LogOut className="h-3.5 w-3.5" />
                        {tr("Sign Out")}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <Link
                href="/login"
                className="khmer-safe rounded-full bg-primary px-3.5 py-1.5 text-xs font-semibold text-primary-fg shadow-xs hover:opacity-90"
              >
                {tr("Sign In")}
              </Link>
            )}
          </div>
        </header>

        {/* Main Workspace Container */}
        <main className="mx-auto w-full max-w-[1600px] flex-1 p-4 sm:p-6">{children}</main>
      </div>

      {/* Ctrl+K Global Search Command Palette Modal */}
      <Modal
        open={cmdOpen}
        onClose={() => setCmdOpen(false)}
        title="Command Palette"
        subtitle="Jump to any operational workspace, booking screen, report, or setting"
        size="md"
      >
        <div className="space-y-3">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-fg" />
            <input
              autoFocus
              value={cmdQuery}
              onChange={(e) => setCmdQuery(e.target.value)}
              placeholder={tr("Search workspaces, departures, reports, or settings...")}
              className="khmer-safe w-full rounded-xl border border-border bg-muted/50 py-2 pl-9 pr-3 text-sm text-foreground placeholder:text-muted-fg focus:border-primary focus:outline-none"
            />
          </div>
          <div className="max-h-80 divide-y divide-border overflow-y-auto rounded-xl border border-border">
            {commandItems.map((item) => (
              <button
                key={item.href}
                type="button"
                onClick={() => {
                  setCmdOpen(false);
                  setCmdQuery("");
                  router.push(item.href);
                }}
                className="khmer-safe flex w-full items-center justify-between px-4 py-2.5 text-left hover:bg-card-hover"
              >
                <div>
                  <p className="text-sm font-semibold text-foreground">{tr(item.label)}</p>
                  <p className="text-xs text-muted-fg">{item.sub}</p>
                </div>
                <span className="rounded bg-muted px-2 py-0.5 font-mono text-[11px] text-muted-fg">
                  {item.href}
                </span>
              </button>
            ))}
          </div>
        </div>
      </Modal>
    </div>
  );
}

function NavItem({
  href,
  active,
  icon,
  label,
  collapsed,
}: {
  href: string;
  active: boolean;
  icon: React.ReactNode;
  label: string;
  collapsed: boolean;
}) {
  return (
    <Tooltip content={collapsed ? label : undefined} side="right">
      <Link
        href={href}
        aria-label={label}
        className={`khmer-safe flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors ${
          active
            ? "bg-primary text-primary-fg shadow-xs"
            : "text-muted-fg hover:bg-card-hover hover:text-foreground"
        } ${collapsed ? "justify-center" : ""}`}
      >
        <span className="shrink-0">{icon}</span>
        {!collapsed && <span className="break-words leading-snug">{label}</span>}
      </Link>
    </Tooltip>
  );
}
