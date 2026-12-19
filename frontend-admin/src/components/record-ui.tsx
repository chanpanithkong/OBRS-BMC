"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Armchair,
  Building2,
  Bus,
  CalendarDays,
  Check,
  CreditCard,
  Eye,
  EyeOff,
  Layers,
  Link2,
  MapPin,
  Minus,
  Plus,
  Route as RouteIcon,
  Ticket,
  User,
  X,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { ChoiceInput, readableCode } from "@/components/choice-input";
import { Badge, Input, Select, statusToTone } from "@/components/ui";
import { apiFetch, formatMoney } from "@/lib/api";
import { OPS_BY_SLUG, OpsFieldSpec } from "@/lib/ops-catalog";

/* ─── Linked records ─── */

/** Which list each "..._id" column points to. */
export const REF_KIND: Record<string, string> = {
  account_id: "accounts",
  actor_id: "staff",
  agent_id: "staff",
  approved_by: "staff",
  booking_id: "bookings",
  booking_item_id: "booking-items",
  calendar_id: "calendars",
  call_id: "stop-calls",
  cancellation_id: "cancellations",
  cashier_id: "staff",
  contact_id: "contacts",
  default_station_id: "stations",
  device_assignment_id: "device-assignments",
  end_call_id: "stop-calls",
  exchange_id: "exchanges",
  from_call_id: "stop-calls",
  guest_booking_id: "bookings",
  hold_id: "holds",
  incident_id: "incidents",
  intent_id: "payment-intents",
  item_id: "booking-items",
  layout_id: "layouts",
  new_hold_id: "holds",
  new_vehicle_id: "vehicles",
  old_item_id: "booking-items",
  old_vehicle_id: "vehicles",
  operator_id: "operators",
  owner_id: "staff",
  passenger_id: "accounts",
  policy_id: "policies",
  quote_id: "quotes",
  requested_by: "staff",
  reversal_of: "cash-movements",
  settlement_id: "settlements",
  reviewed_by: "staff",
  route_id: "routes",
  seat_id: "seats",
  shift_id: "shifts",
  staff_id: "staff",
  start_call_id: "stop-calls",
  station_id: "stations",
  ticket_id: "tickets",
  to_call_id: "stop-calls",
  traveler_id: "travelers",
  trip_id: "trips",
  vehicle_id: "vehicles",
};

export type RecordLabels = Record<string, Record<string, string>>;

/** Names that are still on their way, so a code is not flashed before the name appears. */
const LOADING: RecordLabels = {};

const UUID_INSIDE = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/gi;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Ask the API for names. Kinds this role may not view are simply missing from the answer. */
export async function fetchLabels(refs: Record<string, string[]>): Promise<RecordLabels> {
  const body: Record<string, string[]> = {};
  for (const [kind, ids] of Object.entries(refs)) {
    const unique = Array.from(new Set(ids)).slice(0, 200);
    if (unique.length) body[kind] = unique;
  }
  if (Object.keys(body).length === 0) return {};
  return apiFetch("/record-labels", { method: "POST", body: JSON.stringify({ refs: body }) }).catch(() => ({}));
}

/** Names for every linked record in the given rows. */
export function useRecordLabels(rows: any[]): RecordLabels {
  const [labels, setLabels] = useState<RecordLabels>(LOADING);
  useEffect(() => {
    let current = true;
    setLabels(LOADING);
    const refs: Record<string, string[]> = {};
    const collect = (node: any) => {
      for (const [key, value] of Object.entries(node || {})) {
        const kind = REF_KIND[key];
        if (value && typeof value === "object") collect(value);
        else if (kind && typeof value === "string" && UUID.test(value)) (refs[kind] ||= []).push(value);
      }
    };
    rows.forEach(collect);
    fetchLabels(refs).then((found) => {
      if (current) setLabels(found);
    });
    return () => {
      current = false;
    };
  }, [rows]);
  return labels;
}

const KIND_ICON: Record<string, React.ComponentType<{ className?: string }>> = {
  accounts: User,
  "booking-items": Ticket,
  bookings: Ticket,
  calendars: CalendarDays,
  layouts: Layers,
  operators: Building2,
  "payment-intents": CreditCard,
  routes: RouteIcon,
  seats: Armchair,
  staff: User,
  stations: MapPin,
  "stop-calls": MapPin,
  tickets: Ticket,
  travelers: User,
  trips: Bus,
  vehicles: Bus,
};

export function RecordLink({ kind, id, labels }: { kind: string; id: string; labels: RecordLabels }) {
  const { can, tr } = useAuth();
  const Icon = KIND_ICON[kind] || Link2;
  const label = labels[kind]?.[id];
  const meta = OPS_BY_SLUG[kind];
  const content = (
    <>
      <Icon className="h-3.5 w-3.5 shrink-0 opacity-70" />
      {labels === LOADING ? (
        <span className="h-3 w-20 animate-pulse rounded bg-muted" />
      ) : (
        <span className="truncate">{label || `${tr("Ref")} ${id.slice(0, 6)}`}</span>
      )}
    </>
  );
  const base = "khmer-safe inline-flex max-w-[240px] items-center gap-1.5 text-xs font-medium";
  if (!meta || !can(meta.moduleCode, "view")) return <span className={`${base} text-foreground`}>{content}</span>;
  return (
    <Link href={`/ops/${kind}/${id}`} title={label} className={`${base} text-primary hover:underline`}>
      {content}
    </Link>
  );
}

/* ─── Values ─── */

const MONEY_KEYS = new Set([
  "amount", "counted", "credit", "debit", "discount", "expected", "fare", "fare_delta", "fee", "opening_float",
  "penalty", "refundable_amount", "subtotal", "tax", "total", "variance",
]);
const LOCALE_NAMES: Record<string, string> = { en: "English", km: "ភាសាខ្មែរ", zh: "中文" };
const INTL_LOCALE: Record<string, string> = { en: "en-GB", km: "km-KH", zh: "zh-CN" };
export const WEEKDAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"];
const WEEKDAY_LABEL: Record<string, string> = {
  MON: "Mon", TUE: "Tue", WED: "Wed", THU: "Thu", FRI: "Fri", SAT: "Sat", SUN: "Sun",
};

export function formatWhen(value: string, locale: string): string {
  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(value);
  const moment = new Date(dateOnly ? `${value}T00:00:00` : value);
  if (Number.isNaN(moment.getTime())) return value;
  return new Intl.DateTimeFormat(
    INTL_LOCALE[locale] || "en-GB",
    dateOnly ? { dateStyle: "medium" } : { dateStyle: "medium", timeStyle: "short" }
  ).format(moment);
}

const KEY_NAMES: Record<string, string> = {
  boarding_address_km: "Khmer Address",
  col_no: "Column",
  display_name_km: "Khmer Name",
  distance_km: "Distance (km)",
  exchange_rate_khr: "KHR Rate",
  full_name_km: "Khmer Name",
  hold_ttl_seconds: "Seat Hold Time (seconds)",
  mfa_verified: "2FA Verified",
  name_display: "Traveler Name",
  opaque_credential: "QR Code Value",
  rate_snapshot: "KHR Rate",
  row_count: "Rows",
  row_no: "Row",
  tax_rate_pct: "Tax Rate (%)",
  totp_enabled: "2FA Enabled",
};

export function humanizeKey(key: string): string {
  if (KEY_NAMES[key]) return KEY_NAMES[key];
  const words = key.replace(/_(id|at|code)$/, "").replace(/_/g, " ").trim();
  return words.replace(/\b\w/g, (c) => c.toUpperCase());
}

const Dash = () => <span className="text-muted-fg">—</span>;

export function YesNo({ value }: { value: boolean }) {
  const { tr } = useAuth();
  const Icon = value ? Check : X;
  return (
    <span
      className={`khmer-safe inline-flex items-center gap-1 text-xs font-medium ${value ? "text-success" : "text-muted-fg"}`}
    >
      <Icon className="h-3.5 w-3.5" />
      {tr(value ? "Yes" : "No")}
    </span>
  );
}

function WeekdayChips({ value }: { value: string }) {
  const { tr } = useAuth();
  const on = new Set(value.toUpperCase().split(/[,\s]+/));
  return (
    <span className="inline-flex gap-1">
      {WEEKDAYS.map((d) => (
        <span
          key={d}
          className={`khmer-safe rounded-md px-1.5 py-0.5 text-[11px] font-semibold ${
            on.has(d) ? "bg-accent text-primary" : "text-muted-fg/50 line-through"
          }`}
        >
          {tr(WEEKDAY_LABEL[d])}
        </span>
      ))}
    </span>
  );
}

/** Any value from the API in a form a person can read. Never prints raw JSON or a bare UUID for a known link. */
export function RecordValue({
  name,
  value,
  row = {},
  labels,
  kind,
  depth = 0,
}: {
  name: string;
  value: any;
  row?: any;
  labels: RecordLabels;
  kind?: string;
  depth?: number;
}) {
  const { tr, trStatus, locale } = useAuth();
  if (value === null || value === undefined || value === "") return <Dash />;
  if (typeof value === "boolean") return <YesNo value={value} />;

  if (Array.isArray(value)) {
    if (value.length === 0) return <span className="khmer-safe text-xs text-muted-fg">{tr("None")}</span>;
    if (value.every((v) => typeof v !== "object" || v === null)) {
      return (
        <span className="flex flex-wrap gap-1">
          {value.map((v, i) => (
            <Badge key={i}>{readableCode(String(v))}</Badge>
          ))}
        </span>
      );
    }
    return <RecordTable name={name} rows={value} labels={labels} depth={depth} />;
  }
  if (typeof value === "object") {
    // Inside a snapshot, an id that leads nowhere tells the reader nothing
    const entries = Object.entries(value).filter(([k, v]) => REF_KIND[k] || !(UUID.test(String(v)) || /digest$/.test(k)));
    if (entries.length === 0) return <span className="khmer-safe text-xs text-muted-fg">{tr("None")}</span>;
    return (
      <span className="block space-y-1.5">
        {entries.map(([k, v]) => (
          <span key={k} className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 text-xs">
            <span className="khmer-safe text-muted-fg">{tr(humanizeKey(k))}</span>
            <span className="min-w-0 break-words text-right font-medium text-foreground">
              <RecordValue name={k} value={v} row={value} labels={labels} depth={depth + 1} />
            </span>
          </span>
        ))}
      </span>
    );
  }

  const full = String(value);
  // Long ids inside references and file names are cut to the part people can compare; the tooltip has the rest
  const text = UUID.test(full) ? full : full.replace(UUID_INSIDE, (id) => id.slice(0, 6));
  if (name === "reason_text" && /^[A-Z]+(_[A-Z]+)+$/.test(text)) {
    return <span className="khmer-safe text-xs">{tr(readableCode(text))}</span>;
  }
  if (REF_KIND[name] && UUID.test(text)) return <RecordLink kind={REF_KIND[name]} id={text} labels={labels} />;
  if (name === "weekdays") return <WeekdayChips value={text} />;
  if (name === "locale") return <span className="text-xs">{LOCALE_NAMES[text] || text}</span>;
  if (kind === "money" || MONEY_KEYS.has(name)) {
    return <span className="font-semibold tabular-nums">{formatMoney(text, row.currency || "USD")}</span>;
  }
  if (kind === "date" || /^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}.*)?$/.test(text)) {
    return <span className="whitespace-nowrap text-xs tabular-nums">{formatWhen(text, locale)}</span>;
  }
  if (name === "redeemed_count" && Number(row.max_uses) > 0) {
    const pct = Math.min(100, Math.round((Number(text) / Number(row.max_uses)) * 100));
    return (
      <span className="inline-flex items-center gap-2 text-xs tabular-nums">
        <span className="h-1.5 w-16 overflow-hidden rounded-full bg-muted">
          <span className="block h-full rounded-full bg-primary" style={{ width: `${pct}%` }} />
        </span>
        {text} / {row.max_uses}
      </span>
    );
  }
  if (kind === "badge" || name === "status" || name === "state_code" || /_(code|type|state|outcome)$/.test(name) && /^[A-Z_]{4,}$/.test(text)) {
    return (
      <Badge tone={statusToTone(text)} dot={kind === "badge"}>
        {tr(readableCode(trStatus(text)))}
      </Badge>
    );
  }
  const actor = /^(staff|passenger|guest|system|worker):(.+)$/.exec(text);
  if (actor && /(_ref|_by)$/.test(name)) {
    return (
      <span className="khmer-safe inline-flex items-center gap-1.5 text-xs" title={full}>
        <User className="h-3.5 w-3.5 shrink-0 opacity-70" />
        <span className="break-all">{actor[2]}</span>
      </span>
    );
  }
  if (UUID.test(text)) {
    return (
      <span className="font-mono text-xs text-muted-fg" title={full}>
        {text.slice(0, 8)}
      </span>
    );
  }
  if (kind === "code") {
    return (
      <span className="font-mono text-xs font-semibold text-primary" title={full}>
        {text.length > 26 ? `${text.slice(0, 24)}…` : text}
      </span>
    );
  }
  return (
    <span className="khmer-safe break-words text-xs" title={text === full ? undefined : full}>
      {/(reason|note)/.test(name) ? tr(text) : text}
    </span>
  );
}

function RecordTable({ name, rows, labels, depth }: { name: string; rows: any[]; labels: RecordLabels; depth: number }) {
  const { tr } = useAuth();
  const [all, setAll] = useState(false);
  const objects = rows.map((r) => (typeof r === "object" && r !== null ? r : { [name]: r }));
  const columns = Array.from(new Set(objects.flatMap((r) => Object.keys(r)))).slice(0, 8);
  const shown = all ? objects : objects.slice(0, 5);
  if (depth > 1) return <span className="khmer-safe text-xs">{`${rows.length} ${tr("items")}`}</span>;
  return (
    <span className="block overflow-x-auto">
      <table className="w-full text-left text-xs">
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c} className="khmer-safe whitespace-nowrap border-b border-border px-2 py-1.5 font-semibold text-muted-fg">
                {tr(humanizeKey(c))}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {shown.map((r, i) => (
            <tr key={i}>
              {columns.map((c) => (
                <td key={c} className="px-2 py-1.5 align-top">
                  <RecordValue name={c} value={r[c]} row={r} labels={labels} depth={depth + 2} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {objects.length > 5 && (
        <button
          type="button"
          onClick={() => setAll((v) => !v)}
          className="khmer-safe mt-2 text-xs font-semibold text-primary hover:underline"
        >
          {all ? tr("Show less") : `${tr("Show all")} (${objects.length})`}
        </button>
      )}
    </span>
  );
}

/* ─── Form controls ─── */

const TIME_ZONES = [
  { value: "Asia/Phnom_Penh", label: "Cambodia (Phnom Penh)" },
  { value: "Asia/Bangkok", label: "Thailand (Bangkok)" },
  { value: "Asia/Ho_Chi_Minh", label: "Vietnam (Ho Chi Minh City)" },
  { value: "Asia/Vientiane", label: "Laos (Vientiane)" },
];

function NumberStepper({
  value,
  onChange,
  step,
  min,
  unit,
  required,
  placeholder,
}: {
  value: string;
  onChange: (v: string) => void;
  step: number;
  min?: number;
  unit?: string;
  required?: boolean;
  placeholder?: string;
}) {
  const { tr } = useAuth();
  const move = (by: number) => {
    const next = Math.round((Number(value || 0) + by) * 100) / 100;
    onChange(String(min !== undefined ? Math.max(min, next) : next));
  };
  const button =
    "flex h-[42px] w-11 shrink-0 items-center justify-center rounded-lg border border-border bg-card text-foreground hover:bg-card-hover focus:outline-none focus:ring-2 focus:ring-primary/30";
  return (
    <div className="flex items-center gap-2">
      <button type="button" aria-label={tr("Decrease")} onClick={() => move(-step)} className={button}>
        <Minus className="h-4 w-4" />
      </button>
      <Input
        type="number"
        step="any"
        min={min}
        required={required}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="text-center tabular-nums"
      />
      <button type="button" aria-label={tr("Increase")} onClick={() => move(step)} className={button}>
        <Plus className="h-4 w-4" />
      </button>
      {unit && <span className="khmer-safe shrink-0 text-xs font-medium text-muted-fg">{tr(unit)}</span>}
    </div>
  );
}

function WeekdayPicker({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const { tr } = useAuth();
  const on = value ? value.toUpperCase().split(/[,\s]+/) : [];
  const set = (days: string[]) => onChange(WEEKDAYS.filter((d) => days.includes(d)).join(","));
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-1.5">
        {WEEKDAYS.map((d) => {
          const active = on.includes(d);
          return (
            <button
              key={d}
              type="button"
              aria-pressed={active}
              onClick={() => set(active ? on.filter((x) => x !== d) : [...on, d])}
              className={`khmer-safe min-h-[42px] min-w-[48px] rounded-lg border px-2 text-xs font-semibold transition-colors ${
                active ? "border-primary bg-primary text-primary-fg" : "border-border bg-card text-muted-fg hover:bg-card-hover"
              }`}
            >
              {tr(WEEKDAY_LABEL[d])}
            </button>
          );
        })}
      </div>
      <div className="flex gap-3 text-xs font-medium text-primary">
        <button type="button" className="khmer-safe hover:underline" onClick={() => set(WEEKDAYS)}>
          {tr("Every day")}
        </button>
        <button type="button" className="khmer-safe hover:underline" onClick={() => set(WEEKDAYS.slice(0, 5))}>
          {tr("Weekdays")}
        </button>
        <button type="button" className="khmer-safe hover:underline" onClick={() => set(WEEKDAYS.slice(4))}>
          {tr("Fri–Sun")}
        </button>
      </div>
    </div>
  );
}

function PasswordInput({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder?: string }) {
  const { tr } = useAuth();
  const [visible, setVisible] = useState(false);
  return (
    <div className="relative">
      <Input
        type={visible ? "text" : "password"}
        autoComplete="new-password"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="pr-11"
      />
      <button
        type="button"
        aria-label={tr(visible ? "Hide password" : "Show password")}
        onClick={() => setVisible((v) => !v)}
        className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-muted-fg hover:text-foreground"
      >
        {visible ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
      </button>
    </div>
  );
}

/** ISO instant → the "YYYY-MM-DDTHH:mm" local form a datetime-local input needs. */
function toLocalInput(value: string): string {
  const moment = new Date(value);
  if (!value || Number.isNaN(moment.getTime())) return "";
  return new Date(moment.getTime() - moment.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

/** The easiest control for a field, used by both the create and the edit form. */
export function FieldControl({
  field,
  value,
  onChange,
  relationOptions = [],
}: {
  field: OpsFieldSpec;
  value: any;
  onChange: (value: any) => void;
  relationOptions?: { value: string; label: string }[];
}) {
  const text = String(value ?? "");
  const options = useMemo(
    () => (field.options || []).map((o) => ({ ...o, label: o.label === o.value ? readableCode(o.label) : o.label })),
    [field.options]
  );
  switch (field.type) {
    case "select":
      return options.length <= 5 ? (
        <ChoiceInput value={text} onChange={onChange} options={options} label={field.label} />
      ) : (
        <Select value={text} onChange={onChange} options={options} />
      );
    case "relation":
      return <Select searchable value={text} onChange={onChange} options={relationOptions} />;
    case "weekdays":
      return <WeekdayPicker value={text} onChange={onChange} />;
    case "timezone": {
      const known = TIME_ZONES.some((z) => z.value === text) || !text;
      return (
        <Select
          value={text}
          onChange={onChange}
          options={known ? TIME_ZONES : [...TIME_ZONES, { value: text, label: text }]}
        />
      );
    }
    case "password":
      return <PasswordInput value={text} onChange={onChange} placeholder={field.placeholder} />;
    case "number":
      return (
        <NumberStepper
          value={text}
          onChange={onChange}
          step={field.step || 1}
          min={field.min}
          unit={field.unit}
          required={field.required}
          placeholder={field.placeholder}
        />
      );
    case "datetime":
      return (
        <Input
          type="datetime-local"
          required={field.required}
          value={toLocalInput(text)}
          // Sent with its offset: the API reads a bare time as UTC, which would move it by seven hours
          onChange={(e) => onChange(e.target.value ? new Date(e.target.value).toISOString() : "")}
        />
      );
    default:
      if (field.suggestions) {
        return (
          <ChoiceInput
            allowOther
            value={text}
            onChange={onChange}
            options={field.suggestions.map((s) => ({ value: s, label: readableCode(s) }))}
            placeholder={field.placeholder}
            label={field.label}
          />
        );
      }
      return (
        <Input
          type={field.type === "date" ? "date" : "text"}
          required={field.required}
          value={text}
          onChange={(e) => onChange(e.target.value)}
          placeholder={field.placeholder}
        />
      );
  }
}
