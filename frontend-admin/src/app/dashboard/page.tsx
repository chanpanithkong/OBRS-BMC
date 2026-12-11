"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  Bus,
  CheckCircle2,
  Compass,
  DollarSign,
  FileBarChart2,
  LayoutDashboard,
  QrCode,
  RefreshCw,
  Ticket,
  Wallet,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { DashboardContentSkeleton } from "@/components/skeletons";
import {
  Badge,
  Button,
  PageHeader,
  Section,
  StatCard,
  statusToTone,
  TableEmpty,
  Th,
} from "@/components/ui";
import { apiFetch, formatDualMoney, formatMoney } from "@/lib/api";

export default function DashboardPage() {
  const router = useRouter();
  const { authenticated, principalType, user, operator, tr, trStatus } = useAuth();
  const [data, setData] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);

  const loadSummary = async () => {
    setLoading(true);
    try {
      const res = await apiFetch("/dashboard/summary");
      setData(res);
    } catch {
      setData(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!authenticated) return;
    if (principalType !== "staff") {
      router.replace("/login");
      return;
    }
    loadSummary();
  }, [authenticated, principalType, router]);

  if (!authenticated || principalType !== "staff") {
    return <DashboardContentSkeleton />;
  }

  if (loading && !data) {
    return <DashboardContentSkeleton />;
  }

  const kpis = data?.kpis || {};
  const rate = Number(data?.operator?.exchange_rate_khr || operator?.exchange_rate_khr || 4000);
  const series: any[] = data?.series || [];
  const maxSeriesVal = Math.max(...series.map((s) => Math.max(s.revenue || 0, s.refunds || 0)), 25);
  const channelMix: any[] = data?.channel_mix || [];
  const totalMix = channelMix.reduce((acc, c) => acc + Number(c.amount || 0), 0) || 1;

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<LayoutDashboard className="h-5 w-5" />}
        title="Executive Operations Dashboard"
        subtitle="Real-time seat-leg load, dual-currency collections, counter tills, and reconciliation health"
        action={
          <>
            <Button variant="outline" size="sm" onClick={loadSummary}>
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              {tr("Refresh")}
            </Button>
            <Button variant="secondary" size="sm" onClick={() => router.push("/ops/scans")}>
              <QrCode className="h-3.5 w-3.5" />
              {tr("Gate Scanner")}
            </Button>
            <Button variant="primary" size="sm" onClick={() => router.push("/ops/counter-sales")}>
              <Wallet className="h-3.5 w-3.5" />
              {tr("Counter Cash Sale")}
            </Button>
          </>
        }
      />

      {/* Welcome & Snapshot Freshness Banner (NFR-45) */}
      <div className="flex flex-col gap-3 rounded-2xl border border-primary/20 bg-accent/50 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="khmer-safe text-sm font-bold text-foreground">
            {tr("Welcome back")}, {user?.full_name || user?.email}
          </p>
          <p className="khmer-safe mt-0.5 text-xs text-muted-fg">
            {data?.operator?.display_name || operator?.display_name} · {tr("Snapshot Cutoff")}:{" "}
            <span className="font-mono tabular-nums">
              {data?.cutoff_at ? new Date(data.cutoff_at).toLocaleTimeString() : "Live"}
            </span>
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={data?.operator?.sales_enabled !== false ? "success" : "danger"} dot>
            {data?.operator?.sales_enabled !== false ? "Sales Active" : "Sales Suspended"}
          </Badge>
          <Badge tone="info">Freshness Lag 0s</Badge>
        </div>
      </div>

      {/* 5 Executive KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard
          label="Gross Collections"
          value={formatMoney(kpis.gross_revenue_usd || 0, "USD")}
          subvalue={`៛${Number(kpis.gross_revenue_khr || 0).toLocaleString("en-US")}`}
          icon={<DollarSign className="h-5 w-5" />}
          accent="success"
        />
        <StatCard
          label="Confirmed Bookings"
          value={kpis.confirmed_bookings ?? 0}
          subvalue={`${tr("Active Holds")}: ${kpis.active_holds ?? 0}`}
          icon={<Ticket className="h-5 w-5" />}
          accent="primary"
        />
        <StatCard
          label="Issued & Boarded"
          value={`${kpis.boarded_tickets ?? 0} / ${kpis.issued_tickets ?? 0}`}
          subvalue="Boarded vs Active Tickets"
          icon={<CheckCircle2 className="h-5 w-5" />}
          accent="info"
        />
        <StatCard
          label="Published Departures"
          value={kpis.published_trips ?? 0}
          subvalue="Shared Web & Counter Inventory"
          icon={<Bus className="h-5 w-5" />}
          accent="primary"
        />
        <StatCard
          label="Open Shifts & Cases"
          value={`${kpis.open_cash_shifts ?? 0} · ${kpis.open_reconciliation_cases ?? 0}`}
          subvalue="Active Tills · Open Variance Cases"
          icon={<AlertTriangle className="h-5 w-5" />}
          accent={(kpis.open_reconciliation_cases || 0) > 0 ? "warning" : "success"}
        />
      </div>

      {/* Dual-Series Revenue vs Refunds Chart + Channel Mix */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Section
          title="Collections vs Refunds by Service Date"
          description="7-day dual-series trend across web and station counter channels (USD)"
          className="lg:col-span-8"
          actions={
            <Button variant="ghost" size="sm" onClick={() => router.push("/reports")}>
              <FileBarChart2 className="h-3.5 w-3.5" />
              {tr("Open Report Explorer")}
            </Button>
          }
        >
          <div className="space-y-4">
            <div className="flex items-center gap-4 text-xs text-muted-fg">
              <span className="khmer-safe inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-xs bg-primary" />
                {tr("Confirmed Revenue")}
              </span>
              <span className="khmer-safe inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-xs bg-danger" />
                {tr("Approved Refunds")}
              </span>
            </div>
            <div className="grid h-48 grid-cols-7 items-end gap-3 border-b border-border pt-6 pb-2">
              {series.map((pt) => {
                const revPct = Math.max(Math.round(((pt.revenue || 0) / maxSeriesVal) * 100), pt.revenue > 0 ? 10 : 3);
                const rfdPct = Math.max(Math.round(((pt.refunds || 0) / maxSeriesVal) * 100), pt.refunds > 0 ? 8 : 0);
                return (
                  <div key={pt.date} className="flex h-full flex-col items-center justify-end gap-1.5">
                    <div className="flex h-36 w-full items-end justify-center gap-1.5">
                      <div
                        style={{ height: `${revPct}%` }}
                        title={`$${pt.revenue}`}
                        className="w-4 rounded-t-md bg-primary transition-all sm:w-5"
                      />
                      {rfdPct > 0 && (
                        <div
                          style={{ height: `${rfdPct}%` }}
                          title={`$${pt.refunds}`}
                          className="w-3 rounded-t-md bg-danger transition-all sm:w-4"
                        />
                      )}
                    </div>
                    <span className="text-[11px] font-medium text-muted-fg tabular-nums">{pt.label}</span>
                  </div>
                );
              })}
            </div>
          </div>
        </Section>

        <Section
          title="Revenue Mix by Sales Channel"
          description="Shared inventory distribution across channels"
          className="lg:col-span-4"
        >
          {channelMix.length === 0 ? (
            <TableEmpty message="No confirmed sales recorded yet" />
          ) : (
            <div className="space-y-4">
              {channelMix.map((ch) => {
                const pct = Math.round((Number(ch.amount) / totalMix) * 100);
                return (
                  <div key={ch.channel} className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="khmer-safe font-semibold text-foreground">{tr(ch.channel)}</span>
                      <span className="font-semibold text-foreground tabular-nums">
                        {formatDualMoney(ch.amount, rate)} ({pct}%)
                      </span>
                    </div>
                    <div className="h-2.5 w-full overflow-hidden rounded-full bg-muted">
                      <div
                        style={{ width: `${pct}%` }}
                        className="h-full rounded-full bg-primary transition-all"
                      />
                    </div>
                  </div>
                );
              })}
              <div className="mt-4 rounded-xl border border-border bg-muted/30 p-3 text-xs text-muted-fg">
                <p className="khmer-safe font-medium text-foreground">{tr("Quick Counter & Shift Shortcuts")}</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  <Button variant="outline" size="sm" onClick={() => router.push("/ops/counter-sales")}>
                    <Wallet className="h-3.5 w-3.5" />
                    {tr("Counter POS")}
                  </Button>
                  <Button variant="outline" size="sm" onClick={() => router.push("/ops/shifts")}>
                    {tr("Cash Shifts")}
                  </Button>
                </div>
              </div>
            </div>
          )}
        </Section>
      </div>

      {/* Upcoming Departures Leg Load + Recent Reservations */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Section
          title="Departure Seat-Leg Load Queue"
          description="Live seat occupancy across active intercity departures"
          flush
          className="lg:col-span-5"
          actions={
            <Button variant="ghost" size="sm" onClick={() => router.push("/ops/trips")}>
              {tr("All Trips")}
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          }
        >
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr>
                  <Th>Service</Th>
                  <Th>Date</Th>
                  <Th>Status</Th>
                  <Th align="right">Leg Load</Th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {(data?.departures || []).length === 0 ? (
                  <tr>
                    <td colSpan={4}>
                      <TableEmpty message="No departures scheduled" />
                    </td>
                  </tr>
                ) : (
                  data.departures.map((d: any) => (
                    <tr
                      key={d.id}
                      onClick={() => router.push(`/ops/trips/${d.id}`)}
                      className="cursor-pointer transition-colors hover:bg-card-hover"
                    >
                      <td className="px-4 py-3 font-mono text-xs font-bold text-primary">{d.service_code}</td>
                      <td className="px-4 py-3 text-xs text-muted-fg tabular-nums">{d.service_date}</td>
                      <td className="px-4 py-3">
                        <Badge tone={statusToTone(d.status)} dot>
                          {trStatus(d.status)}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 text-right text-xs font-semibold tabular-nums">
                        {d.occupied_legs}/{d.sellable_legs} ({d.load_percent}%)
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </Section>

        <Section
          title="Recent Reservations Feed"
          description="Live web, guest, and assisted counter PNRs"
          flush
          className="lg:col-span-7"
          actions={
            <Button variant="ghost" size="sm" onClick={() => router.push("/ops/bookings")}>
              {tr("All Bookings")}
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          }
        >
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr>
                  <Th>PNR</Th>
                  <Th>Channel</Th>
                  <Th>Service Date</Th>
                  <Th>Status</Th>
                  <Th align="right">Amount</Th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {(data?.recent_bookings || []).length === 0 ? (
                  <tr>
                    <td colSpan={5}>
                      <TableEmpty message="No reservations recorded yet" />
                    </td>
                  </tr>
                ) : (
                  data.recent_bookings.map((b: any) => (
                    <tr
                      key={b.id}
                      onClick={() => router.push(`/ops/bookings/${b.id}`)}
                      className="cursor-pointer transition-colors hover:bg-card-hover"
                    >
                      <td className="px-4 py-3 font-mono text-xs font-bold text-primary">{b.pnr}</td>
                      <td className="px-4 py-3">
                        <Badge tone="neutral">{b.channel.toUpperCase()}</Badge>
                      </td>
                      <td className="px-4 py-3 text-xs text-muted-fg tabular-nums">{b.origin_service_date}</td>
                      <td className="px-4 py-3">
                        <Badge tone={statusToTone(b.status)} dot>
                          {trStatus(b.status)}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 text-right text-xs font-semibold tabular-nums">
                        {formatDualMoney(b.total, rate)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </Section>
      </div>
    </div>
  );
}
