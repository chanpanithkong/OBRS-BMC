"use client";

import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import {
  apiFetch,
  getStoredStationId,
  getStoredToken,
  setStoredStationId,
  setStoredTokens,
} from "@/lib/api";
import { Locale, translate, tStatus } from "@/lib/i18n";

export type ThemeMode = "light" | "dark";
export type AccentPreset = "blue" | "emerald" | "violet" | "cyan" | "amber";
export type TextSizeScale = "sm" | "md" | "lg" | "xl";

export interface StationItem {
  id: string;
  code: string;
  display_name: string;
  display_name_km?: string | null;
  boarding_address: string;
  boarding_address_km?: string | null;
  zone: string;
  retired?: boolean;
}

export interface OperatorInfo {
  id: string;
  operator_code: string;
  display_name: string;
  display_name_km?: string | null;
  default_zone: string;
  sales_enabled: boolean;
  base_currency: string;
  secondary_currency: string;
  exchange_rate_khr: string;
  tax_rate_pct: string;
  hold_ttl_seconds: number;
  phone?: string | null;
  email?: string | null;
  address?: string | null;
}

export interface AuthContextValue {
  loading: boolean;
  authenticated: boolean;
  principalType: "staff" | "passenger" | "guest" | null;
  roleCode: string;
  mfaVerified: boolean;
  user: any | null;
  operator: OperatorInfo | null;
  stations: StationItem[];
  assignedStationIds: string[];
  activeStationId: string | null;
  activeStation: StationItem | null;
  permissions: Record<string, Record<string, boolean>>;
  locale: Locale;
  theme: ThemeMode;
  accent: AccentPreset;
  textSize: TextSizeScale;
  setLocale: (loc: Locale) => void;
  setTheme: (t: ThemeMode) => void;
  setAccent: (a: AccentPreset) => void;
  setTextSize: (s: TextSizeScale) => void;
  setActiveStationId: (id: string) => void;
  tr: (key: string) => string;
  trStatus: (status: string) => string;
  can: (moduleCode: string, action?: string) => boolean;
  refreshProfile: () => Promise<void>;
  applyAuthResponse: (data: any) => void;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const PUBLIC_PASSENGER_PATHS = [
  "/",
  "/login",
  "/search",
  "/seats",
  "/checkout/quote",
  "/checkout/pay",
  "/my-trips",
  "/my-trips/change",
  "/ticket",
];

export function isPublicPassengerPath(pathname: string): boolean {
  const stripped = pathname.replace(/^\/(en|km)(?=\/|$)/, "") || "/";
  return PUBLIC_PASSENGER_PATHS.some((p) => (p === "/" ? stripped === "/" : stripped === p || stripped.startsWith(`${p}/`)));
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname() || "/";

  const [loading, setLoading] = useState(true);
  const [principalType, setPrincipalType] = useState<"staff" | "passenger" | "guest" | null>(null);
  const [roleCode, setRoleCode] = useState<string>("");
  const [mfaVerified, setMfaVerified] = useState(false);
  const [user, setUser] = useState<any | null>(null);
  const [operator, setOperator] = useState<OperatorInfo | null>(null);
  const [stations, setStations] = useState<StationItem[]>([]);
  const [assignedStationIds, setAssignedStationIds] = useState<string[]>([]);
  const [activeStationId, setActiveStationIdState] = useState<string | null>(null);
  const [permissions, setPermissions] = useState<Record<string, Record<string, boolean>>>({});

  const [locale, setLocaleState] = useState<Locale>("en");
  const [theme, setThemeState] = useState<ThemeMode>("light");
  const [accent, setAccentState] = useState<AccentPreset>("blue");
  const [textSize, setTextSizeState] = useState<TextSizeScale>("md");

  useEffect(() => {
    if (typeof window === "undefined") return;
    const savedLoc = window.localStorage.getItem("obrs_locale") as Locale | null;
    if (savedLoc === "en" || savedLoc === "km") setLocaleState(savedLoc);
    const savedTheme = window.localStorage.getItem("obrs_theme") as ThemeMode | null;
    if (savedTheme === "light" || savedTheme === "dark") setThemeState(savedTheme);
    const savedAccent = window.localStorage.getItem("obrs_accent") as AccentPreset | null;
    if (savedAccent) setAccentState(savedAccent);
    const savedSize = window.localStorage.getItem("obrs_text_size") as TextSizeScale | null;
    if (savedSize) setTextSizeState(savedSize);
  }, []);

  // Also detect /km/... URL prefix per SRS Section 14.3
  useEffect(() => {
    if (pathname.startsWith("/km/") || pathname === "/km") {
      setLocaleState("km");
    } else if (pathname.startsWith("/en/") || pathname === "/en") {
      setLocaleState("en");
    }
  }, [pathname]);

  useEffect(() => {
    if (typeof document === "undefined") return;
    const root = document.documentElement;
    root.classList.toggle("dark", theme === "dark");
    root.setAttribute("data-accent", accent);
    root.setAttribute("data-text-size", textSize);
    root.setAttribute("lang", locale);
    root.setAttribute("data-locale", locale);
  }, [theme, accent, textSize, locale]);

  const setLocale = useCallback((loc: Locale) => {
    setLocaleState(loc);
    if (typeof window !== "undefined") window.localStorage.setItem("obrs_locale", loc);
  }, []);

  const setTheme = useCallback((t: ThemeMode) => {
    setThemeState(t);
    if (typeof window !== "undefined") window.localStorage.setItem("obrs_theme", t);
  }, []);

  const setAccent = useCallback((a: AccentPreset) => {
    setAccentState(a);
    if (typeof window !== "undefined") window.localStorage.setItem("obrs_accent", a);
  }, []);

  const setTextSize = useCallback((s: TextSizeScale) => {
    setTextSizeState(s);
    if (typeof window !== "undefined") window.localStorage.setItem("obrs_text_size", s);
  }, []);

  const setActiveStationId = useCallback((id: string) => {
    setActiveStationIdState(id);
    setStoredStationId(id);
  }, []);

  const hydrateFromMe = useCallback((data: any) => {
    setPrincipalType(data.principal_type || "staff");
    setRoleCode(data.role_code || data.user?.role_code || "PAX");
    setMfaVerified(Boolean(data.mfa_verified));
    setUser(data.user || null);
    setOperator(data.operator || null);
    setPermissions(data.permissions || {});
    const stList: StationItem[] = data.stations || [];
    setStations(stList);
    setAssignedStationIds(data.assigned_station_ids || []);
    const storedSt = getStoredStationId();
    const chosen =
      (storedSt && stList.some((s) => s.id === storedSt) ? storedSt : null) ||
      data.active_station_id ||
      data.assigned_station_ids?.[0] ||
      stList[0]?.id ||
      null;
    setActiveStationIdState(chosen);
    if (chosen) setStoredStationId(chosen);
  }, []);

  const applyAuthResponse = useCallback(
    (data: any) => {
      if (data.access_token) {
        setStoredTokens(data.access_token, data.refresh_token || null);
      }
      hydrateFromMe({
        ...data,
        role_code: data.user?.role_code || "PAX",
      });
    },
    [hydrateFromMe]
  );

  const refreshProfile = useCallback(async () => {
    const tok = getStoredToken();
    if (!tok) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const me = await apiFetch("/auth/me");
      hydrateFromMe(me);
    } catch {
      setStoredTokens(null, null);
      setUser(null);
      setPrincipalType(null);
      setRoleCode("");
      setPermissions({});
    } finally {
      setLoading(false);
    }
  }, [hydrateFromMe]);

  useEffect(() => {
    refreshProfile();
  }, [refreshProfile]);

  useEffect(() => {
    if (loading) return;
    if (!user && !isPublicPassengerPath(pathname)) {
      router.replace("/login");
    }
  }, [loading, user, pathname, router]);

  const logout = useCallback(async () => {
    try {
      await apiFetch("/auth/logout", { method: "POST" });
    } catch {
      // ignore
    }
    setStoredTokens(null, null);
    setUser(null);
    setPrincipalType(null);
    setRoleCode("");
    setPermissions({});
    router.push("/login");
  }, [router]);

  const tr = useCallback((key: string) => translate(key, locale), [locale]);
  const trStatus = useCallback((st: string) => tStatus(st, locale), [locale]);

  const can = useCallback(
    (moduleCode: string, action = "view"): boolean => {
      if (!user) return false;
      if (roleCode === "SYS") return true;
      const mod = permissions[moduleCode.toUpperCase()];
      if (!mod) return false;
      if (mod[action]) return true;
      if ((action === "approve" || action === "void" || action === "export") && mod.manage) return true;
      return false;
    },
    [user, roleCode, permissions]
  );

  const activeStation = useMemo(
    () => stations.find((s) => s.id === activeStationId) || stations[0] || null,
    [stations, activeStationId]
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      loading,
      authenticated: Boolean(user),
      principalType,
      roleCode,
      mfaVerified,
      user,
      operator,
      stations,
      assignedStationIds,
      activeStationId,
      activeStation,
      permissions,
      locale,
      theme,
      accent,
      textSize,
      setLocale,
      setTheme,
      setAccent,
      setTextSize,
      setActiveStationId,
      tr,
      trStatus,
      can,
      refreshProfile,
      applyAuthResponse,
      logout,
    }),
    [
      loading,
      user,
      principalType,
      roleCode,
      mfaVerified,
      operator,
      stations,
      assignedStationIds,
      activeStationId,
      activeStation,
      permissions,
      locale,
      theme,
      accent,
      textSize,
      setLocale,
      setTheme,
      setAccent,
      setTextSize,
      setActiveStationId,
      tr,
      trStatus,
      can,
      refreshProfile,
      applyAuthResponse,
      logout,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
