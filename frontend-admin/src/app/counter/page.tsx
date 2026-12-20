"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Armchair,
  ArrowRight,
  Bus,
  CheckCircle2,
  CreditCard,
  DollarSign,
  Printer,
  RefreshCw,
  Search,
  Ticket,
  UserPlus,
  Wallet,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import {
  Badge,
  Button,
  FieldLabel,
  Input,
  Modal,
  PageHeader,
  Section,
  Select,
  StatCard,
  statusToTone,
  TableEmpty,
  revealMessage,
} from "@/components/ui";
import { apiFetch, fetchDeskReference, formatDualMoney, formatMoney } from "@/lib/api";

export default function CounterPosDeskPage() {
  const router = useRouter();
  const { authenticated, principalType, can, operator, activeStation, stations, tr, trStatus } = useAuth();

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<{ tone: "success" | "danger" | "info"; text: string } | null>(null);

  // Core data
  const [shifts, setShifts] = useState<any[]>([]);
  const [trips, setTrips] = useState<any[]>([]);
  const [routes, setRoutes] = useState<any[]>([]);
  const [stopCalls, setStopCalls] = useState<any[]>([]);
  const [recentSales, setRecentSales] = useState<any[]>([]);

  // Active POS selection
  const [selectedTripId, setSelectedTripId] = useState<string>("");
  const [availability, setAvailability] = useState<any | null>(null);
  const [loadingAvail, setLoadingAvail] = useState(false);
  const [selectedSeatIds, setSelectedSeatIds] = useState<string[]>([]);
  const [travelerNames, setTravelerNames] = useState<string[]>([""]);
  const [contactPhone, setContactPhone] = useState("");
  const [promoCode, setPromoCode] = useState("");
  const [tenderType, setTenderType] = useState("CASH");
  const [lastIssued, setLastIssued] = useState<any | null>(null);

  // Modals: Open Shift, Close Shift, PNR Lookup
  const [openShiftModal, setOpenShiftModal] = useState(false);
  const [openShiftForm, setOpenShiftForm] = useState({
    till_code: "TILL-PP-01",
    currency: "USD",
    opening_float: "50.00",
  });
  const [closeShiftModal, setCloseShiftModal] = useState(false);
  const [countedCash, setCountedCash] = useState("");

  const [pnrQuery, setPnrQuery] = useState("");
  const [pnrResult, setPnrResult] = useState<any | null>(null);

  const loadBase = useCallback(async () => {
    setLoading(true);
    try {
      const [shfRes, ref, rtRes, csRes] = await Promise.all([
        apiFetch("/shifts?page=1&page_size=50&sort=-created_at").catch(() => ({ items: [] })),
        fetchDeskReference().catch(() => ({ stations: [], routes: [], stop_calls: [], trips: [] })),
        apiFetch("/routes?page=1&page_size=100").catch(() => ({ items: [] })),
        apiFetch("/counter-sales?page=1&page_size=20&sort=-created_at").catch(() => ({ items: [] })),
      ]);
      const shfItems = shfRes.items || [];
      const trpItems = ref.trips.filter(
        (t) => t.status === "published" && new Date(t.scheduled_end).getTime() > Date.now()
      );
      setStopCalls(ref.stop_calls);
      setShifts(shfItems);
      setTrips(trpItems);
      setRoutes(rtRes.items || []);
      setRecentSales(csRes.items || []);

      if (trpItems.length > 0 && !selectedTripId) {
        setSelectedTripId(trpItems[0].id);
      }
    } finally {
      setLoading(false);
    }
  }, [selectedTripId]);

  useEffect(() => {
    if (!authenticated || principalType !== "staff") return;
    loadBase();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authenticated, principalType]);

  const loadAvailability = useCallback(async (tripId: string, fromId = "", toId = "") => {
    if (!tripId) return;
    setLoadingAvail(true);
    setSelectedSeatIds([]);
    try {
      const av = await apiFetch(
        `/trips/${tripId}/availability${fromId && toId ? `?from_call_id=${fromId}&to_call_id=${toId}` : ""}`
      );
      setAvailability(av);
    } catch {
      setAvailability(null);
    } finally {
      setLoadingAvail(false);
    }
  }, []);

  useEffect(() => {
    if (selectedTripId) {
      loadAvailability(selectedTripId);
    }
  }, [selectedTripId, loadAvailability]);

  // Keep traveler name inputs synced with selected seat count
  useEffect(() => {
    const count = Math.max(selectedSeatIds.length, 1);
    setTravelerNames((prev) => {
      if (prev.length === count) return prev;
      if (prev.length < count) return [...prev, ...Array(count - prev.length).fill("")];
      return prev.slice(0, count);
    });
  }, [selectedSeatIds.length]);

  const routeById = useMemo(() => Object.fromEntries(routes.map((r) => [r.id, r])), [routes]);
  const stationById = useMemo(() => Object.fromEntries(stations.map((s) => [s.id, s])), [stations]);
  const openShift = useMemo(() => shifts.find((s) => s.status === "open") || null, [shifts]);
  const rate = Number(operator?.exchange_rate_khr || 4000);

  const seatGridRows = useMemo(() => {
    const list: any[] = availability?.seat_list || [];
    const maxRow = Math.max(...list.map((s) => Number(s.row_no || 0)), 0);
    return Array.from({ length: maxRow }, (_, i) => i + 1);
  }, [availability]);

  const selectedSeats = useMemo(() => {
    const list: any[] = availability?.seat_list || [];
    return list.filter((s) => selectedSeatIds.includes(s.seat_id));
  }, [availability, selectedSeatIds]);

  const toggleSeat = (seat: any) => {
    if (!seat.selectable) return;
    setSelectedSeatIds((prev) => {
      if (prev.includes(seat.seat_id)) return prev.filter((id) => id !== seat.seat_id);
      if (prev.length >= 4) return prev;
      return [...prev, seat.seat_id];
    });
  };

  // --- Actions ---
  const handleOpenShift = async (e: React.FormEvent) => {
    e.preventDefault();
    const stId = activeStation?.id || stations[0]?.id;
    if (!stId) return;
    setBusy(true);
    setBanner(null);
    try {
      await apiFetch("/shifts/open", {
        method: "POST",
        body: JSON.stringify({
          station_id: stId,
          till_code: openShiftForm.till_code.trim() || "TILL-PP-01",
          currency: openShiftForm.currency,
          opening_float: openShiftForm.opening_float || "50.00",
        }),
      });
      setOpenShiftModal(false);
      await loadBase();
      setBanner({ tone: "success", text: tr("Cash shift opened and ready for counter sales.") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Could not open cash shift" });
    } finally {
      setBusy(false);
    }
  };

  const handleCloseShift = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!openShift) return;
    setBusy(true);
    setBanner(null);
    try {
      await apiFetch(`/shifts/${openShift.id}/close`, {
        method: "POST",
        body: JSON.stringify({ counted: countedCash || openShift.opening_float }),
      });
      setCloseShiftModal(false);
      setCountedCash("");
      await loadBase();
      setBanner({ tone: "success", text: tr("Cash shift counted and closed.") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Could not close cash shift" });
    } finally {
      setBusy(false);
    }
  };

  const handleCompleteCounterSale = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!openShift) {
      setBanner({ tone: "danger", text: tr("Please open a cash shift first before selling walk-in tickets.") });
      return;
    }
    if (!availability || selectedSeats.length === 0) {
      setBanner({ tone: "danger", text: tr("Click at least one free seat on the coach map.") });
      return;
    }
    setBusy(true);
    setBanner(null);
    try {
      const travelers = selectedSeats.map((_, i) => ({
        name_display: (travelerNames[i] || "").trim() || `Walk-in Traveler ${i + 1}`,
        category: "ADULT",
      }));
      const res = await apiFetch("/counter-sales/sell", {
        method: "POST",
        idempotencyKey: `pos-${selectedTripId}-${selectedSeatIds.join("-")}-${Date.now()}`,
        body: JSON.stringify({
          shift_id: openShift.id,
          trip_id: selectedTripId,
          from_call_id: availability.from_call_id,
          to_call_id: availability.to_call_id,
          selections: selectedSeats.map((s, idx) => ({ seat_id: s.seat_id, traveler_ref: `T${idx + 1}` })),
          travelers,
          contact: {
            contact_value: contactPhone.trim() || "+85512000000",
            channel: contactPhone.includes("@") ? "email" : "sms",
            purpose: "service",
          },
          promo_code: promoCode.trim() || undefined,
          tender_type: tenderType,
          currency: openShift.currency || "USD",
        }),
      });
      setLastIssued(res);
      setSelectedSeatIds([]);
      setTravelerNames([""]);
      setPromoCode("");
      await Promise.all([loadBase(), loadAvailability(selectedTripId, availability.from_call_id, availability.to_call_id)]);
      setBanner({
        tone: "success",
        text: `${tr("Counter ticket issued")} · PNR: ${res.booking?.pnr || res.pnr || ""}`,
      });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Counter sale failed" });
    } finally {
      setBusy(false);
    }
  };

  const handlePnrLookup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pnrQuery.trim()) return;
    setBusy(true);
    setBanner(null);
    try {
      const res = await apiFetch("/bookings/retrieve", {
        method: "POST",
        body: JSON.stringify({ pnr: pnrQuery.trim().toUpperCase() }),
      });
      setPnrResult(res);
    } catch (err: any) {
      setPnrResult(null);
      setBanner({ tone: "danger", text: err?.message || "Booking PNR not found" });
    } finally {
      setBusy(false);
    }
  };

  /** The passenger picked a dearer seat on their phone and pays the difference here. */
  const handleTakeDifference = async (change: any) => {
    setBusy(true);
    setBanner(null);
    try {
      const res = await apiFetch(`/exchanges/${change.exchange_id}/settle-cash`, {
        method: "POST",
        idempotencyKey: `pos-exchange-${change.exchange_id}`,
        body: JSON.stringify({ shift_id: openShift?.id, finish: true }),
      });
      setBanner(
        res.committed
          ? { tone: "success", text: tr("Money received. The passenger has a new ticket.") }
          : { tone: "danger", text: `${tr("Money received, but the ticket was not changed")}: ${res.commit_error || ""}` }
      );
      const [booking] = await Promise.all([
        apiFetch("/bookings/retrieve", { method: "POST", body: JSON.stringify({ pnr: pnrResult.pnr }) }),
        loadBase(),
      ]);
      setPnrResult(booking);
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Action failed" });
    } finally {
      setBusy(false);
    }
  };

  if (!authenticated || principalType !== "staff") return null;

  const canPos = can("BKG", "view") || can("FIN", "view");
  if (!canPos) {
    return (
      <Section title="Counter POS Desk">
        <TableEmpty message="This workspace requires Counter Sales or Cash Shift permissions." />
      </Section>
    );
  }

  const tripOptions = trips.map((t) => {
    const rt = routeById[t.route_id];
    const tm = t.scheduled_start
      ? new Date(t.scheduled_start).toLocaleTimeString("en-GB", {
          hour: "2-digit",
          minute: "2-digit",
          timeZone: operator?.default_zone || "Asia/Phnom_Penh",
        })
      : "";
    return {
      value: t.id,
      label: `${t.service_code} · ${rt?.route_code || ""} · ${t.service_date} ${tm}`,
    };
  });

  const selectedRouteId = trips.find((t) => t.id === selectedTripId)?.route_id;
  const tripStops = stopCalls.filter((c) => c.route_id === selectedRouteId).sort((a, b) => a.ordinal - b.ordinal);
  const stopById = Object.fromEntries(tripStops.map((c) => [c.id, c]));
  const stopOption = (c: any) => ({ value: c.id, label: stationById[c.station_id]?.display_name || `#${c.ordinal}` });
  const openShiftStation = openShift ? stationById[openShift.station_id] : null;
  const freeSeatCount = (availability?.seat_list || []).filter((s: any) => s.selectable).length;

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<Wallet className="h-5 w-5" />}
        title="Counter Agent POS Desk"
        subtitle="Walk-in visual seat selection, instant cash/KHQR ticket issuance, and live till shift management"
        action={
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" onClick={loadBase} disabled={loading}>
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              {tr("Refresh")}
            </Button>
            {openShift ? (
              <Button variant="secondary" size="sm" onClick={() => setCloseShiftModal(true)}>
                <DollarSign className="h-3.5 w-3.5" />
                {tr("Count & Close Till")}
              </Button>
            ) : (
              <Button variant="primary" size="sm" onClick={() => setOpenShiftModal(true)}>
                <Wallet className="h-3.5 w-3.5" />
                {tr("Open Cash Shift")}
              </Button>
            )}
          </div>
        }
      />

      {/* Till Status KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Active Cash Till"
          value={openShift ? openShift.till_code : tr("Closed")}
          subvalue={
            openShift
              ? `${openShiftStation?.code || "PP"} · ${tr("Float")}: ${formatMoney(openShift.opening_float, openShift.currency)}`
              : "Open a shift to sell tickets"
          }
          icon={<Wallet className="h-5 w-5" />}
          accent={openShift ? "success" : "warning"}
        />
        <StatCard
          label="Open Departures"
          value={trips.length}
          subvalue="Published Shared Inventory"
          icon={<Bus className="h-5 w-5" />}
          accent="primary"
        />
        <StatCard
          label="Free Seats on Selected Coach"
          value={freeSeatCount}
          subvalue={availability ? `${availability.seat_list?.length || 0} ${tr("Total Seats")}` : "Select a departure"}
          icon={<Armchair className="h-5 w-5" />}
          accent="info"
        />
        <StatCard
          label="Recent Counter Sales"
          value={recentSales.length}
          subvalue="Latest Station Window Receipts"
          icon={<Ticket className="h-5 w-5" />}
          accent="primary"
        />
      </div>

      {banner && (
        <div
          key={banner.text}
          ref={revealMessage}
          role="status"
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

      {/* Main Walk-In POS Workspace */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: Departure Picker + Live Interactive Coach Seat Map */}
        <Section
          title="1. Select Departure & Seats"
          description="Click any available green seat (up to 4 per walk-in booking)"
          className="lg:col-span-7"
        >
          <div className="space-y-5">
            <div>
              <FieldLabel required>Published Departure</FieldLabel>
              <Select
                value={selectedTripId}
                onChange={setSelectedTripId}
                options={tripOptions.length > 0 ? tripOptions : [{ value: "", label: tr("No published trips") }]}
                searchable
              />
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <FieldLabel required>From</FieldLabel>
                <Select
                  value={availability?.from_call_id || ""}
                  onChange={(v) => {
                    const after = tripStops.filter((c) => c.dropoff && c.ordinal > (stopById[v]?.ordinal || 0));
                    const keep = after.some((c) => c.id === availability?.to_call_id);
                    loadAvailability(selectedTripId, v, keep ? availability?.to_call_id : after[after.length - 1]?.id);
                  }}
                  options={tripStops.slice(0, -1).filter((c) => c.pickup).map(stopOption)}
                />
              </div>
              <div>
                <FieldLabel required>To</FieldLabel>
                <Select
                  value={availability?.to_call_id || ""}
                  onChange={(v) => loadAvailability(selectedTripId, availability?.from_call_id, v)}
                  options={tripStops
                    .filter((c) => c.dropoff && c.ordinal > (stopById[availability?.from_call_id]?.ordinal || 0))
                    .map(stopOption)}
                />
              </div>
            </div>

            {loadingAvail ? (
              <p className="khmer-safe py-8 text-center text-xs text-muted-fg">{tr("Loading live seat map...")}</p>
            ) : !availability || seatGridRows.length === 0 ? (
              <TableEmpty message="Select a published departure to view live seat availability." />
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center gap-3 text-xs">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded border border-success/50 bg-success-soft" />
                    {tr("Free")}
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded border border-primary bg-primary" />
                    {tr("Selected")}
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded border border-warning/50 bg-warning-soft" />
                    {tr("Held")}
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded border border-border bg-muted" />
                    {tr("Sold")}
                  </span>
                </div>

                <div className="mx-auto max-w-md rounded-3xl border-2 border-border bg-muted/15 p-5">
                  <div className="mb-4 flex items-center justify-between border-b border-border pb-2.5 text-xs font-bold text-muted-fg">
                    <span className="rounded-lg bg-muted px-2.5 py-1 font-mono">DRV</span>
                    <span className="khmer-safe uppercase tracking-wider">{tr("Front of Coach")}</span>
                    <span className="rounded-lg bg-muted px-2.5 py-1 font-mono">DOOR</span>
                  </div>

                  <div className="space-y-2">
                    {seatGridRows.map((rowNo) => (
                      <div key={rowNo} className="grid grid-cols-5 gap-2">
                        {[1, 2, 3, 4, 5].map((colNo) => {
                          if (colNo === 3) {
                            return (
                              <div
                                key={`${rowNo}-${colNo}`}
                                className="flex items-center justify-center font-mono text-[10px] text-muted-fg/50"
                              >
                                {rowNo}
                              </div>
                            );
                          }
                          const seat = (availability.seat_list || []).find(
                            (s: any) => Number(s.row_no) === rowNo && Number(s.col_no) === colNo
                          );
                          if (!seat) return <div key={`${rowNo}-${colNo}`} />;
                          const isSelected = selectedSeatIds.includes(seat.seat_id);
                          const style = isSelected
                            ? "border-primary bg-primary text-primary-fg shadow-sm scale-[1.03]"
                            : seat.selectable
                              ? "border-success/40 bg-success-soft text-success hover:border-success cursor-pointer"
                              : seat.state === "held"
                                ? "border-warning/40 bg-warning-soft text-warning cursor-not-allowed opacity-75"
                                : "border-border bg-muted text-muted-fg cursor-not-allowed opacity-60";
                          return (
                            <button
                              key={seat.seat_id}
                              type="button"
                              disabled={!seat.selectable}
                              onClick={() => toggleSeat(seat)}
                              className={`flex flex-col items-center justify-center rounded-xl border py-2 font-mono text-xs font-bold transition-all ${style}`}
                            >
                              <span>{seat.seat_label}</span>
                              <span className="text-[9px] font-medium opacity-80">
                                {seat.seat_class === "VIP" ? "VIP" : "STD"}
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        </Section>

        {/* Right: Walk-In Checkout Form + Issued Receipt + PNR Lookup */}
        <div className="space-y-6 lg:col-span-5">
          <Section
            title="2. Walk-In Traveler & Cash Checkout"
            description="Atomically locks seats, posts cash receipt, and issues QR tickets"
          >
            <form onSubmit={handleCompleteCounterSale} className="space-y-4">
              <div className="rounded-xl border border-border bg-muted/20 p-3.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="khmer-safe text-muted-fg">{tr("Selected Seats")}</span>
                  <span className="font-mono font-bold text-primary">
                    {selectedSeats.length > 0 ? selectedSeats.map((s) => s.seat_label).join(", ") : "—"}
                  </span>
                </div>
              </div>

              {selectedSeats.map((s, idx) => (
                <div key={s.seat_id}>
                  <FieldLabel required>{`${tr("Traveler")} · ${tr("Seat")} ${s.seat_label}`}</FieldLabel>
                  <Input
                    required
                    value={travelerNames[idx] || ""}
                    onChange={(e) => {
                      const val = e.target.value;
                      setTravelerNames((prev) => prev.map((n, i) => (i === idx ? val : n)));
                    }}
                    placeholder="Sok Dara / សុខ តារា"
                  />
                </div>
              ))}

              {selectedSeats.length === 0 && (
                <div>
                  <FieldLabel>Traveler Name</FieldLabel>
                  <Input disabled value="" placeholder="Select a seat on the coach map first" />
                </div>
              )}

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <FieldLabel required>Phone / Email Contact</FieldLabel>
                  <Input
                    required
                    value={contactPhone}
                    onChange={(e) => setContactPhone(e.target.value)}
                    placeholder="+855 12 345 678"
                  />
                </div>
                <div>
                  <FieldLabel>Tender Type</FieldLabel>
                  <Select
                    value={tenderType}
                    onChange={setTenderType}
                    options={[
                      { value: "CASH", label: "CASH (Drawer)" },
                      { value: "KHQR", label: "KHQR Counter QR" },
                    ]}
                  />
                </div>
              </div>

              <div>
                <FieldLabel>Promo Code (Optional)</FieldLabel>
                <Input
                  value={promoCode}
                  onChange={(e) => setPromoCode(e.target.value.toUpperCase())}
                  placeholder="KHMER1"
                />
              </div>

              <Button
                type="submit"
                variant="primary"
                size="lg"
                className="w-full"
                disabled={busy || !openShift || selectedSeats.length === 0}
              >
                <CreditCard className="h-4 w-4" />
                {busy ? tr("Issuing Tickets...") : tr("Collect Payment & Issue Tickets")}
              </Button>
            </form>
          </Section>

          {/* Last Issued Receipt Card */}
          {lastIssued && (
            <Section
              title="Last Issued Counter Ticket"
              description="Ready for thermal receipt or passenger handoff"
            >
              <div className="space-y-3 rounded-xl border border-success/30 bg-success-soft p-4">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-success">
                    <CheckCircle2 className="h-5 w-5" />
                    <span className="font-mono text-base font-black text-foreground">
                      PNR: {lastIssued.booking?.pnr || lastIssued.pnr}
                    </span>
                  </div>
                  <Badge tone="success" dot>
                    Confirmed
                  </Badge>
                </div>
                <p className="text-xs font-semibold text-foreground tabular-nums">
                  {tr("Collected")}:{" "}
                  {formatDualMoney(lastIssued.booking?.total || lastIssued.total || 0, rate)}
                </p>
                <div className="flex flex-wrap gap-2 pt-1">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => window.print()}
                  >
                    <Printer className="h-3.5 w-3.5" />
                    {tr("Print Receipt")}
                  </Button>
                  {lastIssued.booking?.id && (
                    <Button
                      size="sm"
                      variant="primary"
                      onClick={() => router.push(`/ops/bookings/${lastIssued.booking.id}`)}
                    >
                      {tr("Open Booking")}
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Button>
                  )}
                </div>
              </div>
            </Section>
          )}

          {/* Quick PNR Window Lookup */}
          <Section title="Quick PNR Window Lookup" description="Verify a passenger booking at the counter">
            <form onSubmit={handlePnrLookup} className="flex gap-2">
              <Input
                value={pnrQuery}
                onChange={(e) => setPnrQuery(e.target.value.toUpperCase())}
                placeholder="Enter PNR (e.g. OB26121001)"
              />
              <Button type="submit" variant="secondary" disabled={busy}>
                <Search className="h-4 w-4" />
                {tr("Find")}
              </Button>
            </form>
            {pnrResult && (
              <div className="mt-3 rounded-xl border border-border bg-muted/20 p-3.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-bold text-primary">{pnrResult.pnr}</span>
                  <Badge tone={statusToTone(pnrResult.status)} dot>
                    {trStatus(pnrResult.status)}
                  </Badge>
                </div>
                <p className="mt-1 text-foreground">
                  {formatDualMoney(pnrResult.total || 0, rate)} · {pnrResult.tickets?.filter((t: any) => t.status !== "superseded").length || 0}{" "}
                  {tr("Tickets")}
                </p>
                {(pnrResult.unpaid_changes || []).map((change: any) => (
                  <div key={change.exchange_id} className="mt-3 rounded-lg border border-warning/40 bg-warning-soft p-3">
                    <p className="khmer-safe font-semibold text-warning">
                      {tr("Ticket change waiting for payment")}:{" "}
                      {pnrResult.items?.find((it: any) => it.id === change.item_id)?.traveler?.name_display}
                    </p>
                    <Button
                      size="sm"
                      variant="primary"
                      className="mt-2"
                      disabled={busy || !openShift}
                      onClick={() => handleTakeDifference(change)}
                    >
                      <Wallet className="h-3.5 w-3.5" />
                      {tr("Take Cash")} {formatMoney(change.amount_due, change.currency)}
                    </Button>
                    {!openShift && (
                      <p className="khmer-safe mt-1.5 text-[11px] text-warning">{tr("Open a cash shift first.")}</p>
                    )}
                  </div>
                ))}
                <Button
                  size="sm"
                  variant="outline"
                  className="mt-2"
                  onClick={() => router.push(`/ops/bookings/${pnrResult.id}`)}
                >
                  {tr("Inspect Booking")}
                  <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            )}
          </Section>
        </div>
      </div>

      {/* Modal: Open Cash Shift */}
      <Modal open={openShiftModal} onClose={() => setOpenShiftModal(false)} title="Open Counter Cash Shift">
        <form onSubmit={handleOpenShift} className="space-y-4">
          <div>
            <FieldLabel required>Till Code</FieldLabel>
            <Input
              required
              value={openShiftForm.till_code}
              onChange={(e) => setOpenShiftForm((p) => ({ ...p, till_code: e.target.value }))}
              placeholder="TILL-PP-01"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <FieldLabel required>Currency</FieldLabel>
              <Select
                value={openShiftForm.currency}
                onChange={(v) => setOpenShiftForm((p) => ({ ...p, currency: v }))}
                options={[
                  { value: "USD", label: "USD ($)" },
                  { value: "KHR", label: "KHR (៛)" },
                ]}
              />
            </div>
            <div>
              <FieldLabel required>Opening Float</FieldLabel>
              <Input
                type="number"
                step="0.01"
                required
                value={openShiftForm.opening_float}
                onChange={(e) => setOpenShiftForm((p) => ({ ...p, opening_float: e.target.value }))}
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setOpenShiftModal(false)}>
              {tr("Cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={busy}>
              <UserPlus className="h-4 w-4" />
              {tr("Open Shift")}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Modal: Count & Close Cash Shift */}
      <Modal open={closeShiftModal} onClose={() => setCloseShiftModal(false)} title="Count & Close Cash Till">
        <form onSubmit={handleCloseShift} className="space-y-4">
          <div>
            <FieldLabel required>Physical Counted Cash ({openShift?.currency || "USD"})</FieldLabel>
            <Input
              type="number"
              step="0.01"
              required
              value={countedCash}
              onChange={(e) => setCountedCash(e.target.value)}
              placeholder="50.00"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setCloseShiftModal(false)}>
              {tr("Cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={busy}>
              {tr("Submit Till Count & Close")}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
