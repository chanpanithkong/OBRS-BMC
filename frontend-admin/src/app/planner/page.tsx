"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Armchair,
  ArrowRight,
  Bus,
  Calendar,
  CalendarDays,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Compass,
  Layers,
  MapPin,
  Plus,
  RefreshCw,
  Route as RouteIcon,
  Send,
  Sparkles,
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
} from "@/components/ui";
import { apiFetch } from "@/lib/api";

type PlannerTab = "routes" | "layouts" | "calendars" | "timetable";

const WEEKDAYS = [
  { code: "MON", short: "M" },
  { code: "TUE", short: "T" },
  { code: "WED", short: "W" },
  { code: "THU", short: "T" },
  { code: "FRI", short: "F" },
  { code: "SAT", short: "S" },
  { code: "SUN", short: "S" },
];

interface DraftSeatCell {
  seat_label: string;
  deck: number;
  row_no: number;
  col_no: number;
  seat_class: "STANDARD" | "VIP" | "SLEEPER";
}

function buildTemplateSeats(preset: "coach40" | "vip32" | "sleeper24"): DraftSeatCell[] {
  const rows = preset === "coach40" ? 10 : preset === "vip32" ? 8 : 8;
  const cols = preset === "sleeper24" ? [1, 2, 5] : [1, 2, 4, 5];
  const colLetter: Record<number, string> = { 1: "A", 2: "B", 4: "C", 5: "D" };
  const out: DraftSeatCell[] = [];
  for (let r = 1; r <= rows; r++) {
    for (const c of cols) {
      const seatClass: "STANDARD" | "VIP" | "SLEEPER" =
        preset === "sleeper24" ? "SLEEPER" : preset === "vip32" || r <= 2 ? "VIP" : "STANDARD";
      out.push({
        seat_label: `${String(r).padStart(2, "0")}${colLetter[c]}`,
        deck: 1,
        row_no: r,
        col_no: c,
        seat_class: seatClass,
      });
    }
  }
  return out;
}

function isoAddDays(base: Date, days: number): string {
  const d = new Date(base);
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

function startOfWeekMonday(d: Date): Date {
  const copy = new Date(d);
  const day = copy.getDay();
  const diff = day === 0 ? -6 : 1 - day;
  copy.setDate(copy.getDate() + diff);
  copy.setHours(0, 0, 0, 0);
  return copy;
}

export default function ServicePlannerStudioPage() {
  const router = useRouter();
  const { authenticated, principalType, can, tr, trStatus } = useAuth();

  const [tab, setTab] = useState<PlannerTab>("routes");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<{ tone: "success" | "danger" | "info"; text: string } | null>(null);

  // Core planning datasets
  const [stations, setStations] = useState<any[]>([]);
  const [routes, setRoutes] = useState<any[]>([]);
  const [stopCalls, setStopCalls] = useState<any[]>([]);
  const [distances, setDistances] = useState<any[]>([]);
  const [layouts, setLayouts] = useState<any[]>([]);
  const [seats, setSeats] = useState<any[]>([]);
  const [vehicles, setVehicles] = useState<any[]>([]);
  const [calendars, setCalendars] = useState<any[]>([]);
  const [trips, setTrips] = useState<any[]>([]);

  // Tab 1: Route Corridor Builder state
  const [selectedRouteId, setSelectedRouteId] = useState<string>("");
  const [newRouteModal, setNewRouteModal] = useState(false);
  const [newRouteForm, setNewRouteForm] = useState({ route_code: "", display_name: "", revision: "1" });
  const [addStopForm, setAddStopForm] = useState({ station_id: "", pickup: true, dropoff: true, distance_km: "120" });

  // Tab 2: Visual Coach Layout Designer state
  const [selectedLayoutId, setSelectedLayoutId] = useState<string>("");
  const [newLayoutModal, setNewLayoutModal] = useState(false);
  const [newLayoutForm, setNewLayoutForm] = useState<{
    layout_code: string;
    display_name: string;
    preset: "coach40" | "vip32" | "sleeper24";
  }>({ layout_code: "", display_name: "", preset: "coach40" });
  const [draftSeats, setDraftSeats] = useState<DraftSeatCell[]>([]);

  // Tab 3: Calendar & Schedule Generator state
  const todayStr = new Date().toISOString().slice(0, 10);
  const nextWeekStr = isoAddDays(new Date(), 14);
  const [calForm, setCalForm] = useState({
    route_id: "",
    weekdays: ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"],
    valid_from: todayStr,
    valid_to: nextWeekStr,
    departure_local_time: "08:00",
  });
  const [matModalCal, setMatModalCal] = useState<any | null>(null);
  const [matForm, setMatForm] = useState({
    layout_id: "",
    vehicle_id: "",
    service_prefix: "EXP",
    departure_time: "08:00",
  });

  // Tab 4: Weekly Timetable Board state
  const [weekStart, setWeekStart] = useState<Date>(() => startOfWeekMonday(new Date()));
  const [ttRouteFilter, setTtRouteFilter] = useState<string>("ALL");
  const [ttStatusFilter, setTtStatusFilter] = useState<string>("ALL");

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [stRes, rtRes, scRes, distRes, layRes, seatRes, vehRes, calRes, trpRes] = await Promise.all([
        apiFetch("/stations?page=1&page_size=200").catch(() => ({ items: [] })),
        apiFetch("/routes?page=1&page_size=200").catch(() => ({ items: [] })),
        apiFetch("/stop-calls?page=1&page_size=500").catch(() => ({ items: [] })),
        apiFetch("/distances?page=1&page_size=500").catch(() => ({ items: [] })),
        apiFetch("/layouts?page=1&page_size=100").catch(() => ({ items: [] })),
        apiFetch("/seats?page=1&page_size=1000").catch(() => ({ items: [] })),
        apiFetch("/vehicles?page=1&page_size=200").catch(() => ({ items: [] })),
        apiFetch("/calendars?page=1&page_size=200").catch(() => ({ items: [] })),
        apiFetch("/trips?page=1&page_size=200&sort=-service_date").catch(() => ({ items: [] })),
      ]);
      const stItems = stRes.items || [];
      const rtItems = rtRes.items || [];
      const layItems = layRes.items || [];
      const vehItems = vehRes.items || [];

      setStations(stItems);
      setRoutes(rtItems);
      setStopCalls(scRes.items || []);
      setDistances(distRes.items || []);
      setLayouts(layItems);
      setSeats(seatRes.items || []);
      setVehicles(vehItems);
      setCalendars(calRes.items || []);
      setTrips(trpRes.items || []);

      if (rtItems.length > 0 && !selectedRouteId) setSelectedRouteId(rtItems[0].id);
      if (layItems.length > 0 && !selectedLayoutId) setSelectedLayoutId(layItems[0].id);
      if (stItems.length > 0 && !addStopForm.station_id) {
        setAddStopForm((prev) => ({ ...prev, station_id: stItems[0].id }));
      }
      if (rtItems.length > 0 && !calForm.route_id) {
        setCalForm((prev) => ({ ...prev, route_id: rtItems[0].id }));
      }
      if (layItems.length > 0 && !matForm.layout_id) {
        setMatForm((prev) => ({ ...prev, layout_id: layItems[0].id, vehicle_id: vehItems[0]?.id || "" }));
      }
    } finally {
      setLoading(false);
    }
  }, [selectedRouteId, selectedLayoutId, addStopForm.station_id, calForm.route_id, matForm.layout_id]);

  useEffect(() => {
    if (!authenticated || principalType !== "staff") return;
    loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authenticated, principalType]);

  // Human-readable lookup maps (zero raw UUIDs shown to planner!)
  const stationById = useMemo(() => Object.fromEntries(stations.map((s) => [s.id, s])), [stations]);
  const routeById = useMemo(() => Object.fromEntries(routes.map((r) => [r.id, r])), [routes]);
  const vehicleById = useMemo(() => Object.fromEntries(vehicles.map((v) => [v.id, v])), [vehicles]);
  const layoutById = useMemo(() => Object.fromEntries(layouts.map((l) => [l.id, l])), [layouts]);

  // Selected route corridor stops & leg distances
  const selectedRoute = routeById[selectedRouteId] || null;
  const routeStops = useMemo(
    () =>
      stopCalls
        .filter((sc) => sc.route_id === selectedRouteId)
        .sort((a, b) => Number(a.ordinal) - Number(b.ordinal)),
    [stopCalls, selectedRouteId]
  );

  const legDistanceKm = useCallback(
    (startCallId: string, endCallId: string): string | null => {
      const found = distances.find((d) => d.start_call_id === startCallId && d.end_call_id === endCallId);
      return found ? String(Number(found.distance_km).toFixed(0)) : null;
    },
    [distances]
  );

  // Selected layout seats
  const selectedLayout = layoutById[selectedLayoutId] || null;
  const layoutSeats = useMemo(
    () =>
      seats
        .filter((s) => s.layout_id === selectedLayoutId)
        .sort((a, b) => Number(a.row_no) - Number(b.row_no) || Number(a.col_no) - Number(b.col_no)),
    [seats, selectedLayoutId]
  );

  useEffect(() => {
    if (layoutSeats.length > 0) {
      setDraftSeats([]);
    }
  }, [selectedLayoutId, layoutSeats.length]);

  const activeSeatGrid = layoutSeats.length > 0 ? layoutSeats : draftSeats;
  const maxGridRow = useMemo(
    () => Math.max(...activeSeatGrid.map((s: any) => Number(s.row_no || 1)), 0),
    [activeSeatGrid]
  );

  // Weekly Timetable 7-day columns
  const weekDays = useMemo(() => {
    return Array.from({ length: 7 }, (_, i) => {
      const d = new Date(weekStart);
      d.setDate(d.getDate() + i);
      return {
        iso: d.toISOString().slice(0, 10),
        dayName: d.toLocaleDateString("en-US", { weekday: "short" }),
        dayNum: d.toLocaleDateString("en-US", { month: "short", day: "numeric" }),
      };
    });
  }, [weekStart]);

  const filteredTrips = useMemo(() => {
    const startIso = weekDays[0]?.iso || "";
    const endIso = weekDays[6]?.iso || "";
    return trips.filter((t) => {
      if (t.service_date < startIso || t.service_date > endIso) return false;
      if (ttRouteFilter !== "ALL" && t.route_id !== ttRouteFilter) return false;
      if (ttStatusFilter !== "ALL" && t.status !== ttStatusFilter) return false;
      return true;
    });
  }, [trips, weekDays, ttRouteFilter, ttStatusFilter]);

  const draftTripsInWeek = useMemo(() => filteredTrips.filter((t) => t.status === "draft"), [filteredTrips]);

  // --- Actions ---
  const handleCreateRoute = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setBanner(null);
    try {
      const created = await apiFetch("/routes", {
        method: "POST",
        body: JSON.stringify({
          route_code: newRouteForm.route_code.trim().toUpperCase(),
          display_name: newRouteForm.display_name.trim(),
          revision: Number(newRouteForm.revision || 1),
        }),
      });
      setNewRouteModal(false);
      setNewRouteForm({ route_code: "", display_name: "", revision: "1" });
      await loadAll();
      setSelectedRouteId(created.id);
      setBanner({ tone: "success", text: `${tr("Route created")}: ${created.route_code}` });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to create route" });
    } finally {
      setBusy(false);
    }
  };

  const handleAddStopToRoute = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedRouteId || !addStopForm.station_id) return;
    setBusy(true);
    setBanner(null);
    try {
      const nextOrdinal = routeStops.length + 1;
      const createdStop = await apiFetch("/stop-calls", {
        method: "POST",
        body: JSON.stringify({
          route_id: selectedRouteId,
          station_id: addStopForm.station_id,
          ordinal: nextOrdinal,
          pickup: addStopForm.pickup,
          dropoff: addStopForm.dropoff,
        }),
      });
      if (routeStops.length > 0 && Number(addStopForm.distance_km) > 0) {
        const prevStop = routeStops[routeStops.length - 1];
        await apiFetch("/distances", {
          method: "POST",
          body: JSON.stringify({
            start_call_id: prevStop.id,
            end_call_id: createdStop.id,
            distance_km: Number(addStopForm.distance_km),
          }),
        });
      }
      await loadAll();
      setBanner({ tone: "success", text: tr("Stop and leg distance added to corridor.") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to add stop" });
    } finally {
      setBusy(false);
    }
  };

  const handlePublishRoute = async () => {
    if (!selectedRoute) return;
    setBusy(true);
    setBanner(null);
    try {
      await apiFetch(`/routes/${selectedRoute.id}/publish`, { method: "POST", body: JSON.stringify({}) });
      await loadAll();
      setBanner({ tone: "success", text: `${tr("Route published")}: ${selectedRoute.route_code}` });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Route validation failed before publish" });
    } finally {
      setBusy(false);
    }
  };

  const handleCreateLayoutWithPreset = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setBanner(null);
    try {
      const created = await apiFetch("/layouts", {
        method: "POST",
        body: JSON.stringify({
          layout_code: newLayoutForm.layout_code.trim().toUpperCase(),
          display_name: newLayoutForm.display_name.trim(),
          revision: 1,
        }),
      });
      const template = buildTemplateSeats(newLayoutForm.preset);
      setNewLayoutModal(false);
      setNewLayoutForm({ layout_code: "", display_name: "", preset: "coach40" });
      await loadAll();
      setSelectedLayoutId(created.id);
      setDraftSeats(template);
      setBanner({
        tone: "info",
        text: tr("Draft layout created. Click seats on the grid to customize VIP/Sleeper, then click Save Seats."),
      });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to create layout" });
    } finally {
      setBusy(false);
    }
  };

  const toggleDraftSeatClass = (label: string) => {
    const order: ("STANDARD" | "VIP" | "SLEEPER")[] = ["STANDARD", "VIP", "SLEEPER"];
    setDraftSeats((prev) =>
      prev.map((s) =>
        s.seat_label === label
          ? { ...s, seat_class: order[(order.indexOf(s.seat_class) + 1) % order.length] }
          : s
      )
    );
  };

  const handleSaveDraftSeats = async () => {
    if (!selectedLayout || draftSeats.length === 0) return;
    setBusy(true);
    setBanner(null);
    try {
      for (const s of draftSeats) {
        await apiFetch("/seats", {
          method: "POST",
          body: JSON.stringify({
            layout_id: selectedLayout.id,
            seat_label: s.seat_label,
            deck: s.deck,
            row_no: s.row_no,
            col_no: s.col_no,
            seat_class: s.seat_class,
          }),
        });
      }
      setDraftSeats([]);
      await loadAll();
      setBanner({ tone: "success", text: `${draftSeats.length} ${tr("seats saved to coach layout.")}` });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to save seats" });
    } finally {
      setBusy(false);
    }
  };

  const handlePublishLayout = async () => {
    if (!selectedLayout) return;
    setBusy(true);
    setBanner(null);
    try {
      await apiFetch(`/layouts/${selectedLayout.id}/publish`, { method: "POST", body: JSON.stringify({}) });
      await loadAll();
      setBanner({ tone: "success", text: `${tr("Layout published")}: ${selectedLayout.layout_code}` });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to publish layout" });
    } finally {
      setBusy(false);
    }
  };

  const toggleWeekday = (code: string) => {
    setCalForm((prev) => {
      const has = prev.weekdays.includes(code);
      const next = has ? prev.weekdays.filter((w) => w !== code) : [...prev.weekdays, code];
      return { ...prev, weekdays: next };
    });
  };

  const handleCreateCalendar = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!calForm.route_id || calForm.weekdays.length === 0) {
      setBanner({ tone: "danger", text: tr("Select a route and at least one operating weekday.") });
      return;
    }
    setBusy(true);
    setBanner(null);
    try {
      await apiFetch("/calendars", {
        method: "POST",
        body: JSON.stringify({
          route_id: calForm.route_id,
          weekdays: calForm.weekdays.join(","),
          valid_from: calForm.valid_from,
          valid_to: calForm.valid_to,
          departure_local_time: calForm.departure_local_time,
        }),
      });
      await loadAll();
      setBanner({ tone: "success", text: tr("Service calendar created. Click Generate Departures to create trips.") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to create calendar" });
    } finally {
      setBusy(false);
    }
  };

  const handleMaterializeCalendar = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!matModalCal) return;
    setBusy(true);
    setBanner(null);
    try {
      const res = await apiFetch(`/calendars/${matModalCal.id}/materialize`, {
        method: "POST",
        body: JSON.stringify({
          layout_id: matForm.layout_id || undefined,
          vehicle_id: matForm.vehicle_id || undefined,
          service_prefix: matForm.service_prefix.trim() || "EXP",
          departure_time: matForm.departure_time || matModalCal.departure_local_time || "08:00",
        }),
      });
      setMatModalCal(null);
      await loadAll();
      setTab("timetable");
      setBanner({
        tone: "success",
        text: `${tr("Generated departures")}: ${res.created_count ?? (res.trips?.length || 0)}`,
      });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to generate departures" });
    } finally {
      setBusy(false);
    }
  };

  const handlePublishTrip = async (tripId: string) => {
    setBusy(true);
    setBanner(null);
    try {
      await apiFetch(`/trips/${tripId}/publish`, { method: "POST", body: JSON.stringify({}) });
      await loadAll();
      setBanner({ tone: "success", text: tr("Departure published and open for passenger sales.") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to publish trip" });
    } finally {
      setBusy(false);
    }
  };

  const handlePublishAllDrafts = async () => {
    if (draftTripsInWeek.length === 0) return;
    setBusy(true);
    setBanner(null);
    let ok = 0;
    try {
      for (const t of draftTripsInWeek) {
        try {
          await apiFetch(`/trips/${t.id}/publish`, { method: "POST", body: JSON.stringify({}) });
          ok += 1;
        } catch {
          // continue publishing remaining valid drafts
        }
      }
      await loadAll();
      setBanner({ tone: "success", text: `${ok} / ${draftTripsInWeek.length} ${tr("draft departures published.")}` });
    } finally {
      setBusy(false);
    }
  };

  if (!authenticated || principalType !== "staff") return null;

  const canPlan = can("NET", "view") || can("FLT", "view") || can("SCH", "view");
  if (!canPlan) {
    return (
      <Section title="Service Planner Studio">
        <TableEmpty message="This workspace requires Network, Fleet, or Schedule permissions." />
      </Section>
    );
  }

  const routeOptions = routes.map((r) => ({ value: r.id, label: `${r.route_code} — ${r.display_name}` }));
  const stationOptions = stations.map((s) => ({ value: s.id, label: `${s.code} — ${s.display_name}` }));
  const layoutOptions = layouts.map((l) => ({ value: l.id, label: `${l.layout_code} — ${l.display_name}` }));
  const vehicleOptions = [
    { value: "", label: tr("Unassigned (assign later)") },
    ...vehicles.map((v) => ({ value: v.id, label: `${v.fleet_no} (${v.registration})` })),
  ];

  const publishedTripsCount = trips.filter((t) => t.status === "published").length;
  const draftTripsCount = trips.filter((t) => t.status === "draft").length;

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<Compass className="h-5 w-5" />}
        title="Service Planner Studio"
        subtitle="Visual workspace for route corridors, coach seat layouts, operating calendars, and weekly departure timetables"
        action={
          <Button variant="outline" size="sm" onClick={loadAll} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            {tr("Refresh")}
          </Button>
        }
      />

      {/* Planner KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Active Routes"
          value={`${routes.filter((r) => r.active).length} / ${routes.length}`}
          subvalue={`${stations.length} ${tr("Terminals")}`}
          icon={<RouteIcon className="h-5 w-5" />}
          accent="primary"
        />
        <StatCard
          label="Coach Layouts & Fleet"
          value={`${layouts.length} · ${vehicles.length}`}
          subvalue={`${seats.length} ${tr("Configured Seats")}`}
          icon={<Bus className="h-5 w-5" />}
          accent="info"
        />
        <StatCard
          label="Service Calendars"
          value={calendars.length}
          subvalue="Recurring Weekly Rules"
          icon={<Calendar className="h-5 w-5" />}
          accent="primary"
        />
        <StatCard
          label="Published & Draft Trips"
          value={`${publishedTripsCount} · ${draftTripsCount}`}
          subvalue="Open for Sale · Pending Publish"
          icon={<CalendarDays className="h-5 w-5" />}
          accent={draftTripsCount > 0 ? "warning" : "success"}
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

      {/* 4-Step Visual Workflow Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-border pb-3">
        {[
          { id: "routes" as PlannerTab, label: "1. Route Corridor Builder", icon: RouteIcon },
          { id: "layouts" as PlannerTab, label: "2. Coach Layout Designer", icon: Armchair },
          { id: "calendars" as PlannerTab, label: "3. Calendar & Generator", icon: Calendar },
          { id: "timetable" as PlannerTab, label: "4. Weekly Timetable Board", icon: CalendarDays },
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

      {/* TAB 1: ROUTE CORRIDOR BUILDER */}
      {tab === "routes" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <Section
            title="Routes"
            description="Select a corridor to inspect or add stops"
            className="lg:col-span-4"
            actions={
              <Button size="sm" variant="primary" onClick={() => setNewRouteModal(true)}>
                <Plus className="h-3.5 w-3.5" />
                {tr("New Route")}
              </Button>
            }
          >
            <div className="space-y-2">
              {routes.map((r) => {
                const count = stopCalls.filter((sc) => sc.route_id === r.id).length;
                const active = r.id === selectedRouteId;
                return (
                  <button
                    key={r.id}
                    type="button"
                    onClick={() => setSelectedRouteId(r.id)}
                    className={`w-full rounded-xl border p-3.5 text-left transition-all ${
                      active
                        ? "border-primary bg-accent/60 shadow-2xs"
                        : "border-border bg-card hover:border-primary/40"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-bold text-primary">{r.route_code}</span>
                      <Badge tone={r.active ? "success" : "warning"} dot>
                        {r.active ? "Active" : "Draft"}
                      </Badge>
                    </div>
                    <p className="khmer-safe mt-1 text-sm font-semibold text-foreground">{r.display_name}</p>
                    <p className="khmer-safe mt-0.5 text-xs text-muted-fg">
                      {count} {tr("Stops")} · Rev {r.revision}
                    </p>
                  </button>
                );
              })}
            </div>
          </Section>

          <Section
            title={selectedRoute ? `${selectedRoute.route_code} — ${selectedRoute.display_name}` : "Corridor Timeline"}
            description="Ordered boarding/alighting sequence and leg distances in kilometres"
            className="lg:col-span-8"
            actions={
              selectedRoute && (
                <Button size="sm" variant="primary" disabled={busy || routeStops.length < 2} onClick={handlePublishRoute}>
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {tr("Publish Route")}
                </Button>
              )
            }
          >
            {!selectedRoute ? (
              <TableEmpty message="Select or create a route on the left." />
            ) : (
              <div className="space-y-6">
                {/* Visual Corridor Timeline */}
                {routeStops.length === 0 ? (
                  <TableEmpty message="No stops added yet. Add the origin terminal below." />
                ) : (
                  <div className="space-y-2">
                    {routeStops.map((sc, idx) => {
                      const st = stationById[sc.station_id];
                      const nextStop = routeStops[idx + 1];
                      const km = nextStop ? legDistanceKm(sc.id, nextStop.id) : null;
                      return (
                        <div key={sc.id}>
                          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-muted/20 px-4 py-3">
                            <div className="flex items-center gap-3">
                              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-primary text-xs font-bold text-primary-fg">
                                {sc.ordinal}
                              </span>
                              <div>
                                <p className="text-sm font-bold text-foreground">
                                  <span className="font-mono text-primary">{st?.code || "?"}</span> —{" "}
                                  {st?.display_name || sc.station_id}
                                </p>
                                <p className="text-xs text-muted-fg">{st?.boarding_address || ""}</p>
                              </div>
                            </div>
                            <div className="flex items-center gap-2">
                              {sc.pickup && <Badge tone="success">Pickup</Badge>}
                              {sc.dropoff && <Badge tone="info">Dropoff</Badge>}
                            </div>
                          </div>
                          {nextStop && (
                            <div className="ml-6 flex items-center gap-2 border-l-2 border-dashed border-primary/40 py-2 pl-5 text-xs text-muted-fg">
                              <MapPin className="h-3.5 w-3.5 text-primary" />
                              <span className="font-mono font-semibold text-foreground">
                                {km ? `${km} km` : tr("Distance not set")}
                              </span>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}

                {/* Add Next Stop Inline Form */}
                <form
                  onSubmit={handleAddStopToRoute}
                  className="rounded-xl border border-border bg-card p-4 shadow-2xs"
                >
                  <p className="khmer-safe mb-3 text-xs font-bold uppercase tracking-wider text-muted-fg">
                    {tr("Append Next Stop to Corridor")}
                  </p>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-12">
                    <div className="sm:col-span-5">
                      <FieldLabel required>Station</FieldLabel>
                      <Select
                        value={addStopForm.station_id}
                        onChange={(v) => setAddStopForm((p) => ({ ...p, station_id: v }))}
                        options={stationOptions}
                        searchable
                      />
                    </div>
                    <div className="sm:col-span-3">
                      <FieldLabel>Leg Distance (km)</FieldLabel>
                      <Input
                        type="number"
                        min={1}
                        disabled={routeStops.length === 0}
                        value={addStopForm.distance_km}
                        onChange={(e) => setAddStopForm((p) => ({ ...p, distance_km: e.target.value }))}
                      />
                    </div>
                    <div className="flex items-end gap-2 sm:col-span-4">
                      <Button type="submit" variant="primary" className="w-full" disabled={busy}>
                        <Plus className="h-4 w-4" />
                        {tr("Add Stop")}
                      </Button>
                    </div>
                  </div>
                  <div className="mt-3 flex flex-wrap items-center gap-4 text-xs">
                    <label className="inline-flex cursor-pointer items-center gap-2 font-medium">
                      <input
                        type="checkbox"
                        checked={addStopForm.pickup}
                        onChange={(e) => setAddStopForm((p) => ({ ...p, pickup: e.target.checked }))}
                      />
                      <span className="khmer-safe">{tr("Allow Boarding (Pickup)")}</span>
                    </label>
                    <label className="inline-flex cursor-pointer items-center gap-2 font-medium">
                      <input
                        type="checkbox"
                        checked={addStopForm.dropoff}
                        onChange={(e) => setAddStopForm((p) => ({ ...p, dropoff: e.target.checked }))}
                      />
                      <span className="khmer-safe">{tr("Allow Alighting (Dropoff)")}</span>
                    </label>
                  </div>
                </form>
              </div>
            )}
          </Section>
        </div>
      )}

      {/* TAB 2: VISUAL COACH LAYOUT DESIGNER */}
      {tab === "layouts" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <Section
            title="Coach Layouts"
            description="Reusable seating templates for vehicles"
            className="lg:col-span-4"
            actions={
              <Button size="sm" variant="primary" onClick={() => setNewLayoutModal(true)}>
                <Plus className="h-3.5 w-3.5" />
                {tr("New Layout")}
              </Button>
            }
          >
            <div className="space-y-2">
              {layouts.map((l) => {
                const scount = seats.filter((s) => s.layout_id === l.id).length;
                const active = l.id === selectedLayoutId;
                return (
                  <button
                    key={l.id}
                    type="button"
                    onClick={() => setSelectedLayoutId(l.id)}
                    className={`w-full rounded-xl border p-3.5 text-left transition-all ${
                      active ? "border-primary bg-accent/60" : "border-border bg-card hover:border-primary/40"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-bold text-primary">{l.layout_code}</span>
                      <Badge tone={l.published ? "success" : "warning"} dot>
                        {l.published ? "Published" : "Draft"}
                      </Badge>
                    </div>
                    <p className="mt-1 text-sm font-semibold text-foreground">{l.display_name}</p>
                    <p className="khmer-safe mt-0.5 text-xs text-muted-fg">
                      {scount} {tr("Seats")} · Rev {l.revision}
                    </p>
                  </button>
                );
              })}
            </div>
          </Section>

          <Section
            title={selectedLayout ? `${selectedLayout.layout_code} — ${tr("Visual Cabin Map")}` : "Visual Cabin Map"}
            description="Preview or customize seat classes before publishing"
            className="lg:col-span-8"
            actions={
              <div className="flex flex-wrap gap-2">
                {selectedLayout && layoutSeats.length === 0 && draftSeats.length === 0 && (
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => setDraftSeats(buildTemplateSeats("coach40"))}
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    {tr("Load 40-Seat Template")}
                  </Button>
                )}
                {draftSeats.length > 0 && (
                  <Button size="sm" variant="primary" disabled={busy} onClick={handleSaveDraftSeats}>
                    {busy ? tr("Saving...") : `${tr("Save")} ${draftSeats.length} ${tr("Seats")}`}
                  </Button>
                )}
                {selectedLayout && !selectedLayout.published && layoutSeats.length > 0 && (
                  <Button size="sm" variant="primary" disabled={busy} onClick={handlePublishLayout}>
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    {tr("Publish Layout")}
                  </Button>
                )}
              </div>
            }
          >
            {activeSeatGrid.length === 0 ? (
              <TableEmpty message="No seats in this layout yet. Click Load 40-Seat Template or create a new layout with a preset." />
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center gap-3 text-xs">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded border border-primary/40 bg-primary/15" />
                    STANDARD
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded border border-amber-500/50 bg-amber-500/20" />
                    VIP
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded border border-violet-500/50 bg-violet-500/20" />
                    SLEEPER
                  </span>
                  {draftSeats.length > 0 && (
                    <span className="khmer-safe ml-auto text-muted-fg">
                      {tr("Click any draft seat to cycle class")}
                    </span>
                  )}
                </div>

                {/* Bus Shell Container */}
                <div className="mx-auto max-w-md rounded-3xl border-2 border-border bg-muted/20 p-5">
                  <div className="mb-4 flex items-center justify-between border-b border-border pb-2.5 text-xs font-bold text-muted-fg">
                    <span className="rounded-lg bg-muted px-2.5 py-1 font-mono">DRV</span>
                    <span className="khmer-safe uppercase tracking-wider">{tr("Front of Coach")}</span>
                    <span className="rounded-lg bg-muted px-2.5 py-1 font-mono">DOOR</span>
                  </div>

                  <div className="space-y-2">
                    {Array.from({ length: maxGridRow }, (_, idx) => idx + 1).map((rowNo) => (
                      <div key={rowNo} className="grid grid-cols-5 gap-2">
                        {[1, 2, 3, 4, 5].map((colNo) => {
                          if (colNo === 3) {
                            return (
                              <div
                                key={`${rowNo}-${colNo}`}
                                className="flex items-center justify-center text-[10px] font-mono text-muted-fg/50"
                              >
                                {rowNo}
                              </div>
                            );
                          }
                          const seat = activeSeatGrid.find(
                            (s: any) => Number(s.row_no) === rowNo && Number(s.col_no) === colNo
                          );
                          if (!seat) return <div key={`${rowNo}-${colNo}`} />;
                          const isVip = seat.seat_class === "VIP";
                          const isSleeper = seat.seat_class === "SLEEPER";
                          const style = isVip
                            ? "border-amber-500/50 bg-amber-500/15 text-amber-700 dark:text-amber-300"
                            : isSleeper
                              ? "border-violet-500/50 bg-violet-500/15 text-violet-700 dark:text-violet-300"
                              : "border-primary/40 bg-primary/10 text-primary";
                          const clickable = draftSeats.length > 0;
                          return (
                            <button
                              key={`${rowNo}-${colNo}`}
                              type="button"
                              disabled={!clickable}
                              onClick={() => clickable && toggleDraftSeatClass(seat.seat_label)}
                              className={`flex flex-col items-center justify-center rounded-xl border py-2 font-mono text-xs font-bold transition-transform ${style} ${
                                clickable ? "cursor-pointer hover:scale-105" : "cursor-default"
                              }`}
                            >
                              <span>{seat.seat_label}</span>
                              <span className="text-[9px] font-medium opacity-75">{seat.seat_class.slice(0, 3)}</span>
                            </button>
                          );
                        })}
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </Section>
        </div>
      )}

      {/* TAB 3: CALENDAR & SCHEDULE GENERATOR */}
      {tab === "calendars" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <Section
            title="Create Operating Calendar"
            description="Define recurring operating days and departure time"
            className="lg:col-span-5"
          >
            <form onSubmit={handleCreateCalendar} className="space-y-4">
              <div>
                <FieldLabel required>Route</FieldLabel>
                <Select
                  value={calForm.route_id}
                  onChange={(v) => setCalForm((p) => ({ ...p, route_id: v }))}
                  options={routeOptions}
                  searchable
                />
              </div>

              <div>
                <div className="mb-1.5 flex items-center justify-between">
                  <FieldLabel required>Operating Weekdays</FieldLabel>
                  <div className="flex gap-1.5 text-[11px]">
                    <button
                      type="button"
                      onClick={() => setCalForm((p) => ({ ...p, weekdays: WEEKDAYS.map((w) => w.code) }))}
                      className="font-semibold text-primary hover:underline"
                    >
                      {tr("Daily")}
                    </button>
                    <span>·</span>
                    <button
                      type="button"
                      onClick={() => setCalForm((p) => ({ ...p, weekdays: ["MON", "TUE", "WED", "THU", "FRI"] }))}
                      className="font-semibold text-primary hover:underline"
                    >
                      {tr("Weekdays")}
                    </button>
                    <span>·</span>
                    <button
                      type="button"
                      onClick={() => setCalForm((p) => ({ ...p, weekdays: ["FRI", "SAT", "SUN"] }))}
                      className="font-semibold text-primary hover:underline"
                    >
                      {tr("Weekends")}
                    </button>
                  </div>
                </div>
                <div className="grid grid-cols-7 gap-1.5">
                  {WEEKDAYS.map((w) => {
                    const on = calForm.weekdays.includes(w.code);
                    return (
                      <button
                        key={w.code}
                        type="button"
                        onClick={() => toggleWeekday(w.code)}
                        className={`rounded-xl border py-2 text-xs font-bold transition-all ${
                          on
                            ? "border-primary bg-primary text-primary-fg shadow-2xs"
                            : "border-border bg-card text-muted-fg hover:bg-muted"
                        }`}
                      >
                        {w.code}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <FieldLabel required>Valid From</FieldLabel>
                  <Input
                    type="date"
                    required
                    value={calForm.valid_from}
                    onChange={(e) => setCalForm((p) => ({ ...p, valid_from: e.target.value }))}
                  />
                </div>
                <div>
                  <FieldLabel required>Valid To</FieldLabel>
                  <Input
                    type="date"
                    required
                    min={calForm.valid_from}
                    value={calForm.valid_to}
                    onChange={(e) => setCalForm((p) => ({ ...p, valid_to: e.target.value }))}
                  />
                </div>
              </div>

              <div>
                <FieldLabel required>Departure Local Time</FieldLabel>
                <Input
                  type="time"
                  required
                  value={calForm.departure_local_time}
                  onChange={(e) => setCalForm((p) => ({ ...p, departure_local_time: e.target.value }))}
                />
              </div>

              <Button type="submit" variant="primary" className="w-full" disabled={busy}>
                <Plus className="h-4 w-4" />
                {tr("Create Service Calendar")}
              </Button>
            </form>
          </Section>

          <Section
            title="Active Service Calendars"
            description="Click Generate Departures to materialize draft trips across the date window"
            className="lg:col-span-7"
          >
            {calendars.length === 0 ? (
              <TableEmpty message="No service calendars defined yet." />
            ) : (
              <div className="space-y-3">
                {calendars.map((c) => {
                  const rt = routeById[c.route_id];
                  const activeDays = String(c.weekdays || "").split(",");
                  return (
                    <div
                      key={c.id}
                      className="flex flex-col justify-between gap-4 rounded-xl border border-border bg-card p-4 sm:flex-row sm:items-center"
                    >
                      <div className="space-y-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge tone="primary">{rt?.route_code || "ROUTE"}</Badge>
                          <span className="text-sm font-bold text-foreground">
                            {rt?.display_name || c.route_id}
                          </span>
                        </div>
                        <div className="flex flex-wrap items-center gap-3 text-xs text-muted-fg">
                          <span className="inline-flex items-center gap-1 font-mono font-semibold text-foreground">
                            <Clock className="h-3.5 w-3.5 text-primary" />
                            {c.departure_local_time || "08:00"}
                          </span>
                          <span className="font-mono">
                            {c.valid_from} → {c.valid_to}
                          </span>
                        </div>
                        <div className="flex flex-wrap gap-1">
                          {WEEKDAYS.map((w) => {
                            const on = activeDays.includes(w.code);
                            return (
                              <span
                                key={w.code}
                                className={`inline-flex h-6 w-6 items-center justify-center rounded-md text-[10px] font-bold ${
                                  on ? "bg-primary/15 text-primary" : "bg-muted text-muted-fg/40"
                                }`}
                              >
                                {w.short}
                              </span>
                            );
                          })}
                        </div>
                      </div>

                      <Button
                        size="sm"
                        variant="primary"
                        onClick={() => {
                          setMatModalCal(c);
                          setMatForm((p) => ({
                            ...p,
                            service_prefix: rt?.route_code || "EXP",
                            departure_time: c.departure_local_time || "08:00",
                          }));
                        }}
                      >
                        <Layers className="h-3.5 w-3.5" />
                        {tr("Generate Departures")}
                      </Button>
                    </div>
                  );
                })}
              </div>
            )}
          </Section>
        </div>
      )}

      {/* TAB 4: WEEKLY TIMETABLE BOARD */}
      {tab === "timetable" && (
        <Section
          title="Weekly Departure Timetable"
          description="Visual 7-day schedule board with one-click trip publishing"
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="sm"
                variant="outline"
                onClick={() => setWeekStart((d) => new Date(d.getTime() - 7 * 86400 * 1000))}
              >
                <ChevronLeft className="h-4 w-4" />
              </Button>
              <Button size="sm" variant="outline" onClick={() => setWeekStart(startOfWeekMonday(new Date()))}>
                {tr("This Week")}
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={() => setWeekStart((d) => new Date(d.getTime() + 7 * 86400 * 1000))}
              >
                <ChevronRight className="h-4 w-4" />
              </Button>
              {draftTripsInWeek.length > 0 && (
                <Button size="sm" variant="primary" disabled={busy} onClick={handlePublishAllDrafts}>
                  <Send className="h-3.5 w-3.5" />
                  {`${tr("Publish All Drafts")} (${draftTripsInWeek.length})`}
                </Button>
              )}
            </div>
          }
        >
          <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Select
              compact
              value={ttRouteFilter}
              onChange={setTtRouteFilter}
              options={[{ value: "ALL", label: tr("All Routes") }, ...routeOptions]}
            />
            <Select
              compact
              value={ttStatusFilter}
              onChange={setTtStatusFilter}
              options={[
                { value: "ALL", label: tr("All Statuses") },
                { value: "draft", label: "Draft" },
                { value: "published", label: "Published" },
                { value: "departed", label: "Departed" },
                { value: "cancelled", label: "Cancelled" },
              ]}
            />
            <div className="flex items-center justify-end text-xs font-medium text-muted-fg">
              {weekDays[0]?.iso} → {weekDays[6]?.iso} · {filteredTrips.length} {tr("Departures")}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-7">
            {weekDays.map((day) => {
              const dayTrips = filteredTrips
                .filter((t) => t.service_date === day.iso)
                .sort((a, b) => String(a.scheduled_start).localeCompare(String(b.scheduled_start)));
              const isToday = day.iso === todayStr;
              return (
                <div
                  key={day.iso}
                  className={`flex min-h-[240px] flex-col rounded-xl border p-2.5 ${
                    isToday ? "border-primary bg-accent/30" : "border-border bg-muted/15"
                  }`}
                >
                  <div className="mb-2 border-b border-border/70 pb-1.5 text-center">
                    <p className="text-[11px] font-bold uppercase tracking-wider text-muted-fg">{day.dayName}</p>
                    <p className={`text-xs font-extrabold ${isToday ? "text-primary" : "text-foreground"}`}>
                      {day.dayNum}
                    </p>
                  </div>

                  <div className="flex-1 space-y-2">
                    {dayTrips.length === 0 ? (
                      <p className="khmer-safe py-6 text-center text-[11px] text-muted-fg/70">
                        {tr("No departures")}
                      </p>
                    ) : (
                      dayTrips.map((t) => {
                        const rt = routeById[t.route_id];
                        const veh = t.vehicle_id ? vehicleById[t.vehicle_id] : null;
                        const timeStr = t.scheduled_start
                          ? new Date(t.scheduled_start).toLocaleTimeString([], {
                              hour: "2-digit",
                              minute: "2-digit",
                              hour12: false,
                            })
                          : "--:--";
                        return (
                          <div
                            key={t.id}
                            className="rounded-lg border border-border bg-card p-2.5 text-xs shadow-2xs transition-colors hover:border-primary/40"
                          >
                            <div className="flex items-center justify-between gap-1">
                              <button
                                type="button"
                                onClick={() => router.push(`/ops/trips/${t.id}`)}
                                className="font-mono font-bold text-primary hover:underline"
                              >
                                {t.service_code}
                              </button>
                              <span className="font-mono text-[11px] font-semibold text-foreground">{timeStr}</span>
                            </div>
                            <p className="mt-1 truncate text-[11px] font-medium text-muted-fg">
                              {rt?.route_code || "—"} · {veh ? veh.fleet_no : tr("No Coach")}
                            </p>
                            <div className="mt-2 flex items-center justify-between gap-1">
                              <Badge tone={statusToTone(t.status)} dot>
                                {trStatus(t.status)}
                              </Badge>
                              {t.status === "draft" && (
                                <button
                                  type="button"
                                  disabled={busy}
                                  onClick={() => handlePublishTrip(t.id)}
                                  className="rounded-md bg-primary px-2 py-0.5 text-[10px] font-bold text-primary-fg hover:opacity-90"
                                >
                                  {tr("Publish")}
                                </button>
                              )}
                            </div>
                          </div>
                        );
                      })
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </Section>
      )}

      {/* Modal: New Route */}
      <Modal open={newRouteModal} onClose={() => setNewRouteModal(false)} title="Create New Route Corridor">
        <form onSubmit={handleCreateRoute} className="space-y-4">
          <div>
            <FieldLabel required>Route Code</FieldLabel>
            <Input
              required
              value={newRouteForm.route_code}
              onChange={(e) => setNewRouteForm((p) => ({ ...p, route_code: e.target.value }))}
              placeholder="PP03"
            />
          </div>
          <div>
            <FieldLabel required>Route Display Name</FieldLabel>
            <Input
              required
              value={newRouteForm.display_name}
              onChange={(e) => setNewRouteForm((p) => ({ ...p, display_name: e.target.value }))}
              placeholder="Phnom Penh → Kampot Express"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setNewRouteModal(false)}>
              {tr("Cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={busy}>
              {tr("Create Route")}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Modal: New Coach Layout */}
      <Modal open={newLayoutModal} onClose={() => setNewLayoutModal(false)} title="Create Coach Layout from Template">
        <form onSubmit={handleCreateLayoutWithPreset} className="space-y-4">
          <div>
            <FieldLabel required>Layout Code</FieldLabel>
            <Input
              required
              value={newLayoutForm.layout_code}
              onChange={(e) => setNewLayoutForm((p) => ({ ...p, layout_code: e.target.value }))}
              placeholder="VIP-32"
            />
          </div>
          <div>
            <FieldLabel required>Description</FieldLabel>
            <Input
              required
              value={newLayoutForm.display_name}
              onChange={(e) => setNewLayoutForm((p) => ({ ...p, display_name: e.target.value }))}
              placeholder="32-Seat VIP Express Coach"
            />
          </div>
          <div>
            <FieldLabel required>Seating Template Preset</FieldLabel>
            <Select
              value={newLayoutForm.preset}
              onChange={(v) => setNewLayoutForm((p) => ({ ...p, preset: v as any }))}
              options={[
                { value: "coach40", label: "40-Seat Executive (2+2, Rows 1-2 VIP)" },
                { value: "vip32", label: "32-Seat All-VIP Express (2+2)" },
                { value: "sleeper24", label: "24-Seat Luxury Sleeper (1+2)" },
              ]}
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setNewLayoutModal(false)}>
              {tr("Cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={busy}>
              {tr("Create & Open Designer")}
              <ArrowRight className="h-4 w-4" />
            </Button>
          </div>
        </form>
      </Modal>

      {/* Modal: Materialize Calendar Departures */}
      <Modal
        open={Boolean(matModalCal)}
        onClose={() => setMatModalCal(null)}
        title="Generate Departures from Calendar"
      >
        <form onSubmit={handleMaterializeCalendar} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <FieldLabel required>Service Code Prefix</FieldLabel>
              <Input
                required
                value={matForm.service_prefix}
                onChange={(e) => setMatForm((p) => ({ ...p, service_prefix: e.target.value }))}
                placeholder="PP01"
              />
            </div>
            <div>
              <FieldLabel required>Departure Time</FieldLabel>
              <Input
                type="time"
                required
                value={matForm.departure_time}
                onChange={(e) => setMatForm((p) => ({ ...p, departure_time: e.target.value }))}
              />
            </div>
          </div>
          <div>
            <FieldLabel required>Coach Seat Layout</FieldLabel>
            <Select
              value={matForm.layout_id}
              onChange={(v) => setMatForm((p) => ({ ...p, layout_id: v }))}
              options={layoutOptions}
            />
          </div>
          <div>
            <FieldLabel>Default Fleet Vehicle</FieldLabel>
            <Select
              value={matForm.vehicle_id}
              onChange={(v) => setMatForm((p) => ({ ...p, vehicle_id: v }))}
              options={vehicleOptions}
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setMatModalCal(null)}>
              {tr("Cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={busy}>
              <Layers className="h-4 w-4" />
              {busy ? tr("Generating...") : tr("Generate Departures")}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
