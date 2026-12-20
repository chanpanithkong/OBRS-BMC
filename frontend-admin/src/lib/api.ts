"use client";

export interface ApiErrorShape {
  status: number;
  code: string;
  message: string;
  details?: Record<string, unknown>;
}

const TOKEN_KEY = "obrs_admin_access_token";
const REFRESH_KEY = "obrs_admin_refresh_token";
const STATION_KEY = "obrs_admin_active_station_id";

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

/** Every record of a list. The API returns at most 200 per request, so larger lists are read page by page. */
export async function fetchAll<T = any>(path: string, maxPages = 10): Promise<T[]> {
  const join = path.includes("?") ? "&" : "?";
  const first = await apiFetch(`${path}${join}page=1&page_size=200`);
  const pages = Math.min(Math.ceil((first.total || 0) / 200), maxPages);
  const rest = await Promise.all(
    Array.from({ length: Math.max(pages - 1, 0) }, (_, i) => apiFetch(`${path}${join}page=${i + 2}&page_size=200`))
  );
  return [first, ...rest].flatMap((r) => r.items || []);
}

/** Stations, routes, stops and current departures: the timetable facts any staff desk may read. */
export async function fetchDeskReference(): Promise<{ stations: any[]; routes: any[]; stop_calls: any[]; trips: any[] }> {
  return apiFetch("/desk-reference");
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
