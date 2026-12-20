"use client";

export interface ApiErrorShape {
  status: number;
  code: string;
  message: string;
  details?: Record<string, unknown>;
}

const TOKEN_KEY = "obrs_web_access_token";
const REFRESH_KEY = "obrs_web_refresh_token";
const STATION_KEY = "obrs_web_active_station_id";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setStoredTokens(access: string | null, refresh?: string | null): void {
  if (typeof window === "undefined") return;
  if (access) window.localStorage.setItem(TOKEN_KEY, access);
  else window.localStorage.removeItem(TOKEN_KEY);
  if (refresh !== undefined) {
    if (refresh) window.localStorage.setItem(REFRESH_KEY, refresh);
    else window.localStorage.removeItem(REFRESH_KEY);
  }
}

export function getStoredStationId(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(STATION_KEY);
}

export function setStoredStationId(stationId: string | null): void {
  if (typeof window === "undefined") return;
  if (stationId) window.localStorage.setItem(STATION_KEY, stationId);
  else window.localStorage.removeItem(STATION_KEY);
}

export async function apiFetch<T = any>(
  path: string,
  options: RequestInit & { skipAuth?: boolean; idempotencyKey?: string } = {}
): Promise<T> {
  const url = path.startsWith("/api/") || path.startsWith("http") ? path : `/api/v1${path.startsWith("/") ? "" : "/"}${path}`;
  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (!options.skipAuth) {
    const tok = getStoredToken();
    if (tok) headers.set("Authorization", `Bearer ${tok}`);
    const st = getStoredStationId();
    if (st) headers.set("X-Station-Id", st);
  }
  if (options.idempotencyKey) {
    headers.set("Idempotency-Key", options.idempotencyKey);
  }

  let res = await fetch(url, { ...options, headers });

  // Automatic silent refresh on 401 when refresh token exists
  if (res.status === 401 && !options.skipAuth && typeof window !== "undefined" && (!url.includes("/auth/") || url.endsWith("/auth/me"))) {
    const refresh = window.localStorage.getItem(REFRESH_KEY);
    if (refresh) {
      const refRes = await fetch("/api/v1/auth/refresh", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refresh }),
      });
      if (refRes.ok) {
        const refData = await refRes.json();
        setStoredTokens(refData.access_token, refData.refresh_token);
        headers.set("Authorization", `Bearer ${refData.access_token}`);
        res = await fetch(url, { ...options, headers });
      }
    }
  }

  if (!res.ok) {
    let errBody: any = null;
    try {
      errBody = await res.json();
    } catch {
      errBody = null;
    }
    const code = errBody?.error?.code || errBody?.detail?.code || `HTTP_${res.status}`;
    const message =
      errBody?.error?.message ||
      errBody?.detail?.message ||
      (typeof errBody?.detail === "string" ? errBody.detail : `Request failed (${res.status})`);
    const err: ApiErrorShape = { status: res.status, code, message, details: errBody?.error?.details };
    throw err;
  }

  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export async function downloadFile(path: string, filename: string): Promise<void> {
  const url = path.startsWith("/api/") || path.startsWith("http") ? path : `/api/v1${path.startsWith("/") ? "" : "/"}${path}`;
  const headers = new Headers();
  const tok = getStoredToken();
  if (tok) headers.set("Authorization", `Bearer ${tok}`);
  const st = getStoredStationId();
  if (st) headers.set("X-Station-Id", st);

  const res = await fetch(url, { headers });
  if (!res.ok) {
    throw new Error(`Download failed (${res.status})`);
  }
  const blob = await res.blob();
  const objUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = objUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(objUrl);
}

export function formatMoney(amount: string | number | null | undefined, currency = "USD"): string {
  const num = Number(amount ?? 0);
  if (Number.isNaN(num)) return currency === "KHR" ? "៛0" : "$0.00";
  if (currency === "KHR") {
    return `៛${Math.round(num).toLocaleString("en-US")}`;
  }
  return `$${num.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function formatDualMoney(usdAmount: string | number | null | undefined, rateKhr = 4000): string {
  const num = Number(usdAmount ?? 0);
  if (Number.isNaN(num)) return "$0.00 · ៛0";
  const khr = Math.round(num * rateKhr);
  return `${formatMoney(num, "USD")} · ៛${khr.toLocaleString("en-US")}`;
}

/** Clock time in the operator's zone, so a traveler abroad still reads Cambodian time. */
export function formatClock(iso: string | null | undefined, zone = "Asia/Phnom_Penh"): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: zone });
}

/** Today's date (YYYY-MM-DD) in the operator's zone, moved by a number of days. */
export function localDate(offsetDays = 0, zone = "Asia/Phnom_Penh"): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date(Date.now() + offsetDays * 86400000));
}
