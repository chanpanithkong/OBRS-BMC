"use client";

import React, { useCallback, Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertCircle, ArrowLeft, CheckCircle2, Repeat, XCircle } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { ChoiceInput } from "@/components/choice-input";
import { CheckoutWorkspaceSkeleton } from "@/components/skeletons";
import { Badge, Button, FieldLabel, Input, PageHeader, Section, Select, TableEmpty } from "@/components/ui";
import { apiFetch, formatMoney } from "@/lib/api";
import { changeableItems, saveLastBooking, seatClassName } from "@/lib/booking-flow";

function ChangeTripContent() {
  const router = useRouter();
  const sp = useSearchParams();
  const { locale, tr } = useAuth();

  const pnr = sp.get("pnr") || "";
  const [booking, setBooking] = useState<any | null>(null);
  const [selectedItemId, setSelectedItemId] = useState("");
  const [mode, setMode] = useState<"cancel" | "exchange">(sp.get("mode") === "exchange" ? "exchange" : "cancel");
  const [preview, setPreview] = useState<any | null>(null);
  const [previewFailed, setPreviewFailed] = useState(false);
  const [reason, setReason] = useState("CHANGE_OF_PLANS");
  // Departures of the same journey, with their free seats and the price difference for this traveler
  const [departures, setDepartures] = useState<any[] | null>(null);
  const [targetTripId, setTargetTripId] = useState("");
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
          const active = changeableItems(bkgData);
          const first = active.find((i: any) => i.id === sp.get("item")) || active[0];
          if (first) setSelectedItemId(first.id);
        }
      } catch (err: any) {
        setOutcomeMsg({ tone: "danger", text: err?.message || tr("The booking could not be opened.") });
      }
    };
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pnr]);

  // FR-094: Read-only cancellation preview before irreversible commit
  const loadPreview = useCallback(() => {
    if (!selectedItemId || mode !== "cancel") return;
    setPreview(null);
    setPreviewFailed(false);
    apiFetch(`/cancellations/${selectedItemId}/preview`)
      .then((res) => setPreview(res))
      .catch(() => setPreviewFailed(true));
  }, [selectedItemId, mode]);
  useEffect(loadPreview, [loadPreview]);

  // A prepared exchange belongs to one traveler, departure and seat; any new choice starts over
  useEffect(() => {
    setPendingExchange(null);
  }, [selectedItemId, targetTripId, targetSeatId, mode]);

  useEffect(() => {
    if (!selectedItemId || mode !== "exchange") return;
    setDepartures(null);
    setTargetTripId("");
    setTargetSeatId("");
    apiFetch(`/booking-items/${selectedItemId}/departures`)
      .then((res) => setDepartures(res.items || []))
      .catch((err: any) => {
        setDepartures([]);
        setOutcomeMsg({ tone: "danger", text: err?.message || tr("The other buses could not be loaded.") });
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedItemId, mode]);

  const target = departures?.find((d) => d.trip_id === targetTripId);
  const targetSeat = target?.seats.find((s: any) => s.seat_id === targetSeatId);

  const refreshBooking = async () => {
    if (!booking?.pnr) return;
    const refreshed = await apiFetch("/bookings/retrieve", {
      method: "POST",
      body: JSON.stringify({ pnr: booking.pnr }),
    }).catch(() => null);
    if (!refreshed) return;
    setBooking(refreshed);
    saveLastBooking(refreshed);
    // The old choice no longer exists once its traveler has moved or cancelled
    setSelectedItemId(changeableItems(refreshed)[0]?.id || "");
  };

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
        text:
          Number(res.refundable_amount) > 0
            ? `${tr("Ticket cancelled. We will check and send your refund")}: ${formatMoney(
                res.refundable_amount,
                booking?.currency || "USD"
              )}. ${tr("You can follow it in My Trips.")}`
            : tr("Ticket cancelled. There is no refund for this ticket."),
      });
      await refreshBooking();
    } catch (err: any) {
      setOutcomeMsg({ tone: "danger", text: err?.message || tr("The ticket could not be cancelled.") });
    } finally {
      setProcessing(false);
    }
  };

  const handleConfirmExchange = async () => {
    if (!selectedItemId || !target || !targetSeat) return;
    setProcessing(true);
    setOutcomeMsg(null);
    try {
      const quote = await apiFetch("/quotes/price", {
        method: "POST",
        body: JSON.stringify({
          trip_id: target.trip_id,
          from_call_id: target.from_call_id,
          to_call_id: target.to_call_id,
          traveler_count: 1,
          seat_class: targetSeat.seat_class,
          currency: booking?.currency || "USD",
        }),
      });
      const newHold = await apiFetch("/holds/acquire", {
        method: "POST",
        idempotencyKey: `exch-hold-${Date.now()}`,
        body: JSON.stringify({
          trip_id: target.trip_id,
          quote_id: quote.id,
          selections: [
            { seat_id: targetSeatId, from_call_id: target.from_call_id, to_call_id: target.to_call_id },
          ],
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
      setOutcomeMsg({ tone: "danger", text: err?.message || tr("The change did not work. Your ticket is still valid.") });
    } finally {
      setProcessing(false);
    }
  };

  const commitExchange = async (exchangeId: string) => {
    await apiFetch(`/exchanges/${exchangeId}/exchange`, {
      method: "POST",
      idempotencyKey: `exch-commit-${exchangeId}`,
      body: JSON.stringify({}),
    });
    setPendingExchange(null);
    setOutcomeMsg({
      tone: "success",
      text: tr("Your ticket was changed. The new one is in My Trips."),
    });
    await refreshBooking();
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
      setOutcomeMsg({ tone: "danger", text: err?.message || tr("The change did not work. Your ticket is still valid.") });
    } finally {
      setProcessing(false);
    }
  };

  /** "+$4.00", "No extra cost", "Same price": what moving to this seat does to the price. */
  const deltaText = (delta: string | number) =>
    Number(delta) > 0 ? `+${formatMoney(delta, booking?.currency)}` : tr("No extra cost");
  const stationName = (d: any, end: "from" | "to") =>
    locale === "km" && d[`${end}_station_km`] ? d[`${end}_station_km`] : tr(d[`${end}_station`]);

  const activeItems = changeableItems(booking);

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<Repeat className="h-5 w-5" />}
        title="Change or Cancel a Ticket"
        subtitle="Move one traveler to another bus or seat, or cancel their ticket"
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
          <TableEmpty message="This booking has no active tickets." />
        </Section>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <Section
            title="1. Choose the Traveler"
            description="The other travelers in this booking keep their tickets"
            className="lg:col-span-5"
          >
            <div className="space-y-4">
              <div>
                <FieldLabel required>Traveler</FieldLabel>
                <Select
                  value={selectedItemId}
                  onChange={setSelectedItemId}
                  options={activeItems.map((it: any) => ({
                    value: it.id,
                    label: [it.traveler?.name_display || tr("Traveler"), it.service_code, it.service_date]
                      .filter(Boolean)
                      .join(" · "),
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
                  {tr("Cancel Ticket")}
                </button>
                <button
                  type="button"
                  onClick={() => setMode("exchange")}
                  className={`khmer-safe rounded-lg py-2 text-xs font-semibold ${
                    mode === "exchange" ? "bg-card text-foreground shadow-xs" : "text-muted-fg"
                  }`}
                >
                  {tr("Change Bus or Seat")}
                </button>
              </div>
            </div>
          </Section>

          <Section
            title={mode === "cancel" ? "2. Your Refund" : "2. Choose the New Bus"}
            description={mode === "cancel" ? "Check the amount before you cancel" : "Your ticket stays valid until the new seat is confirmed"}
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
                      <span className="khmer-safe text-muted-fg">{tr("Ticket Price")}</span>
                      <span className="font-semibold tabular-nums">{formatMoney(preview.item_fare, preview.currency)}</span>
                    </div>
                    <div className="flex justify-between text-danger">
                      <span className="khmer-safe">
                        {tr("Cancellation Fee")}
                      </span>
                      <span className="font-semibold tabular-nums">-{formatMoney(preview.penalty, preview.currency)}</span>
                    </div>
                    <div className="flex justify-between text-xs text-muted-fg">
                      <span className="khmer-safe">{tr("Booking fee (not refunded)")}</span>
                      <span className="tabular-nums">{formatMoney(preview.retained_fee, preview.currency)}</span>
                    </div>
                    <div className="flex justify-between border-t border-border pt-2 text-base font-bold text-success">
                      <span className="khmer-safe">{tr("You Get Back")}</span>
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
                    {processing ? tr("Cancelling...") : tr("Cancel This Ticket")}
                  </Button>
                </div>
              ) : previewFailed ? (
                <div className="space-y-3">
                  <p role="alert" className="khmer-safe text-sm text-danger">
                    {tr("The price could not be calculated. Try again.")}
                  </p>
                  <Button variant="outline" size="sm" onClick={loadPreview}>
                    {tr("Try Again")}
                  </Button>
                </div>
              ) : (
                <p className="khmer-safe text-xs text-muted-fg">{tr("Loading...")}</p>
              )
            ) : (
              <div className="space-y-4">
                {departures === null ? (
                  <p className="khmer-safe text-xs text-muted-fg">{tr("Loading...")}</p>
                ) : departures.length === 0 ? (
                  <TableEmpty message="No other bus on this route has free seats." />
                ) : (
                  <div role="radiogroup" aria-label={tr("New Bus")} className="max-h-80 space-y-2 overflow-y-auto pr-1">
                    {departures.map((d) => {
                      const active = d.trip_id === targetTripId;
                      const cheapest = Math.min(...d.seats.map((s: any) => Number(s.fare_delta)));
                      return (
                        <button
                          key={d.trip_id}
                          type="button"
                          role="radio"
                          aria-checked={active}
                          disabled={d.seats.length === 0}
                          onClick={() => {
                            setTargetTripId(d.trip_id);
                            setTargetSeatId("");
                          }}
                          className={`flex w-full flex-wrap items-center justify-between gap-2 rounded-xl border p-3 text-left transition-colors disabled:opacity-50 ${
                            active ? "border-primary bg-accent" : "border-border hover:border-primary/40"
                          }`}
                        >
                          <span className="min-w-0">
                            <span className="block text-sm font-bold text-foreground tabular-nums">
                              {d.departure_date} · {d.departure_time} → {d.arrival_time}
                            </span>
                            <span className="khmer-safe block text-xs text-muted-fg">
                              {d.service_code} · {stationName(d, "from")} → {stationName(d, "to")}
                              {d.is_current ? ` · ${tr("your current bus")}` : ""}
                            </span>
                          </span>
                          <span className="text-right text-xs">
                            <span className="khmer-safe block font-bold text-foreground">
                              {d.seats.length ? deltaText(cheapest) : tr("Full")}
                            </span>
                            <span className="khmer-safe block text-muted-fg">
                              {d.seats.length} {tr("free seats")}
                            </span>
                          </span>
                        </button>
                      );
                    })}
                  </div>
                )}
                {target && (
                  <div>
                    <FieldLabel required>New Seat</FieldLabel>
                    <Select
                      searchable
                      value={targetSeatId}
                      onChange={setTargetSeatId}
                      options={target.seats.map((s: any) => ({
                        value: s.seat_id,
                        label: `${s.seat_label} · ${tr(seatClassName(s.seat_class))} · ${deltaText(s.fare_delta)}`,
                      }))}
                    />
                  </div>
                )}
                {pendingExchange && (
                  <div className="flex justify-between rounded-xl border border-warning/30 bg-warning-soft p-4 text-sm font-bold text-warning">
                    <span className="khmer-safe">{tr("Price Difference to Pay")}</span>
                    <span className="tabular-nums">{formatMoney(pendingExchange.delta, pendingExchange.currency)}</span>
                  </div>
                )}
                {pendingExchange && (
                  <p className="khmer-safe text-xs text-muted-fg">
                    {tr("You can also pay this in cash at a station counter. Show your booking code there before the seat hold ends.")}
                  </p>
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
                    ? tr("Please wait...")
                    : pendingExchange
                      ? tr("Pay & Change My Ticket")
                      : tr("Change My Ticket")}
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
