"use client";

import React, { Suspense, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, ArrowRight, Armchair, Check, ListChecks } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { CoachSeatMapSkeleton } from "@/components/skeletons";
import { Badge, Button, PageHeader, Section, TableEmpty } from "@/components/ui";
import { apiFetch, formatMoney } from "@/lib/api";
import {
  CartLeg,
  readOutboundLeg,
  readReturnTrip,
  saveCart,
  saveOutboundLeg,
  seatClassName,
} from "@/lib/booking-flow";

function ChooseSeatsContent() {
  const router = useRouter();
  const sp = useSearchParams();
  const { tr } = useAuth();

  const tripId = sp.get("trip_id") || "";
  const fromCallId = sp.get("from_call_id") || "";
  const toCallId = sp.get("to_call_id") || "";
  const paxCount = Math.max(Number(sp.get("pax") || "1"), 1);
  const serviceCode = sp.get("svc") || "T01";
  const origCode = sp.get("orig") || "PP";
  const destCode = sp.get("dest") || "SR";
  const svcDate = sp.get("date") || "";
  const promoCode = sp.get("promo") || "";
  const leg = sp.get("leg"); // "outbound" or "return" in a round trip

  const [avail, setAvail] = useState<any | null>(null);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [viewMode, setViewMode] = useState<"both" | "grid" | "list">("both");
  const [loading, setLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);

  // A phone shows one view at a time; the map comes first
  useEffect(() => {
    if (window.innerWidth < 1024) setViewMode("grid");
  }, []);

  useEffect(() => {
    setSelectedIds([]);
    setLoadFailed(false);
    setLoading(true);
    if (!tripId) {
      setLoading(false);
      return;
    }
    const qs = new URLSearchParams();
    if (fromCallId) qs.set("from_call_id", fromCallId);
    if (toCallId) qs.set("to_call_id", toCallId);
    apiFetch(`/trips/${tripId}/availability?${qs.toString()}`, { skipAuth: true })
      .then((res) => setAvail(res))
      .catch(() => {
        setAvail(null);
        setLoadFailed(true);
      })
      .finally(() => setLoading(false));
  }, [tripId, fromCallId, toCallId]);

  const toggleSeat = (seat: any) => {
    if (!seat.selectable) return;
    setSelectedIds((prev) => {
      if (prev.includes(seat.seat_id)) {
        return prev.filter((id) => id !== seat.seat_id);
      }
      if (prev.length >= paxCount) {
        return [...prev.slice(1), seat.seat_id];
      }
      return [...prev, seat.seat_id];
    });
  };

  const rowsByNumber = useMemo(() => {
    const grid: any[] = avail?.seat_grid || [];
    const grouped: Record<number, any[]> = {};
    for (const cell of grid) {
      const r = Number(cell.row_no ?? 0);
      if (!grouped[r]) grouped[r] = [];
      grouped[r].push(cell);
    }
    for (const k of Object.keys(grouped)) {
      grouped[Number(k)].sort((a, b) => Number(a.col_no) - Number(b.col_no));
    }
    return Object.entries(grouped).sort((a, b) => Number(a[0]) - Number(b[0]));
  }, [avail]);

  const selectedSeats = useMemo(() => {
    const list: any[] = avail?.seat_list || [];
    return list.filter((s) => selectedIds.includes(s.seat_id));
  }, [avail, selectedIds]);

  const currency = avail?.currency || "USD";
  const fares: Record<string, string> = avail?.fares || {};
  const selectedTotal = selectedSeats.reduce((sum, s) => sum + Number(s.fare || 0), 0);

  const handleContinue = () => {
    const chosen: CartLeg = {
      trip_id: tripId,
      from_call_id: avail?.from_call_id || fromCallId,
      to_call_id: avail?.to_call_id || toCallId,
      layout_revision: avail?.layout_revision || 1,
      service_code: serviceCode,
      orig: origCode,
      dest: destCode,
      date: svcDate,
      seats: selectedSeats,
    };
    const returnTrip = leg === "outbound" ? readReturnTrip() : null;
    if (returnTrip) {
      saveOutboundLeg(chosen);
      window.scrollTo({ top: 0 });
      router.push(`/seats?${returnTrip}`);
      return;
    }
    const outbound = leg === "return" ? readOutboundLeg() : null;
    saveCart({
      ...(outbound ? { ...outbound, return_leg: chosen } : chosen),
      promo_code: promoCode || undefined,
    });
    router.push("/checkout/quote");
  };

  const stateBadgeTone = (st: string) => {
    if (st === "free") return "success";
    if (st === "held") return "warning";
    if (st === "sold") return "danger";
    return "neutral";
  };

  if (!tripId) {
    return (
      <Section title="Choose Seats">
        <TableEmpty message="Select a bus departure first from Find a Bus." />
        <div className="mt-4 flex justify-center">
          <Button onClick={() => router.push("/search")}>{tr("Go to Find a Bus")}</Button>
        </div>
      </Section>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<Armchair className="h-5 w-5" />}
        title={leg === "outbound" ? "Choose Outbound Seats" : leg === "return" ? "Choose Return Seats" : "Choose Your Seats"}
        subtitle="Tap a free seat on the map to choose it"
        action={
          <Button variant="outline" size="sm" onClick={() => router.push("/search")}>
            <ArrowLeft className="h-3.5 w-3.5" />
            {tr("Change Departure")}
          </Button>
        }
      />

      {/* Persistent Passenger Journey Context Bar (Section 14.1) */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-primary/20 bg-accent/50 px-5 py-3.5 text-xs">
        <div className="flex flex-wrap items-center gap-3">
          <Badge tone="primary">{serviceCode}</Badge>
          <span className="font-bold text-foreground">
            {origCode} → {destCode}
          </span>
          {svcDate && <span className="text-muted-fg tabular-nums">{svcDate}</span>}
          <span className="khmer-safe text-muted-fg">
            · {tr("Required Seats")}: <strong className="text-foreground">{selectedIds.length} / {paxCount}</strong>
          </span>
        </div>
        <div className="inline-flex rounded-lg border border-border bg-card p-0.5">
          {(["both", "grid", "list"] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => setViewMode(m)}
              className={`khmer-safe ${m === "both" ? "hidden lg:inline-block" : ""} rounded-md px-2.5 py-1 text-xs font-semibold capitalize ${
                viewMode === m ? "bg-primary text-primary-fg" : "text-muted-fg"
              }`}
            >
              {tr(m === "both" ? "Map + List" : m === "grid" ? "Seat Map" : "Seat List")}
            </button>
          ))}
        </div>
      </div>

      {/* Seat Legend (NFR-22: Text equivalents in both locales) */}
      <div className="flex flex-wrap items-center gap-3 text-xs">
        <Badge tone="success" dot>Free</Badge>
        <Badge tone="primary" dot>Selected</Badge>
        <Badge tone="warning" dot>Held</Badge>
        <Badge tone="danger" dot>Sold</Badge>
        <Badge tone="neutral" dot>Blocked</Badge>
        <span className="ml-auto flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-fg">
          {Object.entries(fares).map(([seatClass, fare]) => (
            <span key={seatClass} className="khmer-safe">
              {tr(seatClassName(seatClass))}:{" "}
              <strong className="text-foreground tabular-nums">{formatMoney(fare, currency)}</strong>
            </span>
          ))}
        </span>
      </div>

      {loading ? (
        <CoachSeatMapSkeleton />
      ) : loadFailed ? (
        <Section>
          <TableEmpty message="The seats could not be loaded. Go back and choose the bus again." />
        </Section>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Visual Coach Deck Grid */}
          {(viewMode === "both" || viewMode === "grid") && (
            <Section
              title="Seat Map"
              className={viewMode === "both" ? "lg:col-span-6" : "lg:col-span-8"}
            >
              <div className="mx-auto max-w-sm space-y-2 rounded-2xl border border-border bg-muted/30 p-4">
                {rowsByNumber.map(([rowNum, cells]) => (
                  <div key={rowNum} className="grid grid-cols-5 gap-2">
                    {cells.map((cell, idx) => {
                      if (cell.kind !== "seat") {
                        return (
                          <div
                            key={`${rowNum}-${idx}`}
                            className="flex h-11 items-center justify-center rounded-lg text-[10px] font-bold uppercase text-muted-fg"
                          >
                            {cell.kind === "driver" ? tr("Driver") : ""}
                          </div>
                        );
                      }
                      const isSel = selectedIds.includes(cell.seat_id);
                      let btnCls = "border-success/30 bg-success-soft text-success hover:border-success";
                      if (isSel) btnCls = "border-primary bg-primary text-primary-fg shadow-md";
                      else if (cell.state === "sold") btnCls = "border-danger/25 bg-danger-soft text-danger opacity-60 cursor-not-allowed";
                      else if (cell.state === "held") btnCls = "border-warning/30 bg-warning-soft text-warning opacity-70 cursor-not-allowed";
                      else if (cell.state === "blocked" || !cell.selectable) btnCls = "border-border bg-muted text-muted-fg opacity-50 cursor-not-allowed";

                      return (
                        <button
                          key={cell.seat_id}
                          type="button"
                          disabled={!cell.selectable}
                          aria-pressed={isSel}
                          aria-label={`${tr("Seat")} ${cell.seat_label} — ${tr(cell.state)} (${tr(seatClassName(cell.seat_class))}${
                            fares[cell.seat_class] ? `, ${formatMoney(fares[cell.seat_class], currency)}` : ""
                          })`}
                          onClick={() => toggleSeat(cell)}
                          className={`flex h-11 flex-col items-center justify-center rounded-xl border text-xs font-bold transition-all tabular-nums ${btnCls}`}
                        >
                          <span>{cell.seat_label}</span>
                          <span className="text-[9px] font-normal opacity-80">{cell.seat_class.slice(0, 3)}</span>
                        </button>
                      );
                    })}
                  </div>
                ))}
              </div>
            </Section>
          )}

          {/* Accessible Labeled Seat List Parity (FR-034, NFR-21) */}
          {(viewMode === "both" || viewMode === "list") && (
            <Section
              title="Seat List"
              description="The same seats as a list"
              className={viewMode === "both" ? "lg:col-span-6" : "lg:col-span-8"}
            >
              <div className="max-h-[460px] divide-y divide-border overflow-y-auto rounded-xl border border-border">
                {(avail?.seat_list || []).map((seat: any) => {
                  const isSel = selectedIds.includes(seat.seat_id);
                  return (
                    <div
                      key={seat.seat_id}
                      className="flex items-center justify-between gap-3 px-4 py-2.5 hover:bg-card-hover"
                    >
                      <div>
                        <p className="font-mono text-xs font-bold text-foreground">
                          {tr("Seat")} {seat.seat_label} · <span className="font-sans font-medium">{tr(seatClassName(seat.seat_class))}</span>
                          {seat.fare ? <span className="font-sans font-medium"> · {formatMoney(seat.fare, currency)}</span> : null}
                        </p>
                        <p className="khmer-safe text-[11px] text-muted-fg">
                          {tr("Deck")} {seat.deck}, {tr("Row")} {seat.row_no}
                          {Array.isArray(seat.accessibility_features) && seat.accessibility_features.length > 0
                            ? ` · ${seat.accessibility_features.join(", ")}`
                            : ""}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge tone={isSel ? "primary" : stateBadgeTone(seat.state)}>
                          {isSel ? "Selected" : seat.state.charAt(0).toUpperCase() + seat.state.slice(1)}
                        </Badge>
                        <Button
                          size="sm"
                          variant={isSel ? "primary" : "outline"}
                          disabled={!seat.selectable}
                          onClick={() => toggleSeat(seat)}
                        >
                          {isSel ? <Check className="h-3.5 w-3.5" /> : <ListChecks className="h-3.5 w-3.5" />}
                          {isSel ? tr("Selected") : tr("Select")}
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </Section>
          )}
        </div>
      )}

      {/* Always in view, so the next step never needs scrolling */}
      <div className="sticky bottom-3 z-30 flex items-center justify-between gap-3 rounded-2xl border border-border bg-card p-3.5 shadow-xl sm:p-5">
        <div className="min-w-0">
          <p className="khmer-safe text-xs text-muted-fg">
            {tr("Selected Seats")} ({selectedIds.length} / {paxCount})
          </p>
          <p className="mt-0.5 truncate text-sm font-bold text-foreground tabular-nums">
            {selectedSeats.length > 0
              ? `${selectedSeats.map((s) => s.seat_label).join(", ")} · ${formatMoney(selectedTotal, currency)}`
              : tr("None selected yet")}
          </p>
        </div>
        <Button
          variant="primary"
          size="lg"
          disabled={selectedSeats.length !== paxCount}
          onClick={handleContinue}
          className="shrink-0"
        >
          {tr(leg === "outbound" ? "Next: Return Seats" : "Continue")}
          <ArrowRight className="h-4 w-4" />
        </Button>
      </div>
    </div>
  );
}

export default function ChooseSeatsPage() {
  return (
    <Suspense fallback={<CoachSeatMapSkeleton />}>
      <ChooseSeatsContent />
    </Suspense>
  );
}
