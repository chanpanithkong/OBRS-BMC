"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  Bus,
  DollarSign,
  QrCode,
  Receipt,
  RefreshCw,
  Ticket,
  TrendingUp,
  Wallet,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { Donut, TrendChart } from "@/components/charts";
import { DashboardContentSkeleton } from "@/components/skeletons";
import { Badge, Button, Section, StatCard, statusToTone, TableEmpty, Tooltip } from "@/components/ui";
import { apiFetch, formatDualMoney, formatMoney } from "@/lib/api";

function greetingKey() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

export default function DashboardPage() {
  const router = useRouter();
  const {
    authenticated,
    principalType,
    roleCode,
    user,
    operator,
    activeStation,
    locale,
    tr,
    trStatus,
  } = useAuth();

  const [data, setData] = useState<any | null>(null);
  const [period, setPeriod] = useState<"today" | "7d" | "mtd" | "ytd">("ytd");
  const [loading, setLoading] = useState(true);

  const loadSummary = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch(`/dashboard/summary?period=${period}`);
      setData(res);
    } catch {
      setData(null);
    } finally {
      setLoading(false);
    }
  }, [period]);

  useEffect(() => {
    if (!authenticated) return;
    if (principalType !== "staff") {
      router.replace("/login");
      return;
    }
    loadSummary();
  }, [authenticated, principalType, router, loadSummary]);

  if (!authenticated || principalType !== "staff") {
    return <DashboardContentSkeleton />;
  }

  if (loading && !data) {
    return <DashboardContentSkeleton />;
  }

  const kpis = data?.kpis || {};
  const rate = Number(data?.operator?.exchange_rate_khr || operator?.exchange_rate_khr || 4000);
  const series: any[] = data?.series || [];
  const channelMix: any[] = data?.channel_mix || [];
  const totalMix = channelMix.reduce((acc, c) => acc + Number(c.amount || 0), 0);
  const translatedMix = channelMix.map((c) => ({
    name: tr(String(c.channel || "WEB")),
    value: Number(c.amount || 0),
  }));

  const grossUsd = Number(kpis.gross_revenue_usd || 0);
  const refundsUsd = Number(kpis.refunds_usd || 0);
  const netCollectionsUsd = Math.max(grossUsd - refundsUsd, 0);

  const openCases = Number(kpis.open_reconciliation_cases || 0);
  const openShifts = Number(kpis.open_cash_shifts || 0);
  const activeHolds = Number(kpis.active_holds || 0);
  const hasAttention = openCases > 0 || openShifts > 0 || activeHolds > 0;

  const dateLocale = locale === "km" ? "km-KH" : locale === "zh" ? "zh-CN" : "en-US";
  const todayFormatted = new Date().toLocaleDateString(dateLocale, {
    weekday: "short",
    month: "short",
    day: "numeric",
  });

  const activeStationLabel =
    locale === "km" && activeStation?.display_name_km
      ? activeStation.display_name_km
      : tr(activeStation?.display_name || "Phnom Penh Central Terminal");

  const operatorLabel =
    locale === "km" && (data?.operator?.display_name_km || operator?.display_name_km)
      ? data?.operator?.display_name_km || operator?.display_name_km
      : tr(data?.operator?.display_name || operator?.display_name || "ICT BMC Mekong Express Lines");

  return (
    <div className="space-y-5">
      {/* GMS-Style Executive Command Header */}
      <div className="relative overflow-hidden rounded-xl border border-border bg-card p-5 shadow-[0_1px_2px_0_rgb(0_0_0/0.04)] sm:p-6">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-16 -top-20 h-64 w-64 rounded-full bg-primary/[0.06] blur-3xl"
        />
        <div className="relative flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2 text-xs text-muted-fg">
              <span className="font-medium text-foreground">{todayFormatted}</span>
              <span>·</span>
              <span className="khmer-safe">{tr(greetingKey())}</span>
              <Badge tone="primary">{roleCode || "STAFF"}</Badge>
              <Badge tone={data?.operator?.sales_enabled !== false ? "success" : "danger"} dot>
                {data?.operator?.sales_enabled !== false ? "Sales Active" : "Sales Suspended"}
              </Badge>
            </div>
            <h1 className="khmer-safe text-2xl font-semibold tracking-tight text-foreground">
              {user?.full_name || user?.email}
            </h1>
            <p className="khmer-safe text-xs text-muted-fg">
              {activeStationLabel} · {operatorLabel} ·{" "}
              <b className="font-mono font-semibold text-foreground tabular-nums">
                $1 = ៛{Math.round(rate).toLocaleString("en-US")}
              </b>
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex h-9 items-stretch rounded-lg border border-border bg-muted/40 p-0.5 shadow-2xs">
              {(["today", "7d", "mtd", "ytd"] as const).map((p) => (
                <Tooltip
                  key={p}
                  content={
                    p === "today"
                      ? tr("Today's KPIs")
                      : p === "7d"
                        ? tr("Last 7 days")
                        : p === "mtd"
                          ? tr("Month to date")
                          : tr("Year to date")
                  }
                  side="bottom"
                >
                  <button
                    type="button"
                    onClick={() => setPeriod(p)}
                    className={`inline-flex cursor-pointer items-center justify-center rounded-md px-3 text-xs font-semibold leading-none transition-all ${
                      period === p
                        ? "bg-primary text-primary-fg shadow-2xs"
                        : "text-muted-fg hover:bg-card hover:text-foreground"
                    }`}
                  >
                    {p.toUpperCase()}
                  </button>
                </Tooltip>
              ))}
            </div>

            <Link href="/ops/counter-sales" className="inline-flex">
              <Button
                variant="primary"
                size="sm"
                className="h-9 !min-h-0 py-0"
                tooltip={tr("Assisted Station Counter Cash Sale")}
                tooltipSide="bottom"
              >
                <Wallet className="h-3.5 w-3.5" />
                {tr("Counter Cash Sale")}
              </Button>
            </Link>
            <Link href="/ops/scans" className="inline-flex">
              <Button
                variant="outline"
                size="sm"
                className="h-9 !min-h-0 py-0"
                tooltip={tr("Connected Gate Boarding Scanner")}
                tooltipSide="bottom"
              >
                <QrCode className="h-3.5 w-3.5" />
                {tr("Gate Scanner")}
              </Button>
            </Link>
            <Link href="/ops/shifts" className="inline-flex">
              <Button
                variant="outline"
                size="sm"
                className="h-9 !min-h-0 py-0"
                tooltip={tr("Cash Shifts & Accounting Export")}
                tooltipSide="bottom"
              >
                {tr("Cash Shifts")}
              </Button>
            </Link>
            <Button
              variant="ghost"
              size="sm"
              className="h-9 w-9 !min-h-0 !px-0 py-0"
              onClick={loadSummary}
              aria-label={tr("Refresh")}
              tooltip={tr("Refresh")}
              tooltipSide="bottom"
            >
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            </Button>
          </div>
        </div>
      </div>

      {/* Compact Action-Required Strip (GMS Style) */}
      {hasAttention && (
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-card px-4 py-2.5 text-xs shadow-2xs">
          <span className="khmer-safe inline-flex items-center gap-1.5 font-semibold text-foreground">
            <AlertTriangle className="h-3.5 w-3.5 text-warning" />
            {tr("Needs Attention")}:
          </span>
          {openCases > 0 && (
            <Link href="/ops/reconciliation-cases">
              <Badge tone="danger" dot className="cursor-pointer hover:opacity-85">
                {`${openCases} ${tr("Reconciliation Cases")}`}
              </Badge>
            </Link>
          )}
          {openShifts > 0 && (
            <Link href="/ops/shifts">
              <Badge tone="warning" dot className="cursor-pointer hover:opacity-85">
                {`${openShifts} ${tr("Cash Shifts")}`}
              </Badge>
            </Link>
          )}
          {activeHolds > 0 && (
            <Link href="/ops/holds">
              <Badge tone="info" dot className="cursor-pointer hover:opacity-85">
                {`${activeHolds} ${tr("Active Holds")}`}
              </Badge>
            </Link>
          )}
        </div>
      )}

      {/* Primary 4-Card KPI Grid (GMS Style) */}
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Link href="/ops/settlements" className="block">
          <StatCard
            label="Gross Collections"
            value={formatMoney(grossUsd, "USD")}
            subvalue={`៛${Number(kpis.gross_revenue_khr || 0).toLocaleString("en-US")}`}
            accent="success"
            icon={<DollarSign className="h-4 w-4" />}
            footer={
              <span className="flex items-center justify-between">
                <span>{tr("Approved Refunds")}</span>
                <b className="font-mono text-foreground tabular-nums">{formatMoney(refundsUsd, "USD")}</b>
              </span>
            }
          />
        </Link>

        <Link href="/reports" className="block">
          <StatCard
            label="Confirmed Revenue"
            value={formatMoney(netCollectionsUsd, "USD")}
            subvalue={`៛${Math.round(netCollectionsUsd * rate).toLocaleString("en-US")}`}
            accent="info"
            icon={<TrendingUp className="h-4 w-4" />}
            footer={
              <span className="flex items-center justify-between">
                <span>{tr("Open Shifts & Cases")}</span>
                <b className="font-mono text-foreground tabular-nums">
                  {openShifts} · {openCases}
                </b>
              </span>
            }
          />
        </Link>

        <Link href="/ops/bookings" className="block">
          <StatCard
            label="Confirmed Bookings"
            value={kpis.confirmed_bookings ?? 0}
            subvalue={`${tr("Active Holds")}: ${activeHolds}`}
            accent="primary"
            icon={<Ticket className="h-4 w-4" />}
            footer={
              <span className="flex items-center justify-between">
                <span>{tr("Issued & Boarded")}</span>
                <b className="font-mono text-foreground tabular-nums">
                  {kpis.boarded_tickets ?? 0} / {kpis.issued_tickets ?? 0}
                </b>
              </span>
            }
          />
        </Link>

        <Link href="/ops/trips" className="block">
          <StatCard
            label="Published Departures"
            value={kpis.published_trips ?? 0}
            subvalue="Shared Web & Counter Inventory"
            accent={openCases > 0 ? "warning" : "success"}
            icon={<Bus className="h-4 w-4" />}
            footer={
              <span className="flex items-center justify-between">
                <span>{tr("Snapshot Cutoff")}</span>
                <b className="font-mono text-foreground tabular-nums">
                  {data?.cutoff_at ? new Date(data.cutoff_at).toLocaleTimeString() : "Live"}
                </b>
              </span>
            }
          />
        </Link>
      </section>

      {/* Analytics Charts Row — Exact GMS Recharts AreaChart + Donut */}
      <div className="grid gap-4 xl:grid-cols-3">
        <Section
          title="Collections vs Refunds by Service Date"
          description="7-day dual-series trend across web and station counter channels (USD)"
          className="xl:col-span-2"
          actions={
            <Link
              href="/reports"
              className="khmer-safe inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
            >
              {tr("Open Report Explorer")} <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          }
        >
          <TrendChart
            data={series}
            xKey="label"
            series={[
              { key: "revenue", label: tr("Confirmed Revenue") },
              { key: "refunds", label: tr("Approved Refunds") },
            ]}
          />
        </Section>

        <Section
          title="Revenue Mix by Sales Channel"
          description="Shared inventory distribution across channels"
          actions={
            <Link
              href="/ops/bookings"
              className="khmer-safe inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
            >
              {tr("All Bookings")} <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          }
        >
          {channelMix.length === 0 ? (
            <TableEmpty message="No confirmed sales recorded yet" />
          ) : (
            <Donut
              data={translatedMix}
              centre={formatMoney(totalMix, "USD")}
              sub={tr("Total")}
            />
          )}
        </Section>
      </div>

      {/* Operations & Finance Bento Row (GMS List Card Pattern) */}
      <div className="grid gap-4 xl:grid-cols-2">
        <Section
          title="Departure Seat-Leg Load Queue"
          description="Live seat occupancy across active intercity departures"
          flush
          actions={
            <Link
              href="/ops/trips"
              className="khmer-safe inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
            >
              {tr("All Trips")} <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          }
        >
          {(data?.departures || []).length === 0 ? (
            <TableEmpty message="No departures scheduled" />
          ) : (
            <ul className="divide-y divide-border">
              {(data?.departures || []).map((d: any) => {
                const pct = Math.min(100, Math.max(0, Number(d.load_percent || 0)));
                return (
                  <li
                    key={d.id}
                    onClick={() => router.push(`/ops/trips/${d.id}`)}
                    className="flex cursor-pointer items-center gap-3 px-5 py-3 text-sm transition-colors hover:bg-muted/35"
                  >
                    <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-accent text-primary">
                      <Bus className="h-4 w-4" />
                    </span>
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-bold text-primary">{d.service_code}</span>
                        <span className="text-xs text-muted-fg tabular-nums">{d.service_date}</span>
                        <Badge tone={statusToTone(d.status)} dot>
                          {trStatus(d.status)}
                        </Badge>
                      </div>
                      <div className="flex items-center gap-2">
                        <div className="h-1.5 max-w-48 flex-1 overflow-hidden rounded-full bg-muted">
                          <div
                            className="h-full rounded-full bg-primary transition-all"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                        <span className="font-mono text-[11px] text-muted-fg tabular-nums">
                          {d.occupied_legs}/{d.sellable_legs}
                        </span>
                      </div>
                    </div>
                    <span className="text-right font-mono text-xs font-bold text-foreground tabular-nums">
                      {pct}%
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </Section>

        <Section
          title="Recent Reservations Feed"
          description="Live web, guest, and assisted counter PNRs"
          flush
          actions={
            <Link
              href="/ops/bookings"
              className="khmer-safe inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
            >
              {tr("All Bookings")} <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          }
        >
          {(data?.recent_bookings || []).length === 0 ? (
            <TableEmpty message="No reservations recorded yet" />
          ) : (
            <ul className="divide-y divide-border">
              {(data?.recent_bookings || []).map((b: any) => (
                <li
                  key={b.id}
                  onClick={() => router.push(`/ops/bookings/${b.id}`)}
                  className="flex cursor-pointer items-center gap-3 px-5 py-3 text-sm transition-colors hover:bg-muted/35"
                >
                  <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-accent text-primary">
                    <Receipt className="h-4 w-4" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block font-mono text-xs font-bold text-foreground">{b.pnr}</span>
                    <span className="khmer-safe block text-xs text-muted-fg">
                      {tr(String(b.channel || "").toUpperCase())} · {b.origin_service_date}
                    </span>
                  </span>
                  <Badge tone={statusToTone(b.status)} dot>
                    {trStatus(b.status)}
                  </Badge>
                  <span className="w-28 text-right font-mono text-xs font-bold text-foreground tabular-nums">
                    {formatDualMoney(b.total, rate)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>
    </div>
  );
}
