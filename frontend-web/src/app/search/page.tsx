"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Bus, Calendar, Clock, Compass, MapPin, Users } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { TripResultsSkeleton } from "@/components/skeletons";
import { Badge, Button, FieldLabel, Input, PageHeader, Section, Select, TableEmpty } from "@/components/ui";
import { apiFetch, formatDualMoney } from "@/lib/api";

export default function PassengerSearchPage() {
  const router = useRouter();
  const { locale, tr } = useAuth();

  const todayIso = new Date().toISOString().slice(0, 10);
  const tomorrowIso = new Date(Date.now() + 86400 * 1000).toISOString().slice(0, 10);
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
    setLoading(true);
    setSearched(true);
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
      setResults([]);
      setReturnResults([]);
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
        {returnDate && (
          <div className="flex items-center justify-between">
            <h2 className="khmer-safe text-base font-bold text-foreground">
              {tr("Outbound Departures")} · {origin} → {destination} ({date})
            </h2>
          </div>
        )}
        {loading ? (
          <TripResultsSkeleton count={3} />
        ) : searched && results.length === 0 ? (
          <Section>
            <TableEmpty message="No published departures match the selected route, date, and passenger count." />
          </Section>
        ) : (
          results.map((trip) => {
            const rate = Number(trip.exchange_rate_khr || 4000);
            const hrs = Math.floor((trip.duration_minutes || 0) / 60);
            const mins = (trip.duration_minutes || 0) % 60;
            return (
              <div
                key={`${trip.trip_id}-${trip.from_call_id}-${trip.to_call_id}`}
                className="flex flex-col justify-between gap-4 rounded-2xl border border-border bg-card p-5 shadow-sm transition-all hover:border-primary/40 sm:flex-row sm:items-center"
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
                    variant="primary"
                    disabled={!trip.sales_enabled}
                    onClick={() => {
                      const qs = new URLSearchParams({
                        trip_id: trip.trip_id,
                        from_call_id: trip.from_call_id,
                        to_call_id: trip.to_call_id,
                        pax: travelers,
                        date: trip.pickup_local_date,
                        svc: trip.service_code,
                        orig: trip.from_station_code,
                        dest: trip.to_station_code,
                      });
                      router.push(`/seats?${qs.toString()}`);
                    }}
                  >
                    <Bus className="h-4 w-4" />
                    {trip.sales_enabled ? tr("Choose Seats") : tr("Sales Paused")}
                  </Button>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Return Search Results (when Return Date is chosen) */}
      {returnDate && (
        <div className="space-y-4 pt-2">
          <div className="flex items-center justify-between">
            <h2 className="khmer-safe text-base font-bold text-foreground">
              {tr("Return Departures")} · {destination} → {origin} ({returnDate})
            </h2>
          </div>
          {searched && returnResults.length === 0 && !loading ? (
            <Section>
              <TableEmpty message="No published return departures match the selected return date and passenger count." />
            </Section>
          ) : (
            returnResults.map((trip) => {
              const rate = Number(trip.exchange_rate_khr || 4000);
              const hrs = Math.floor((trip.duration_minutes || 0) / 60);
              const mins = (trip.duration_minutes || 0) % 60;
              return (
                <div
                  key={`ret-${trip.trip_id}-${trip.from_call_id}-${trip.to_call_id}`}
                  className="flex flex-col justify-between gap-4 rounded-2xl border border-border bg-card p-5 shadow-sm transition-all hover:border-primary/40 sm:flex-row sm:items-center"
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
                        <strong className="text-base font-bold text-foreground tabular-nums">
                          {trip.revised_boarding_local_time || trip.boarding_local_time}
                        </strong>
                        <span className="text-muted-fg">({trip.from_station_code})</span>
                      </div>
                      <ArrowRight className="h-4 w-4 text-muted-fg" />
                      <div className="flex items-center gap-2">
                        <strong className="text-base font-bold text-foreground tabular-nums">
                          {trip.arrival_local_time}
                        </strong>
                        <span className="text-muted-fg">({trip.to_station_code})</span>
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
                      variant="primary"
                      disabled={!trip.sales_enabled}
                      onClick={() => {
                        const qs = new URLSearchParams({
                          trip_id: trip.trip_id,
                          from_call_id: trip.from_call_id,
                          to_call_id: trip.to_call_id,
                          pax: travelers,
                          date: trip.pickup_local_date,
                          svc: trip.service_code,
                          orig: trip.from_station_code,
                          dest: trip.to_station_code,
                        });
                        router.push(`/seats?${qs.toString()}`);
                      }}
                    >
                      <Bus className="h-4 w-4" />
                      {trip.sales_enabled ? tr("Choose Seats") : tr("Sales Paused")}
                    </Button>
                  </div>
                </div>
              );
            })
          )}
        </div>
      )}
    </div>
  );
}
