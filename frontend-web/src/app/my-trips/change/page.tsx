"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertCircle, ArrowLeft, CheckCircle2, Repeat, XCircle } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { ChoiceInput } from "@/components/choice-input";
import { CheckoutWorkspaceSkeleton } from "@/components/skeletons";
import { Badge, Button, FieldLabel, Input, PageHeader, Section, Select, TableEmpty } from "@/components/ui";
import { apiFetch, formatMoney } from "@/lib/api";

function ChangeTripContent() {
  const router = useRouter();
  const sp = useSearchParams();
  const { tr } = useAuth();

  const pnr = sp.get("pnr") || "";
  const [booking, setBooking] = useState<any | null>(null);
  const [selectedItemId, setSelectedItemId] = useState("");
  const [mode, setMode] = useState<"cancel" | "exchange">("cancel");
  const [preview, setPreview] = useState<any | null>(null);
  const [reason, setReason] = useState("CHANGE_OF_PLANS");
  const [trips, setTrips] = useState<any[]>([]);
  const [targetTripId, setTargetTripId] = useState("");
  const [targetSeats, setTargetSeats] = useState<any[]>([]);
  const [targetSeatId, setTargetSeatId] = useState("");
  const [processing, setProcessing] = useState(false);
  const [pendingExchange, setPendingExchange] = useState<{ id: string; delta: string; currency: string } | null>(null);
  const [outcomeMsg, setOutcomeMsg] = useState<{ tone: "success" | "danger"; text: string } | null>(null);

  useEffect(() => {
    const load = async () => {
      try {
        let bkgData: any = null;
        if (pnr) {
          bkgData = await apiFetch("/bookings/retrieve", {
            method: "POST",
            body: JSON.stringify({ pnr }),
          });
        } else if (typeof window !== "undefined") {
          const cached = window.sessionStorage.getItem("obrs_last_booking");
          if (cached) bkgData = JSON.parse(cached);
        }
        if (bkgData) {
          setBooking(bkgData);
          const firstActive = (bkgData.items || []).find((i: any) => i.item_state === "active");
          if (firstActive) setSelectedItemId(firstActive.id);
        }
        const trRes = await apiFetch("/trips?status=published&page_size=30").catch(() => ({ items: [] }));
        setTrips(trRes.items || []);
        if (trRes.items?.[0]) setTargetTripId(trRes.items[0].id);
      } catch {
        // ignore
      }
    };
    load();
  }, [pnr]);

  // FR-094: Read-only cancellation preview before irreversible commit
  useEffect(() => {
    if (!selectedItemId || mode !== "cancel") return;
    apiFetch(`/cancellations/${selectedItemId}/preview`)
      .then((res) => setPreview(res))
      .catch(() => setPreview(null));
  }, [selectedItemId, mode]);

  // A prepared exchange belongs to one traveler, departure and seat; any new choice starts over
  useEffect(() => {
    setPendingExchange(null);
  }, [selectedItemId, targetTripId, targetSeatId, mode]);

  useEffect(() => {
    if (!targetTripId || mode !== "exchange") return;
    apiFetch(`/trips/${targetTripId}/availability`, { skipAuth: true })
      .then((res) => {
        const free = (res.seat_list || []).filter((s: any) => s.selectable);
        setTargetSeats(free);
        setTargetSeatId(free[0]?.seat_id || "");
      })
      .catch(() => {});
  }, [targetTripId, mode]);

  const handleConfirmCancel = async () => {
    if (!selectedItemId) return;
    setProcessing(true);
    setOutcomeMsg(null);
    try {
      const res = await apiFetch(`/cancellations/${selectedItemId}/cancel`, {
        method: "POST",
        idempotencyKey: `ui-cancel-${selectedItemId}`,
        body: JSON.stringify({ reason }),
      });
      setOutcomeMsg({
        tone: "success",
        text: `${tr("Traveler cancelled cleanly. Refundable amount")}: ${formatMoney(
          res.refundable_amount,
          booking?.currency || "USD"
        )}`,
      });
      if (booking?.pnr) {
        const refreshed = await apiFetch("/bookings/retrieve", {
          method: "POST",
          body: JSON.stringify({ pnr: booking.pnr }),
        });
        setBooking(refreshed);
      }
    } catch (err: any) {
      setOutcomeMsg({ tone: "danger", text: err?.message || "Cancellation failed" });
    } finally {
      setProcessing(false);
    }
  };

  const handleConfirmExchange = async () => {
    if (!selectedItemId || !targetTripId || !targetSeatId) return;
    setProcessing(true);
    setOutcomeMsg(null);
    try {
      const av = await apiFetch(`/trips/${targetTripId}/availability`, { skipAuth: true });
      const quote = await apiFetch("/quotes/price", {
        method: "POST",
        body: JSON.stringify({
          trip_id: targetTripId,
          from_call_id: av.from_call_id,
          to_call_id: av.to_call_id,
          traveler_count: 1,
          seat_class: targetSeats.find((s) => s.seat_id === targetSeatId)?.seat_class || "STANDARD",
          currency: booking?.currency || "USD",
        }),
      });
      const newHold = await apiFetch("/holds/acquire", {
        method: "POST",
        idempotencyKey: `exch-hold-${Date.now()}`,
        body: JSON.stringify({
          trip_id: targetTripId,
          quote_id: quote.id,
          selections: [{ seat_id: targetSeatId }],
        }),
      });
      const exDoc = await apiFetch("/exchanges", {
        method: "POST",
        body: JSON.stringify({
          old_item_id: selectedItemId,
          new_hold_id: newHold.id,
          operation_key: `exch-${Date.now()}`,
        }),
      });
      const terms = await apiFetch(`/exchanges/${exDoc.id}/preview`);
      if (terms.additional_payment_required) {
        // FR-091: show the fare difference and let the passenger agree before anything is charged
        setPendingExchange({ id: exDoc.id, delta: terms.fare_delta, currency: booking?.currency || "USD" });
        return;
      }
      await commitExchange(exDoc.id);
    } catch (err: any) {
      setOutcomeMsg({ tone: "danger", text: err?.message || "Exchange failed; original ticket preserved" });
    } finally {
      setProcessing(false);
    }
  };

  const commitExchange = async (exchangeId: string) => {
    const committed = await apiFetch(`/exchanges/${exchangeId}/exchange`, {
      method: "POST",
      idempotencyKey: `exch-commit-${exchangeId}`,
      body: JSON.stringify({}),
    });
    setPendingExchange(null);
    setOutcomeMsg({
      tone: "success",
      text: `${tr("Ticket exchanged to new seat! New Revision")}: Rev ${committed.new_ticket?.revision || 2}`,
    });
  };

  const handlePayDifference = async () => {
    if (!pendingExchange) return;
    setProcessing(true);
    setOutcomeMsg(null);
    try {
      const pi = await apiFetch("/payment-intents/initiate", {
        method: "POST",
        idempotencyKey: `pi-exch-${pendingExchange.id}`,
        body: JSON.stringify({ exchange_id: pendingExchange.id, operation_key: `pi-exch-${pendingExchange.id}` }),
      });
      if (pi.psp_mode !== "hosted_sandbox" && pi.hosted_checkout_url) {
        window.location.assign(pi.hosted_checkout_url);
        return;
      }
      const payment = await apiFetch(`/payment-intents/${pi.id}/sandbox-pay`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      if (payment.outcome === "late_capture_reconciliation") {
        setPendingExchange(null);
        setOutcomeMsg({
          tone: "danger",
          text: tr("Seat hold expired before payment completed. Your payment has been queued for priority refund or rebooking."),
        });
        return;
      }
      await commitExchange(pendingExchange.id);
    } catch (err: any) {
      setOutcomeMsg({ tone: "danger", text: err?.message || "Exchange failed; original ticket preserved" });
    } finally {
      setProcessing(false);
    }
  };

  const activeItems = (booking?.items || []).filter((i: any) => i.item_state === "active");

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<Repeat className="h-5 w-5" />}
        title="Cancel or Exchange Traveler"
        subtitle="Cancel an individual passenger or exchange to a new departure and seat"
        action={
          <Button
            variant="outline"
            size="sm"
            onClick={() => router.push(booking?.pnr ? `/my-trips?pnr=${booking.pnr}` : "/my-trips")}
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            {tr("Back to Booking")}
          </Button>
        }
      />

      {outcomeMsg && (
        <div
          className={`khmer-safe flex items-center gap-2 rounded-xl border px-4 py-3 text-xs font-semibold ${
            outcomeMsg.tone === "success"
              ? "border-success/25 bg-success-soft text-success"
              : "border-danger/25 bg-danger-soft text-danger"
          }`}
        >
          {outcomeMsg.tone === "success" ? <CheckCircle2 className="h-4 w-4" /> : <AlertCircle className="h-4 w-4" />}
          <span>{outcomeMsg.text}</span>
        </div>
      )}

      {!booking || activeItems.length === 0 ? (
        <Section>
          <TableEmpty message="No active uncancelled traveler entitlements found for this reservation." />
        </Section>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <Section
            title="1. Select Traveler Entitlement"
            description="Other passengers on the same booking remain active and unaffected"
            className="lg:col-span-5"
          >
            <div className="space-y-4">
              <div>
                <FieldLabel required>Active Traveler</FieldLabel>
                <Select
                  value={selectedItemId}
                  onChange={setSelectedItemId}
                  options={activeItems.map((it: any) => ({
                    value: it.id,
                    label: `${it.traveler?.name_display || "Traveler"} — ${formatMoney(it.fare, booking.currency)}`,
                  }))}
                />
              </div>
              <div className="grid grid-cols-2 rounded-xl border border-border bg-muted p-1">
                <button
                  type="button"
                  onClick={() => setMode("cancel")}
                  className={`khmer-safe rounded-lg py-2 text-xs font-semibold ${
                    mode === "cancel" ? "bg-card text-foreground shadow-xs" : "text-muted-fg"
                  }`}
                >
                  {tr("Partial Cancellation")}
                </button>
                <button
                  type="button"
                  onClick={() => setMode("exchange")}
                  className={`khmer-safe rounded-lg py-2 text-xs font-semibold ${
                    mode === "exchange" ? "bg-card text-foreground shadow-xs" : "text-muted-fg"
                  }`}
                >
                  {tr("Exchange Seat / Trip")}
                </button>
              </div>
            </div>
          </Section>

          <Section
            title={mode === "cancel" ? "2. Policy Preview & Refund Calculation" : "2. Replacement Departure & Seat"}
            description="Review applicable policy terms and refund breakdown before confirming"
            className="lg:col-span-7"
          >
            {mode === "cancel" ? (
              preview ? (
                <div className="space-y-4">
                  <div className="space-y-2 rounded-xl border border-border bg-muted/30 p-4 text-sm">
                    <div className="flex justify-between">
                      <span className="khmer-safe text-muted-fg">{tr("Traveler")}</span>
                      <span className="khmer-safe font-bold">{preview.traveler_name}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="khmer-safe text-muted-fg">{tr("Allocated Seat Fare")}</span>
                      <span className="font-semibold tabular-nums">{formatMoney(preview.item_fare, preview.currency)}</span>
                    </div>
                    <div className="flex justify-between text-danger">
                      <span className="khmer-safe">
                        {tr("Cancellation Penalty")} (Policy v{preview.policy_version})
                      </span>
                      <span className="font-semibold tabular-nums">-{formatMoney(preview.penalty, preview.currency)}</span>
                    </div>
                    <div className="flex justify-between text-xs text-muted-fg">
                      <span className="khmer-safe">{tr("Retained Group Booking Fee")}</span>
                      <span className="tabular-nums">{formatMoney(preview.retained_fee, preview.currency)}</span>
                    </div>
                    <div className="flex justify-between border-t border-border pt-2 text-base font-bold text-success">
                      <span className="khmer-safe">{tr("Net Eligible Refund")}</span>
                      <span className="tabular-nums">{formatMoney(preview.refundable_amount, preview.currency)}</span>
                    </div>
                  </div>

                  <div>
                    <FieldLabel required>Cancellation Reason</FieldLabel>
                    <ChoiceInput
                      allowOther
                      value={reason}
                      onChange={setReason}
                      options={[
                  { value: "CHANGE_OF_PLANS", label: "Change of plans" },
                  { value: "ILLNESS", label: "Illness" },
                  { value: "BOOKED_BY_MISTAKE", label: "Booked by mistake" },
                  { value: "SCHEDULE_CONFLICT", label: "Schedule conflict" },
                ]}
                    />
                  </div>

                  <Button
                    variant="danger"
                    size="lg"
                    disabled={processing || !preview.eligible || !reason.trim()}
                    onClick={handleConfirmCancel}
                    className="w-full"
                  >
                    <XCircle className="h-4 w-4" />
                    {processing ? tr("Cancelling...") : tr("Confirm Partial Cancellation")}
                  </Button>
                </div>
              ) : (
                <p className="khmer-safe text-xs text-muted-fg">{tr("Loading policy preview...")}</p>
              )
            ) : (
              <div className="space-y-4">
                <div>
                  <FieldLabel required>Replacement Departure</FieldLabel>
                  <Select
                    value={targetTripId}
                    onChange={setTargetTripId}
                    options={trips.map((t) => ({
                      value: t.id,
                      label: `${t.service_code} · ${t.service_date}`,
                    }))}
                  />
                </div>
                <div>
                  <FieldLabel required>Replacement Seat</FieldLabel>
                  <Select
                    searchable
                    value={targetSeatId}
                    onChange={setTargetSeatId}
                    options={targetSeats.map((s) => ({
                      value: s.seat_id,
                      label: `${s.seat_label} (${s.seat_class})`,
                    }))}
                  />
                </div>
                <Badge tone="info">
                  Your original ticket stays active until the replacement seat is confirmed
                </Badge>
                {pendingExchange && (
                  <div className="flex justify-between rounded-xl border border-warning/30 bg-warning-soft p-4 text-sm font-bold text-warning">
                    <span className="khmer-safe">{tr("Fare Difference to Pay")}</span>
                    <span className="tabular-nums">{formatMoney(pendingExchange.delta, pendingExchange.currency)}</span>
                  </div>
                )}
                <Button
                  variant="primary"
                  size="lg"
                  disabled={processing || !targetSeatId}
                  onClick={pendingExchange ? handlePayDifference : handleConfirmExchange}
                  className="w-full"
                >
                  <Repeat className="h-4 w-4" />
                  {processing
                    ? tr("Securing Replacement...")
                    : pendingExchange
                      ? tr("Pay Difference & Reissue Ticket")
                      : tr("Secure Replacement & Reissue Ticket")}
                </Button>
              </div>
            )}
          </Section>
        </div>
      )}
    </div>
  );
}

export default function ChangeTripPage() {
  return (
    <Suspense fallback={<CheckoutWorkspaceSkeleton />}>
      <ChangeTripContent />
    </Suspense>
  );
}
