import kmLocale from "@/lib/locales/km.json";
import zhLocale from "@/lib/locales/zh.json";

export type Locale = "en" | "km" | "zh";

const DICT_BY_LOCALE: Record<"km" | "zh", Record<string, string>> = {
  km: kmLocale as Record<string, string>,
  zh: zhLocale as Record<string, string>,
};

export function translate(key: string, locale: Locale = "en"): string {
  if (!key) return "";
  if (locale === "en") return key;
  const dict = DICT_BY_LOCALE[locale];
  if (!dict) return key;
  const trimmed = key.trim();
  if (dict[trimmed]) return dict[trimmed];
  const norm = trimmed.toUpperCase().replace(/\s+/g, "_");
  if (dict[norm]) return dict[norm];
  return key;
}

export function tStatus(status: string, locale: Locale = "en"): string {
  if (!status) return "";
  const clean = status.replace(/_/g, " ");
  if (locale === "en") return clean;
  const dict = DICT_BY_LOCALE[locale];
  if (!dict) return clean;
  const upper = status.toUpperCase().replace(/\s+/g, "_");
  if (dict[upper]) return dict[upper];
  if (dict[status]) return dict[status];
  return translate(clean, locale);
}
