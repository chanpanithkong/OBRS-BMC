"use client";

import React, { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, ArrowRight, Bus, Calendar, Check, Clock, Compass, MapPin, Users } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { TripResultsSkeleton } from "@/components/skeletons";
import { Badge, Button, FieldLabel, Input, PageHeader, Section, Select, TableEmpty } from "@/components/ui";
import { apiFetch, formatDualMoney, localDate } from "@/lib/api";
import { saveOutboundLeg, saveReturnTrip, seatsQuery } from "@/lib/booking-flow";

/** One departure in the results. In a round trip the button picks the bus instead of opening its seats. */
function TripCard({
  trip,
  travelers,
  picking,
  picked,
  onChoose,
}: {
  trip: any;
  travelers: string;
  picking: boolean;
  picked: boolean;
  onChoose: () => void;
}) {
  const { tr } = useAuth();
  const rate = Number(trip.exchange_rate_khr || 4000);
  const hrs = Math.floor((trip.duration_minutes || 0) / 60);
  const mins = (trip.duration_minutes || 0) % 60;
  return (
    <div
      className={`flex flex-col justify-between gap-4 rounded-2xl border bg-card p-5 shadow-sm transition-all sm:flex-row sm:items-center ${
        picked ? "border-primary ring-2 ring-primary/20" : "border-border hover:border-primary/40"
      }`}
    >
      <div className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="primary">{trip.service_code}</Badge>
          <span className="khmer-safe text-sm font-bold text-foreground">{trip.route_name}</span>
          <Badge tone={trip.available_seats >= Number(travelers) ? "success" : "warning"} dot>
            {`${trip.available_seats} / ${trip.total_seats} ${tr("Seats Free")}`}
          </Badge>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-sm">
          <div className="flex items-center gap-2">
            <Clock className="h-4 w-4 text-primary" />
            {trip.revised_boarding_local_time ? (
              <span className="tabular-nums">
                <span className="mr-1.5 text-muted-fg line-through">{trip.boarding_local_time}</span>
                <strong className="text-warning">{trip.revised_boarding_local_time}</strong>
              </span>
            ) : (
              <strong className="text-base font-bold text-foreground tabular-nums">
                {trip.boarding_local_time}
              </strong>
            )}
            <span className="text-muted-fg">({trip.from_station_code})</span>
          </div>
          <ArrowRight className="h-4 w-4 text-muted-fg" />
          <div className="flex items-center gap-2">
            <strong className="text-base font-bold text-foreground tabular-nums">
              {trip.arrival_local_time}
            </strong>
            <span className="text-muted-fg">({trip.to_station_code})</span>
            {trip.arrival_local_date !== trip.pickup_local_date && (
              <Badge tone="info">{`+1 (${trip.arrival_local_date})`}</Badge>
            )}
          </div>
          <span className="text-xs text-muted-fg tabular-nums">
            · {hrs}h {mins}m
          </span>
        </div>

        <div className="khmer-safe flex flex-wrap items-center gap-4 text-xs text-muted-fg">
          <span className="inline-flex items-center gap-1">
            <MapPin className="h-3.5 w-3.5 text-primary" />
            {trip.from_boarding_address}
          </span>
          <span className="inline-flex items-center gap-1">
            <Calendar className="h-3.5 w-3.5" />
            {trip.pickup_local_date}
          </span>
          <span className="inline-flex items-center gap-1">
            <Users className="h-3.5 w-3.5" />
            {travelers} {tr("Traveler(s)")}
          </span>
        </div>
      </div>

      <div className="flex flex-row items-center justify-between gap-4 border-t border-border pt-3 sm:flex-col sm:items-end sm:border-t-0 sm:pt-0">
        <div className="text-left sm:text-right">
          <p className="khmer-safe text-[11px] uppercase tracking-wider text-muted-fg">
            {tr("Starting Fare / Seat")}
          </p>
          <p className="text-lg font-extrabold text-foreground tabular-nums">
            {formatDualMoney(trip.starting_fare, rate)}
          </p>
        </div>
        <Button
          variant={picking && !picked ? "outline" : "primary"}
          disabled={!trip.sales_enabled || trip.available_seats < Number(travelers)}
          aria-pressed={picking ? picked : undefined}
          onClick={onChoose}
        >
          {picked ? <Check className="h-4 w-4" /> : <Bus className="h-4 w-4" />}
          {!trip.sales_enabled
            ? tr("Sales Paused")
            : trip.available_seats < Number(travelers)
              ? tr("Not Enough Seats")
              : !picking
                ? tr("Choose Seats")
                : picked
                  ? tr("Chosen")
                  : tr("Choose This Bus")}
        </Button>
      </div>
    </div>
  );
}

export default function PassengerSearchPage() {
  const router = useRouter();
  const { locale, tr } = useAuth();

  const todayIso = localDate();
  const tomorrowIso = localDate(1);
  const [stations, setStations] = useState<any[]>([]);
  const [origin, setOrigin] = useState("PP");
  const [destination, setDestination] = useState("SR");
  const [date, setDate] = useState(tomorrowIso);
  const [returnDate, setReturnDate] = useState("");
  const [travelers, setTravelers] = useState("2");
  const [results, setResults] = useState<any[]>([]);
  const [returnResults, setReturnResults] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);
  const [problem, setProblem] = useState("");
  const [promo, setPromo] = useState("");
  // The search the results belong to; the form above may already have been changed
  const [shown, setShown] = useState({ origin: "", destination: "", date: "", returnDate: "", travelers: "2" });
  const [outboundKey, setOutboundKey] = useState("");
  const [returnKey, setReturnKey] = useState("");
  const returnRef = useRef<HTMLDivElement>(null);

  const tripKey = (t: any) => `${t.trip_id}-${t.from_call_id}-${t.to_call_id}`;
  const roundTrip = Boolean(shown.returnDate);
  const searchedTravelers = shown.travelers;
  const outboundTrip = results.find((t) => tripKey(t) === outboundKey);
  const returnTrip = returnResults.find((t) => tripKey(t) === returnKey);

  const openSeats = (trip: any, back: any | null) => {
    const extra: Record<string, string> = promo ? { promo } : {};
    saveOutboundLeg(null);
    saveReturnTrip(back ? seatsQuery(back, searchedTravelers, { ...extra, leg: "return" }) : null);
    router.push(`/seats?${seatsQuery(trip, searchedTravelers, back ? { ...extra, leg: "outbound" } : extra)}`);
  };

  useEffect(() => {
    apiFetch("/public/stations", { skipAuth: true })
      .then((res) => {
        const list = res.items || [];
        setStations(list);
      })
      .catch(() => {});
  }, []);

  const runSearch = async (
    e?: React.FormEvent,
    overrides?: { origin?: string; destination?: string; date?: string; returnDate?: string; travelers?: string }
  ) => {
    if (e) e.preventDefault();
    const o = overrides?.origin ?? origin;
    const d = overrides?.destination ?? destination;
    const dt = overrides?.date ?? date;
    const retDt = overrides?.returnDate ?? returnDate;
    const trv = overrides?.travelers ?? travelers;
    setSearched(true);
    setResults([]);
    setReturnResults([]);
    setOutboundKey("");
    setReturnKey("");
    setShown({ origin: o, destination: d, date: dt, returnDate: retDt, travelers: trv });
    const invalid =
      o === d
        ? "Choose two different stations."
        : dt < todayIso
          ? "That date has passed. Choose today or a later date."
          : retDt && retDt < dt
            ? "The return date must be on or after the departure date."
            : "";
    setProblem(invalid);
    if (invalid) return;
    setLoading(true);
    try {
      const qs = new URLSearchParams({
        origin: o,
        destination: d,
        date: dt,
        travelers: trv,
      });
      const outPromise = apiFetch(`/trips/search?${qs.toString()}`, { skipAuth: true });
      const retPromise = retDt
        ? apiFetch(
            `/trips/search?${new URLSearchParams({
              origin: d,
              destination: o,
              date: retDt,
              travelers: trv,
            }).toString()}`,
            { skipAuth: true }
          )
        : Promise.resolve({ items: [] });

      const [outRes, retRes] = await Promise.all([outPromise, retPromise]);
      setResults(outRes.items || []);
      setReturnResults(retRes.items || []);
    } catch {
      setProblem("The search did not work. Check your connection and try again.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      const qOrigin = params.get("origin") || "PP";
      const qDest = params.get("destination") || "SR";
      const qDate = params.get("date") || tomorrowIso;
      const qReturnDate = params.get("return_date") || "";
      const qTravelers = params.get("travelers") || "2";
      setOrigin(qOrigin);
      setDestination(qDest);
      setDate(qDate);
      setReturnDate(qReturnDate);
      setTravelers(qTravelers);
      setPromo(params.get("promo") || "");
      runSearch(undefined, {
        origin: qOrigin,
        destination: qDest,
        date: qDate,
        returnDate: qReturnDate,
        travelers: qTravelers,
      });
    } else {
      runSearch();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const stationOptions = stations.map((s) => ({
    value: s.code,
    label: `${s.code} — ${locale === "km" && s.display_name_km ? s.display_name_km : tr(s.display_name)}`,
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<Compass className="h-5 w-5" />}
        title="Find a Bus Departure"
        subtitle="Search published intercity departures with live seat availability"
      />

      <Section title="Journey Search" description="Select origin terminal, destination terminal, departure & optional return date, and passenger count">
        <form onSubmit={runSearch} className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          <div className="flex flex-col justify-end">
            <FieldLabel required>Origin Station</FieldLabel>
            <Select
              value={origin}
              onChange={setOrigin}
              options={
                stationOptions.length
                  ? stationOptions
                  : [
                      { value: "PP", label: "PP — Phnom Penh" },
                      { value: "BTB", label: "BTB — Battambang" },
                    ]
              }
            />
          </div>
          <div className="flex flex-col justify-end">
            <FieldLabel required>Destination Station</FieldLabel>
            <Select
              value={destination}
              onChange={setDestination}
              options={
                stationOptions.length
                  ? stationOptions
                  : [
                      { value: "SR", label: "SR — Siem Reap" },
                      { value: "BTB", label: "BTB — Battambang" },
                      { value: "SHV", label: "SHV — Sihanoukville" },
                    ]
              }
            />
          </div>
          <div className="flex flex-col justify-end">
            <FieldLabel required>Departure Date</FieldLabel>
            <Input
              type="date"
              required
              min={todayIso}
              value={date}
              onChange={(e) => {
                const nextStart = e.target.value;
                setDate(nextStart);
                if (returnDate && nextStart && returnDate < nextStart) {
                  setReturnDate(nextStart);
                }
              }}
            />
          </div>
          <div className="flex flex-col justify-end">
            <FieldLabel>Return Date</FieldLabel>
            <Input
              type="date"
              min={date || todayIso}
              value={returnDate}
              onChange={(e) => setReturnDate(e.target.value)}
            />
          </div>
          <div className="flex flex-col justify-end">
            <FieldLabel required>Travelers</FieldLabel>
            <Select
              value={travelers}
              onChange={setTravelers}
              options={[
                { value: "1", label: "1 Traveler" },
                { value: "2", label: "2 Travelers" },
                { value: "3", label: "3 Travelers" },
                { value: "4", label: "4 Travelers" },
                { value: "5", label: "5 Travelers" },
              ]}
            />
          </div>
          <div className="flex flex-col justify-end">
            <Button type="submit" variant="primary" className="w-full" disabled={loading}>
              {loading ? tr("Searching...") : tr("Search Buses")}
            </Button>
          </div>
        </form>
      </Section>

      {/* Outbound Search Results */}
      <div className="space-y-4">
        {roundTrip && (
          <h2 className="khmer-safe text-base font-bold text-foreground">
            {tr("Outbound Departures")} · {shown.origin} → {shown.destination} ({shown.date})
          </h2>
        )}
        {loading ? (
          <TripResultsSkeleton count={3} />
        ) : problem ? (
          <div className="khmer-safe flex items-center gap-2 rounded-xl border border-danger/25 bg-danger-soft px-4 py-3 text-sm font-medium text-danger">
            <AlertCircle className="h-4 w-4 shrink-0" />
            {tr(problem)}
          </div>
        ) : searched && results.length === 0 ? (
          <Section>
            <TableEmpty message="No buses run on this route that day. Try another date or route." />
          </Section>
        ) : (
          results.map((trip) => (
            <TripCard
              key={tripKey(trip)}
              trip={trip}
              travelers={searchedTravelers}
              picking={roundTrip}
              picked={roundTrip && tripKey(trip) === outboundKey}
              onChoose={() => {
                if (!roundTrip) return openSeats(trip, null);
                setOutboundKey(tripKey(trip));
                returnRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
              }}
            />
          ))
        )}
      </div>

      {/* Return Search Results (when Return Date is chosen) */}
      {roundTrip && !loading && !problem && (
        <div ref={returnRef} className="scroll-mt-32 space-y-4 pt-2">
          <h2 className="khmer-safe text-base font-bold text-foreground">
            {tr("Return Departures")} · {shown.destination} → {shown.origin} ({shown.returnDate})
          </h2>
          {returnResults.length === 0 ? (
            <Section>
              <TableEmpty message="No return buses run that day. Try another return date, or continue one way." />
            </Section>
          ) : (
            returnResults.map((trip) => (
              <TripCard
                key={`ret-${tripKey(trip)}`}
                trip={trip}
                travelers={searchedTravelers}
                picking
                picked={tripKey(trip) === returnKey}
                onChoose={() => setReturnKey(tripKey(trip) === returnKey ? "" : tripKey(trip))}
              />
            ))
          )}
        </div>
      )}

      {roundTrip && outboundTrip && (
        <div className="sticky bottom-3 z-30 flex flex-col gap-3 rounded-2xl border border-primary/30 bg-card p-4 shadow-xl sm:flex-row sm:items-center sm:justify-between">
          <div className="khmer-safe text-xs text-muted-fg">
            <p>
              {tr("Outbound")}:{" "}
              <strong className="text-foreground">
                {outboundTrip.service_code} · {outboundTrip.pickup_local_date} {outboundTrip.boarding_local_time}
              </strong>
            </p>
            <p className="mt-0.5">
              {tr("Return")}:{" "}
              <strong className="text-foreground">
                {returnTrip
                  ? `${returnTrip.service_code} · ${returnTrip.pickup_local_date} ${returnTrip.boarding_local_time}`
                  : tr("Not chosen yet")}
              </strong>
            </p>
          </div>
          <Button variant="primary" size="lg" onClick={() => openSeats(outboundTrip, returnTrip)}>
            {returnTrip ? tr("Choose Seats") : tr("Continue One Way")}
            <ArrowRight className="h-4 w-4" />
          </Button>
        </div>
      )}
    </div>
  );
}
