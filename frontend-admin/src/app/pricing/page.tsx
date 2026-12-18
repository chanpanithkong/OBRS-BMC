"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  BadgePercent,
  CheckCircle2,
  Coins,
  Plus,
  Receipt,
  RefreshCw,
  Tag,
  TicketPercent,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import {
  Badge,
  Button,
  FieldLabel,
  Input,
  Modal,
  PageHeader,
  PillSwitch,
  Section,
  Select,
  StatCard,
  TableEmpty,
} from "@/components/ui";
import { apiFetch, formatDualMoney, formatMoney } from "@/lib/api";

type PricingTab = "fares" | "promos" | "fees" | "taxes";

export default function PricingStudioPage() {
  const { authenticated, principalType, can, operator, tr } = useAuth();

  const [tab, setTab] = useState<PricingTab>("fares");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<{ tone: "success" | "danger" | "info"; text: string } | null>(null);

  // Reference & pricing datasets
  const [stations, setStations] = useState<any[]>([]);
  const [routes, setRoutes] = useState<any[]>([]);
  const [stopCalls, setStopCalls] = useState<any[]>([]);
  const [fareRules, setFareRules] = useState<any[]>([]);
  const [promotions, setPromotions] = useState<any[]>([]);
  const [feeRules, setFeeRules] = useState<any[]>([]);
  const [taxRules, setTaxRules] = useState<any[]>([]);

  const [routeFilter, setRouteFilter] = useState<string>("ALL");

  // Modals & forms
  const todayStr = new Date().toISOString().slice(0, 10);
  const [fareModal, setFareModal] = useState(false);
  const [fareForm, setFareForm] = useState({
    route_id: "",
    start_call_id: "",
    end_call_id: "",
    seat_class: "STANDARD",
    fare: "12.00",
    currency: "USD",
    valid_from: todayStr,
    priority: "10",
  });

  const [promoModal, setPromoModal] = useState(false);
  const [promoForm, setPromoForm] = useState({
    promo_code: "",
    discount: "1.00",
    max_uses: "500",
    valid_to: `${new Date().getFullYear()}-12-31T23:59`,
    currency: "USD",
  });

  const [feeModal, setFeeModal] = useState(false);
  const [feeForm, setFeeForm] = useState({
    fee: "2.00",
    fee_basis: "per_booking",
    refundable: false,
    currency: "USD",
    active: true,
  });

  const [taxModal, setTaxModal] = useState(false);
  const [taxForm, setTaxForm] = useState({
    tax_code: "VAT-10",
    display_name: "Cambodia Standard VAT 10%",
    rate_pct: "10.00",
    effective_from: todayStr,
    effective_to: "",
    active: true,
  });

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [stRes, rtRes, scRes, frRes, prRes, feeRes, taxRes] = await Promise.all([
        apiFetch("/stations?page=1&page_size=200").catch(() => ({ items: [] })),
        apiFetch("/routes?page=1&page_size=200").catch(() => ({ items: [] })),
        apiFetch("/stop-calls?page=1&page_size=500").catch(() => ({ items: [] })),
        apiFetch("/fare-rules?page=1&page_size=500").catch(() => ({ items: [] })),
        apiFetch("/promotions?page=1&page_size=200").catch(() => ({ items: [] })),
        apiFetch("/fee-rules?page=1&page_size=100").catch(() => ({ items: [] })),
        apiFetch("/tax-rules").catch(() => ({ items: [] })),
      ]);

      const rtItems = rtRes.items || [];
      const scItems = scRes.items || [];

      setStations(stRes.items || []);
      setRoutes(rtItems);
      setStopCalls(scItems);
      setFareRules(frRes.items || []);
      setPromotions(prRes.items || []);
      setFeeRules(feeRes.items || []);
      setTaxRules(taxRes.items || []);

      if (rtItems.length > 0 && !fareForm.route_id) {
        const firstRt = rtItems[0];
        const rCalls = scItems
          .filter((c: any) => c.route_id === firstRt.id)
          .sort((a: any, b: any) => Number(a.ordinal) - Number(b.ordinal));
        setFareForm((p) => ({
          ...p,
          route_id: firstRt.id,
          start_call_id: rCalls[0]?.id || "",
          end_call_id: rCalls[rCalls.length - 1]?.id || "",
        }));
      }
    } finally {
      setLoading(false);
    }
  }, [fareForm.route_id]);

  useEffect(() => {
    if (!authenticated || principalType !== "staff") return;
    loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authenticated, principalType]);

  // Human-readable maps
  const stationById = useMemo(() => Object.fromEntries(stations.map((s) => [s.id, s])), [stations]);
  const routeById = useMemo(() => Object.fromEntries(routes.map((r) => [r.id, r])), [routes]);
  const stopCallById = useMemo(() => Object.fromEntries(stopCalls.map((c) => [c.id, c])), [stopCalls]);

  const stopLabel = useCallback(
    (callId: string) => {
      const sc = stopCallById[callId];
      if (!sc) return callId.slice(0, 8);
      const st = stationById[sc.station_id];
      return st ? `${st.code} (${st.display_name.split(" ")[0]})` : `#${sc.ordinal}`;
    },
    [stopCallById, stationById]
  );

  const selectedRouteCalls = useMemo(() => {
    return stopCalls
      .filter((c) => c.route_id === fareForm.route_id)
      .sort((a, b) => Number(a.ordinal) - Number(b.ordinal));
  }, [stopCalls, fareForm.route_id]);

  const filteredFares = useMemo(() => {
    return fareRules.filter((f) => routeFilter === "ALL" || f.route_id === routeFilter);
  }, [fareRules, routeFilter]);

  const rate = Number(operator?.exchange_rate_khr || 4000);

  // --- Handlers ---
  const handleCreateFare = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setBanner(null);
    try {
      await apiFetch("/fare-rules", {
        method: "POST",
        body: JSON.stringify({
          route_id: fareForm.route_id,
          start_call_id: fareForm.start_call_id,
          end_call_id: fareForm.end_call_id,
          seat_class: fareForm.seat_class,
          fare: fareForm.fare,
          currency: fareForm.currency,
          valid_from: fareForm.valid_from,
          priority: Number(fareForm.priority || 10),
        }),
      });
      setFareModal(false);
      await loadAll();
      setBanner({ tone: "success", text: tr("Fare rule published to pricing matrix.") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to create fare rule" });
    } finally {
      setBusy(false);
    }
  };

  const handleCreatePromo = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setBanner(null);
    try {
      await apiFetch("/promotions", {
        method: "POST",
        body: JSON.stringify({
          promo_code: promoForm.promo_code.trim().toUpperCase(),
          discount: promoForm.discount,
          max_uses: Number(promoForm.max_uses || 100),
          valid_to: new Date(promoForm.valid_to).toISOString(),
          currency: promoForm.currency,
        }),
      });
      setPromoModal(false);
      setPromoForm((p) => ({ ...p, promo_code: "" }));
      await loadAll();
      setBanner({ tone: "success", text: tr("Promotional code created.") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to create promo code" });
    } finally {
      setBusy(false);
    }
  };

  const handleCreateFee = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setBanner(null);
    try {
      await apiFetch("/fee-rules", {
        method: "POST",
        body: JSON.stringify({
          operator_id: operator?.id,
          fee: feeForm.fee,
          fee_basis: feeForm.fee_basis,
          refundable: feeForm.refundable,
          currency: feeForm.currency,
          active: feeForm.active,
        }),
      });
      setFeeModal(false);
      await loadAll();
      setBanner({ tone: "success", text: tr("Booking fee rule saved.") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to create fee rule" });
    } finally {
      setBusy(false);
    }
  };

  const handleCreateTaxRule = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setBanner(null);
    try {
      await apiFetch("/tax-rules", {
        method: "POST",
        body: JSON.stringify({
          tax_code: taxForm.tax_code.trim().toUpperCase(),
          display_name: taxForm.display_name.trim(),
          rate_pct: taxForm.rate_pct,
          effective_from: taxForm.effective_from,
          effective_to: taxForm.effective_to || null,
          active: taxForm.active,
        }),
      });
      setTaxModal(false);
      await loadAll();
      setBanner({ tone: "success", text: tr("Effective-dated tax rule created.") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to create tax rule" });
    } finally {
      setBusy(false);
    }
  };

  const handleToggleTaxRule = async (rule: any) => {
    setBusy(true);
    setBanner(null);
    try {
      await apiFetch(`/tax-rules/${rule.id}`, {
        method: "PUT",
        body: JSON.stringify({ active: !rule.active, row_version: rule.row_version }),
      });
      await loadAll();
      setBanner({ tone: "success", text: tr("Tax rule status updated.") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to update tax rule" });
    } finally {
      setBusy(false);
    }
  };

  if (!authenticated || principalType !== "staff") return null;

  if (!can("FAR", "view")) {
    return (
      <Section title="Pricing & Tax Studio">
        <TableEmpty message="This workspace requires Fares & Pricing permissions." />
      </Section>
    );
  }

  const routeOptions = routes.map((r) => ({ value: r.id, label: `${r.route_code} — ${r.display_name}` }));
  const callOptions = selectedRouteCalls.map((c) => {
    const st = stationById[c.station_id];
    return { value: c.id, label: `${c.ordinal}. ${st ? `${st.code} — ${st.display_name}` : c.id.slice(0, 8)}` };
  });

  const activeTaxCount = taxRules.filter((t) => t.active).length;

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<BadgePercent className="h-5 w-5" />}
        title="Pricing & Tax Studio"
        subtitle="Manage route segment fares, promotional campaigns, booking fees, and effective-dated tax schedules"
        action={
          <Button variant="outline" size="sm" onClick={loadAll} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            {tr("Refresh")}
          </Button>
        }
      />

      {/* KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Published Fare Rules"
          value={fareRules.length}
          subvalue={`${routes.length} ${tr("Routes")}`}
          icon={<Coins className="h-5 w-5" />}
          accent="primary"
        />
        <StatCard
          label="Promotional Codes"
          value={promotions.length}
          subvalue="Active Discount Campaigns"
          icon={<TicketPercent className="h-5 w-5" />}
          accent="info"
        />
        <StatCard
          label="Booking Fee Rules"
          value={feeRules.filter((f) => f.active).length}
          subvalue="Mandatory Checkout Fees"
          icon={<Receipt className="h-5 w-5" />}
          accent="primary"
        />
        <StatCard
          label="Effective Tax Rules"
          value={`${activeTaxCount} / ${taxRules.length}`}
          subvalue="Effective-Dated VAT History"
          icon={<BadgePercent className="h-5 w-5" />}
          accent="success"
        />
      </div>

      {banner && (
        <div
          className={`khmer-safe rounded-xl border px-4 py-3 text-xs font-medium ${
            banner.tone === "success"
              ? "border-success/25 bg-success-soft text-success"
              : banner.tone === "danger"
                ? "border-danger/25 bg-danger-soft text-danger"
                : "border-info/25 bg-info-soft text-info"
          }`}
        >
          {banner.text}
        </div>
      )}

      {/* 4 Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-border pb-3">
        {[
          { id: "fares" as PricingTab, label: "1. Fare Matrix", icon: Coins },
          { id: "promos" as PricingTab, label: "2. Promotions", icon: TicketPercent },
          { id: "fees" as PricingTab, label: "3. Booking Fees", icon: Receipt },
          { id: "taxes" as PricingTab, label: "4. Effective-Dated Tax Rules", icon: BadgePercent },
        ].map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={`khmer-safe inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition-all ${
                active
                  ? "bg-primary text-primary-fg shadow-sm"
                  : "border border-border bg-card text-muted-fg hover:bg-muted hover:text-foreground"
              }`}
            >
              <Icon className="h-4 w-4" />
              {tr(t.label)}
            </button>
          );
        })}
      </div>

      {/* TAB 1: FARE MATRIX */}
      {tab === "fares" && (
        <Section
          title="Segment Fare Matrix"
          description="Published origin-to-destination seat class fares in USD and KHR"
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <div className="w-56">
                <Select
                  compact
                  value={routeFilter}
                  onChange={setRouteFilter}
                  options={[{ value: "ALL", label: tr("All Routes") }, ...routeOptions]}
                />
              </div>
              <Button size="sm" variant="primary" onClick={() => setFareModal(true)}>
                <Plus className="h-3.5 w-3.5" />
                {tr("New Fare Rule")}
              </Button>
            </div>
          }
        >
          {filteredFares.length === 0 ? (
            <TableEmpty message="No fare rules match the selected route." />
          ) : (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
              {filteredFares.map((f) => {
                const rt = routeById[f.route_id];
                return (
                  <div key={f.id} className="rounded-xl border border-border bg-card p-4 shadow-2xs">
                    <div className="flex items-center justify-between gap-2">
                      <Badge tone="primary">{rt?.route_code || "ROUTE"}</Badge>
                      <Badge tone={f.seat_class === "VIP" ? "warning" : "info"}>{f.seat_class}</Badge>
                    </div>
                    <p className="mt-2.5 text-sm font-bold text-foreground">
                      {stopLabel(f.start_call_id)} → {stopLabel(f.end_call_id)}
                    </p>
                    <p className="mt-2 text-lg font-extrabold text-primary tabular-nums">
                      {formatDualMoney(f.fare, rate)}
                    </p>
                    <p className="mt-1 font-mono text-[11px] text-muted-fg">
                      {tr("Valid From")}: {f.valid_from} · P{f.priority}
                    </p>
                  </div>
                );
              })}
            </div>
          )}
        </Section>
      )}

      {/* TAB 2: PROMOTIONS */}
      {tab === "promos" && (
        <Section
          title="Promotional Discount Codes"
          description="Track promo code redemptions against configured usage ceilings"
          actions={
            <Button size="sm" variant="primary" onClick={() => setPromoModal(true)}>
              <Plus className="h-3.5 w-3.5" />
              {tr("New Promo Code")}
            </Button>
          }
        >
          {promotions.length === 0 ? (
            <TableEmpty message="No promotional codes configured." />
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
              {promotions.map((pr) => {
                const used = Number(pr.redeemed_count || 0);
                const max = Math.max(Number(pr.max_uses || 1), 1);
                const pct = Math.min(100, Math.round((used / max) * 100));
                return (
                  <div key={pr.id} className="rounded-xl border border-border bg-card p-4">
                    <div className="flex items-center justify-between">
                      <span className="inline-flex items-center gap-1.5 font-mono text-sm font-black text-primary">
                        <Tag className="h-4 w-4" />
                        {pr.promo_code}
                      </span>
                      <Badge tone="success">-{formatMoney(pr.discount, pr.currency)}</Badge>
                    </div>
                    <p className="mt-2 text-xs text-muted-fg">
                      {tr("Expires")}: <span className="font-mono">{new Date(pr.valid_to).toLocaleDateString()}</span>
                    </p>
                    <div className="mt-3">
                      <div className="flex justify-between text-[11px] font-semibold">
                        <span className="khmer-safe text-muted-fg">{tr("Redemptions")}</span>
                        <span className="font-mono text-foreground">
                          {used} / {max} ({pct}%)
                        </span>
                      </div>
                      <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-muted">
                        <div className="h-full rounded-full bg-primary" style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </Section>
      )}

      {/* TAB 3: BOOKING FEES */}
      {tab === "fees" && (
        <Section
          title="Mandatory Booking Fees"
          description="Per-booking or per-passenger fees disclosed before payment"
          actions={
            <Button size="sm" variant="primary" onClick={() => setFeeModal(true)}>
              <Plus className="h-3.5 w-3.5" />
              {tr("New Fee Rule")}
            </Button>
          }
        >
          {feeRules.length === 0 ? (
            <TableEmpty message="No booking fee rules configured." />
          ) : (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
              {feeRules.map((fr) => (
                <div key={fr.id} className="rounded-xl border border-border bg-card p-4">
                  <div className="flex items-center justify-between gap-2">
                    <Badge tone={fr.active ? "success" : "neutral"} dot>
                      {fr.active ? "Active" : "Inactive"}
                    </Badge>
                    <Badge tone={fr.refundable ? "info" : "warning"}>
                      {fr.refundable ? "Refundable" : "Non-refundable"}
                    </Badge>
                  </div>
                  <p className="mt-3 text-xl font-extrabold text-foreground tabular-nums">
                    {formatDualMoney(fr.fee, rate)}
                  </p>
                  <p className="mt-1 font-mono text-xs text-muted-fg">{fr.fee_basis}</p>
                </div>
              ))}
            </div>
          )}
        </Section>
      )}

      {/* TAB 4: EFFECTIVE-DATED TAX RULES */}
      {tab === "taxes" && (
        <Section
          title="Effective-Dated Tax Rate History"
          description="Quotes automatically resolve the active tax rule matching the departure service date"
          actions={
            <Button size="sm" variant="primary" onClick={() => setTaxModal(true)}>
              <Plus className="h-3.5 w-3.5" />
              {tr("New Tax Rule")}
            </Button>
          }
        >
          {taxRules.length === 0 ? (
            <TableEmpty message="No effective-dated tax rules defined yet." />
          ) : (
            <div className="space-y-3">
              {taxRules.map((tx) => (
                <div
                  key={tx.id}
                  className="flex flex-col justify-between gap-3 rounded-xl border border-border bg-card p-4 sm:flex-row sm:items-center"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-bold text-primary">{tx.tax_code}</span>
                      <span className="text-sm font-bold text-foreground">{tx.display_name}</span>
                      <Badge tone={tx.active ? "success" : "neutral"} dot>
                        {tx.active ? "Active" : "Inactive"}
                      </Badge>
                    </div>
                    <p className="mt-1 font-mono text-xs text-muted-fg">
                      {tx.effective_from} → {tx.effective_to || tr("Open-ended")}
                    </p>
                  </div>

                  <div className="flex items-center gap-3">
                    <span className="text-xl font-black text-foreground tabular-nums">
                      {Number(tx.rate_pct).toFixed(2)}%
                    </span>
                    <Button size="sm" variant="outline" disabled={busy} onClick={() => handleToggleTaxRule(tx)}>
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {tx.active ? tr("Deactivate") : tr("Activate")}
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Section>
      )}

      {/* Modal: New Fare Rule */}
      <Modal open={fareModal} onClose={() => setFareModal(false)} title="Create Segment Fare Rule">
        <form onSubmit={handleCreateFare} className="space-y-4">
          <div>
            <FieldLabel required>Route</FieldLabel>
            <Select
              value={fareForm.route_id}
              onChange={(v) => {
                const calls = stopCalls
                  .filter((c) => c.route_id === v)
                  .sort((a, b) => Number(a.ordinal) - Number(b.ordinal));
                setFareForm((p) => ({
                  ...p,
                  route_id: v,
                  start_call_id: calls[0]?.id || "",
                  end_call_id: calls[calls.length - 1]?.id || "",
                }));
              }}
              options={routeOptions}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <FieldLabel required>From Stop</FieldLabel>
              <Select
                value={fareForm.start_call_id}
                onChange={(v) => setFareForm((p) => ({ ...p, start_call_id: v }))}
                options={callOptions}
              />
            </div>
            <div>
              <FieldLabel required>To Stop</FieldLabel>
              <Select
                value={fareForm.end_call_id}
                onChange={(v) => setFareForm((p) => ({ ...p, end_call_id: v }))}
                options={callOptions}
              />
            </div>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <FieldLabel required>Seat Class</FieldLabel>
              <Select
                value={fareForm.seat_class}
                onChange={(v) => setFareForm((p) => ({ ...p, seat_class: v }))}
                options={[
                  { value: "STANDARD", label: "STANDARD" },
                  { value: "VIP", label: "VIP" },
                  { value: "SLEEPER", label: "SLEEPER" },
                ]}
              />
            </div>
            <div>
              <FieldLabel required>Fare (USD)</FieldLabel>
              <Input
                type="number"
                step="0.01"
                required
                value={fareForm.fare}
                onChange={(e) => setFareForm((p) => ({ ...p, fare: e.target.value }))}
              />
            </div>
            <div>
              <FieldLabel required>Valid From</FieldLabel>
              <Input
                type="date"
                required
                value={fareForm.valid_from}
                onChange={(e) => setFareForm((p) => ({ ...p, valid_from: e.target.value }))}
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setFareModal(false)}>
              {tr("Cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={busy}>
              {tr("Publish Fare")}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Modal: New Promo Code */}
      <Modal open={promoModal} onClose={() => setPromoModal(false)} title="Create Promotional Code">
        <form onSubmit={handleCreatePromo} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <FieldLabel required>Promo Code</FieldLabel>
              <Input
                required
                value={promoForm.promo_code}
                onChange={(e) => setPromoForm((p) => ({ ...p, promo_code: e.target.value.toUpperCase() }))}
                placeholder="NEWYEAR2"
              />
            </div>
            <div>
              <FieldLabel required>Discount / Seat (USD)</FieldLabel>
              <Input
                type="number"
                step="0.01"
                required
                value={promoForm.discount}
                onChange={(e) => setPromoForm((p) => ({ ...p, discount: e.target.value }))}
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <FieldLabel required>Max Redemptions</FieldLabel>
              <Input
                type="number"
                min={1}
                required
                value={promoForm.max_uses}
                onChange={(e) => setPromoForm((p) => ({ ...p, max_uses: e.target.value }))}
              />
            </div>
            <div>
              <FieldLabel required>Valid Until</FieldLabel>
              <Input
                type="datetime-local"
                required
                value={promoForm.valid_to}
                onChange={(e) => setPromoForm((p) => ({ ...p, valid_to: e.target.value }))}
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setPromoModal(false)}>
              {tr("Cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={busy}>
              {tr("Create Promo")}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Modal: New Fee Rule */}
      <Modal open={feeModal} onClose={() => setFeeModal(false)} title="Create Booking Fee Rule">
        <form onSubmit={handleCreateFee} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <FieldLabel required>Fee Amount (USD)</FieldLabel>
              <Input
                type="number"
                step="0.01"
                required
                value={feeForm.fee}
                onChange={(e) => setFeeForm((p) => ({ ...p, fee: e.target.value }))}
              />
            </div>
            <div>
              <FieldLabel required>Fee Basis</FieldLabel>
              <Select
                value={feeForm.fee_basis}
                onChange={(v) => setFeeForm((p) => ({ ...p, fee_basis: v }))}
                options={[
                  { value: "per_booking", label: "Per Booking" },
                  { value: "per_passenger", label: "Per Passenger" },
                ]}
              />
            </div>
          </div>
          <PillSwitch
            label="Refundable on Voluntary Cancellation"
            checked={feeForm.refundable}
            onChange={(v) => setFeeForm((p) => ({ ...p, refundable: v }))}
          />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setFeeModal(false)}>
              {tr("Cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={busy}>
              {tr("Save Fee Rule")}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Modal: New Effective-Dated Tax Rule */}
      <Modal open={taxModal} onClose={() => setTaxModal(false)} title="Create Effective-Dated Tax Rule">
        <form onSubmit={handleCreateTaxRule} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <FieldLabel required>Tax Code</FieldLabel>
              <Input
                required
                value={taxForm.tax_code}
                onChange={(e) => setTaxForm((p) => ({ ...p, tax_code: e.target.value.toUpperCase() }))}
                placeholder="VAT-10"
              />
            </div>
            <div>
              <FieldLabel required>Tax Rate (%)</FieldLabel>
              <Input
                type="number"
                step="0.01"
                min={0}
                max={100}
                required
                value={taxForm.rate_pct}
                onChange={(e) => setTaxForm((p) => ({ ...p, rate_pct: e.target.value }))}
              />
            </div>
          </div>
          <div>
            <FieldLabel required>Description</FieldLabel>
            <Input
              required
              value={taxForm.display_name}
              onChange={(e) => setTaxForm((p) => ({ ...p, display_name: e.target.value }))}
              placeholder="Cambodia Standard VAT 10%"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <FieldLabel required>Effective From</FieldLabel>
              <Input
                type="date"
                required
                value={taxForm.effective_from}
                onChange={(e) => setTaxForm((p) => ({ ...p, effective_from: e.target.value }))}
              />
            </div>
            <div>
              <FieldLabel>Effective To (Optional)</FieldLabel>
              <Input
                type="date"
                min={taxForm.effective_from}
                value={taxForm.effective_to}
                onChange={(e) => setTaxForm((p) => ({ ...p, effective_to: e.target.value }))}
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setTaxModal(false)}>
              {tr("Cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={busy}>
              {tr("Create Tax Rule")}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
