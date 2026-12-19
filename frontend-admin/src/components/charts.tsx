"use client";

import React from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatMoney } from "@/lib/api";

const C = [
  "var(--chart-1)",
  "var(--chart-2)",
  "var(--chart-3)",
  "var(--chart-4)",
  "var(--chart-5)",
];

interface TipProps {
  active?: boolean;
  payload?: { name?: string; value?: number; color?: string }[];
  label?: string;
}

function ChartTip({ active, payload, label, currency = true }: TipProps & { currency?: boolean }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-border bg-card px-3 py-2 text-xs text-foreground shadow-lg">
      {label && <p className="mb-1.5 font-semibold text-foreground">{label}</p>}
      <div className="space-y-1">
        {payload.map((p, i) => (
          <p key={i} className="flex items-center gap-3">
            <span className="h-2 w-2 shrink-0 rounded-full" style={{ background: p.color }} />
            <span className="khmer-safe text-muted-fg">{p.name}</span>
            <span className="ml-auto font-mono font-semibold text-foreground tabular-nums">
              {currency ? formatMoney(p.value ?? 0, "USD") : String(p.value ?? 0)}
            </span>
          </p>
        ))}
      </div>
    </div>
  );
}

export function TrendChart({
  data,
  series,
  xKey = "label",
}: {
  data: Record<string, string | number>[];
  series: { key: string; label: string; color?: string }[];
  xKey?: string;
}) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3 text-xs">
        {series.map((s, i) => {
          const color = s.color || C[i % C.length];
          return (
            <div
              key={s.key}
              className="inline-flex items-center gap-2 rounded-full border border-border bg-muted/40 px-2.5 py-1"
            >
              <span className="h-2 w-2 rounded-full" style={{ background: color }} />
              <span className="khmer-safe font-medium text-foreground">{s.label}</span>
            </div>
          );
        })}
      </div>
      <div className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data} margin={{ left: 4, right: 8, top: 8, bottom: 0 }}>
            <defs>
              {series.map((s, i) => {
                const color = s.color || C[i % C.length];
                return (
                  <linearGradient key={s.key} id={`obrs-g-${s.key}`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor={color} stopOpacity={0.32} />
                    <stop offset="95%" stopColor={color} stopOpacity={0.02} />
                  </linearGradient>
                );
              })}
            </defs>
            <CartesianGrid vertical={false} stroke="rgb(var(--border))" strokeDasharray="3 3" />
            <XAxis
              dataKey={xKey}
              tickLine={false}
              axisLine={false}
              tick={{ fill: "rgb(var(--muted-fg))", fontSize: 11 }}
            />
            <YAxis
              tickLine={false}
              axisLine={false}
              width={56}
              tick={{ fill: "rgb(var(--muted-fg))", fontSize: 11 }}
              tickFormatter={(v) =>
                `$${Intl.NumberFormat("en-US", { notation: "compact" }).format(Number(v) || 0)}`
              }
            />
            <Tooltip content={<ChartTip />} />
            {series.map((s, i) => {
              const color = s.color || C[i % C.length];
              return (
                <Area
                  key={s.key}
                  type="monotone"
                  dataKey={s.key}
                  name={s.label}
                  stroke={color}
                  strokeWidth={2.25}
                  dot={false}
                  activeDot={{ r: 4, strokeWidth: 2, stroke: "rgb(var(--card))" }}
                  fill={`url(#obrs-g-${s.key})`}
                />
              );
            })}
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export function Donut({
  data,
  centre,
  sub,
}: {
  data: { name: string; value: number; color?: string }[];
  centre: string;
  sub: string;
}) {
  const empty = data.length === 0 || data.every((d) => Number(d.value) === 0);
  const total = data.reduce((sum, d) => sum + (Number(d.value) || 0), 0);
  const colored = data.map((d, i) => ({
    ...d,
    value: Number(d.value) || 0,
    color: d.color || C[i % C.length],
    pct: total > 0 ? Math.round(((Number(d.value) || 0) / total) * 100) : 0,
  }));

  return (
    <div className="flex flex-wrap items-center justify-center gap-5">
      <div className="relative h-44 w-44 shrink-0">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={empty ? [{ name: "none", value: 1, color: "rgb(var(--border))" }] : colored}
              dataKey="value"
              nameKey="name"
              innerRadius={56}
              outerRadius={78}
              paddingAngle={empty ? 0 : 2.5}
              stroke="none"
            >
              {(empty ? [{ color: "rgb(var(--border))" }] : colored).map((d, i) => (
                <Cell key={i} fill={d.color} />
              ))}
            </Pie>
            {!empty && <Tooltip content={<ChartTip />} />}
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 grid place-items-center px-4 text-center">
          <div>
            <p className="text-base font-bold tracking-tight text-foreground tabular-nums">{centre}</p>
            <p className="khmer-safe text-[11px] font-medium text-muted-fg">{sub}</p>
          </div>
        </div>
      </div>

      <ul className="w-full min-w-44 flex-1 space-y-3 text-xs">
        {colored.map((d) => (
          <li key={d.name} className="space-y-1">
            <div className="flex items-center gap-2">
              <span className="h-2.5 w-2.5 shrink-0 rounded-xs" style={{ background: d.color }} />
              <span className="khmer-safe truncate font-medium text-foreground">{d.name}</span>
              <span className="ml-auto font-mono font-semibold text-foreground tabular-nums">
                {formatMoney(d.value, "USD")}
              </span>
              <span className="w-9 text-right font-mono text-[11px] text-muted-fg tabular-nums">
                {d.pct}%
              </span>
            </div>
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
              <div
                className="h-full rounded-full transition-all"
                style={{ width: `${d.pct}%`, background: d.color }}
              />
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
