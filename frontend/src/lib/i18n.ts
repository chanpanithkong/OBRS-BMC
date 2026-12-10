import kmLocale from "@/lib/locales/km.json";

export type Locale = "en" | "km";

const KM_DICT: Record<string, string> = kmLocale as Record<string, string>;

export function translate(key: string, locale: Locale = "en"): string {
  if (!key) return "";
  if (locale === "en") return key;
  const trimmed = key.trim();
  if (KM_DICT[trimmed]) return KM_DICT[trimmed];
  const norm = trimmed.toUpperCase().replace(/\s+/g, "_");
  if (KM_DICT[norm]) return KM_DICT[norm];
  return key;
}

export function tStatus(status: string, locale: Locale = "en"): string {
  if (!status) return "";
  const clean = status.replace(/_/g, " ");
  if (locale === "en") return clean;
  const upper = status.toUpperCase().replace(/\s+/g, "_");
  if (KM_DICT[upper]) return KM_DICT[upper];
  if (KM_DICT[status]) return KM_DICT[status];
  return translate(clean, locale);
}
