"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  Bus,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  DollarSign,
  FileCheck2,
  Megaphone,
  Plus,
  QrCode,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Users,
  Wallet,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { ChoiceInput } from "@/components/choice-input";
import { ReaccommodationDialog } from "@/components/reaccommodation-dialog";
import { useRecordLabels } from "@/components/record-ui";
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

type SupTab = "tills" | "disruptions" | "approvals" | "boarding";

export default function StationSupervisorDeskPage() {
  const router = useRouter();
  const { authenticated, principalType, can, operator, tr, trStatus } = useAuth();

  const [tab, setTab] = useState<SupTab>("tills");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<{ tone: "success" | "danger" | "info"; text: string } | null>(null);

  // Operational datasets
  const [stations, setStations] = useState<any[]>([]);
  const [trips, setTrips] = useState<any[]>([]);
  const [vehicles, setVehicles] = useState<any[]>([]);
  const [shifts, setShifts] = useState<any[]>([]);
  const [closings, setClosings] = useState<any[]>([]);
  const [incidents, setIncidents] = useState<any[]>([]);
  const [swaps, setSwaps] = useState<any[]>([]);
  const [reaccommodations, setReaccommodations] = useState<any[]>([]);
  const [refunds, setRefunds] = useState<any[]>([]);
  const [manifests, setManifests] = useState<any[]>([]);
  const [boardingEvents, setBoardingEvents] = useState<any[]>([]);

  // Modals & forms
  const [reviewModal, setReviewModal] = useState<any | null>(null);
  const [reviewNote, setReviewNote] = useState("Variance verified against physical till slip.");

  const [incidentModal, setIncidentModal] = useState(false);
  const [incidentForm, setIncidentForm] = useState({
    trip_id: "",
    incident_type: "DELAY",
    delay_minutes: "20",
    note: "",
  });

  const [swapModal, setSwapModal] = useState(false);
  const [helpCaseId, setHelpCaseId] = useState<string | null>(null);
  const [swapForm, setSwapForm] = useState({ trip_id: "", old_vehicle_id: "", new_vehicle_id: "" });

  const [selectedManifestId, setSelectedManifestId] = useState<string>("");

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [ref, trpRes, vehRes, shfRes, clsRes, incRes, swpRes, reacRes, rfdRes, manRes, brdRes] =
        await Promise.all([
          fetchDeskReference().catch(() => ({ stations: [], routes: [], stop_calls: [], trips: [] })),
          apiFetch("/trips?page=1&page_size=200&sort=-service_date").catch(() => ({ items: [] })),
          apiFetch("/vehicles?page=1&page_size=200").catch(() => ({ items: [] })),
          apiFetch("/shifts?page=1&page_size=100&sort=-created_at").catch(() => ({ items: [] })),
          apiFetch("/closings?page=1&page_size=100&sort=-created_at").catch(() => ({ items: [] })),
          apiFetch("/incidents?page=1&page_size=100&sort=-opened_at").catch(() => ({ items: [] })),
          apiFetch("/swaps?page=1&page_size=100&sort=-initiated_at").catch(() => ({ items: [] })),
          apiFetch("/reaccommodations?page=1&page_size=100").catch(() => ({ items: [] })),
          apiFetch("/refunds?page=1&page_size=100&sort=-created_at").catch(() => ({ items: [] })),
          apiFetch("/manifests?page=1&page_size=50&sort=-generated_at").catch(() => ({ items: [] })),
          apiFetch("/boarding-events?page=1&page_size=100&sort=-created_at").catch(() => ({ items: [] })),
        ]);

      // Current departures first; older ones are kept only to name past incidents and manifests
      const currentIds = new Set(ref.trips.map((t) => t.id));
      const trpItems = [...ref.trips, ...(trpRes.items || []).filter((t: any) => !currentIds.has(t.id))];
      const vehItems = vehRes.items || [];
      const manItems = manRes.items || [];

      setStations(ref.stations);
      setTrips(trpItems);
      setVehicles(vehItems);
      setShifts(shfRes.items || []);
      setClosings(clsRes.items || []);
      setIncidents(incRes.items || []);
      setSwaps(swpRes.items || []);
      setReaccommodations(reacRes.items || []);
      setRefunds(rfdRes.items || []);
      setManifests(manItems);
      setBoardingEvents(brdRes.items || []);

      if (trpItems.length > 0 && !incidentForm.trip_id) {
        setIncidentForm((p) => ({ ...p, trip_id: trpItems[0].id }));
        setSwapForm((p) => ({
          ...p,
          trip_id: trpItems[0].id,
          old_vehicle_id: trpItems[0].vehicle_id || vehItems[0]?.id || "",
          new_vehicle_id: vehItems[1]?.id || vehItems[0]?.id || "",
        }));
      }
      if (manItems.length > 0 && !selectedManifestId) {
        setSelectedManifestId(manItems[0].id);
      }
    } finally {
      setLoading(false);
    }
  }, [incidentForm.trip_id, selectedManifestId]);

  useEffect(() => {
    if (!authenticated || principalType !== "staff") return;
    loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authenticated, principalType]);

  // Human-readable lookups
  const stationById = useMemo(() => Object.fromEntries(stations.map((s) => [s.id, s])), [stations]);
  const tripById = useMemo(() => Object.fromEntries(trips.map((t) => [t.id, t])), [trips]);
  const vehicleById = useMemo(() => Object.fromEntries(vehicles.map((v) => [v.id, v])), [vehicles]);
  const shiftById = useMemo(() => Object.fromEntries(shifts.map((s) => [s.id, s])), [shifts]);

  const rate = Number(operator?.exchange_rate_khr || 4000);
  const openShifts = useMemo(() => shifts.filter((s) => s.status === "open"), [shifts]);
  const flaggedClosings = useMemo(() => closings.filter((c) => c.variance_flagged), [closings]);
  const openIncidents = useMemo(() => incidents.filter((i) => i.status === "open"), [incidents]);
  const pendingRefunds = useMemo(() => refunds.filter((r) => r.status === "requested"), [refunds]);
  const openCases = useMemo(
    () => reaccommodations.filter((c) => c.outcome_code === "PENDING_REVIEW"),
    [reaccommodations]
  );
  const caseLabels = useRecordLabels(openCases);
  const selectedManifest = useMemo(
    () => manifests.find((m) => m.id === selectedManifestId) || manifests[0] || null,
    [manifests, selectedManifestId]
  );

  // --- Supervisor Actions ---
  const handleReviewVariance = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reviewModal) return;
    setBusy(true);
    setBanner(null);
    try {
      await apiFetch(`/closings/${reviewModal.id}/review`, {
        method: "POST",
        body: JSON.stringify({ disposition_note: reviewNote.trim() || "Reviewed by Station Supervisor" }),
      });
      setReviewModal(null);
      await loadAll();
      setBanner({ tone: "success", text: tr("Cash closing variance reviewed and recorded.") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to review variance" });
    } finally {
      setBusy(false);
    }
  };

  const handleOpenAndAnnounceIncident = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!incidentForm.trip_id || !incidentForm.note.trim()) return;
    setBusy(true);
    setBanner(null);
    try {
      const inc = await apiFetch("/incidents", {
        method: "POST",
        body: JSON.stringify({
          trip_id: incidentForm.trip_id,
          incident_type: incidentForm.incident_type,
          delay_minutes: Number(incidentForm.delay_minutes || 0),
          note: incidentForm.note.trim(),
        }),
      });
      await apiFetch(`/incidents/${inc.id}/announce`, {
        method: "POST",
        body: JSON.stringify({
          message_text: incidentForm.note.trim(),
          delay_minutes: Number(incidentForm.delay_minutes || 0),
        }),
      }).catch(() => {});
      setIncidentModal(false);
      setIncidentForm((p) => ({ ...p, note: "" }));
      await loadAll();
      setBanner({ tone: "success", text: tr("Incident logged and passenger notice announced.") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to log incident" });
    } finally {
      setBusy(false);
    }
  };

  const handleCreateAndApplySwap = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!swapForm.trip_id || !swapForm.old_vehicle_id || !swapForm.new_vehicle_id) return;
    setBusy(true);
    setBanner(null);
    try {
      const sw = await apiFetch("/swaps", {
        method: "POST",
        body: JSON.stringify({
          trip_id: swapForm.trip_id,
          old_vehicle_id: swapForm.old_vehicle_id,
          new_vehicle_id: swapForm.new_vehicle_id,
        }),
      });
      await apiFetch(`/swaps/${sw.id}/apply`, { method: "POST", body: JSON.stringify({}) });
      setSwapModal(false);
      await loadAll();
      setBanner({ tone: "success", text: tr("Vehicle swap applied and seats reassigned.") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Vehicle swap failed" });
    } finally {
      setBusy(false);
    }
  };

  const handleApproveRefund = async (refundId: string) => {
    setBusy(true);
    setBanner(null);
    try {
      await apiFetch(`/refunds/${refundId}/approve`, { method: "POST", body: JSON.stringify({}) });
      await loadAll();
      setBanner({ tone: "success", text: tr("Refund approved.") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Refund approval requires MFA (TOTP 2FA)" });
    } finally {
      setBusy(false);
    }
  };

  const handleSubmitRefund = async (refundId: string) => {
    setBusy(true);
    setBanner(null);
    try {
      await apiFetch(`/refunds/${refundId}/submit`, { method: "POST", body: JSON.stringify({}) });
      await loadAll();
      setBanner({ tone: "success", text: tr("Refund payout submitted.") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to submit refund payout" });
    } finally {
      setBusy(false);
    }
  };

  if (!authenticated || principalType !== "staff") return null;

  const canSupervise = can("FIN", "view") || can("OPS", "view") || can("BRD", "view") || can("CHG", "view");
  if (!canSupervise) {
    return (
      <Section title="Station Supervisor Desk">
        <TableEmpty message="This workspace requires Station Operations, Boarding, Changes, or Finance permissions." />
      </Section>
    );
  }

  const tripOptions = trips.slice(0, 60).map((t) => ({
    value: t.id,
    label: `${t.service_code} · ${t.service_date} (${t.status})`,
  }));
  const vehicleOptions = vehicles.map((v) => ({
    value: v.id,
    label: `${v.fleet_no} — ${v.registration} (${v.capacity} seats)`,
  }));

  const manifestEntries: any[] = Array.isArray(selectedManifest?.entries) ? selectedManifest.entries : [];
  const boardedCount = manifestEntries.filter((e) => e.boarded || e.status === "boarded").length;

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<ShieldCheck className="h-5 w-5" />}
        title="Station Supervisor Desk"
        subtitle="Unified command for cash till variances, disruption & vehicle swaps, refund approvals, and gate boarding"
        action={
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" onClick={loadAll} disabled={loading}>
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              {tr("Refresh")}
            </Button>
            <Button variant="secondary" size="sm" onClick={() => router.push("/boarding")}>
              <QrCode className="h-3.5 w-3.5" />
              {tr("Gate Scanner")}
            </Button>
            <Button variant="primary" size="sm" onClick={() => setIncidentModal(true)}>
              <Megaphone className="h-3.5 w-3.5" />
              {tr("Log Incident")}
            </Button>
          </div>
        }
      />

      {/* Supervisor KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Open Tills & Variances"
          value={`${openShifts.length} · ${flaggedClosings.length}`}
          subvalue="Active Drawers · Flagged Closings"
          icon={<Wallet className="h-5 w-5" />}
          accent={flaggedClosings.length > 0 ? "warning" : "success"}
        />
        <StatCard
          label="Active Disruptions"
          value={`${openIncidents.length} · ${swaps.length}`}
          subvalue="Open Incidents · Coach Swaps"
          icon={<AlertTriangle className="h-5 w-5" />}
          accent={openIncidents.length > 0 ? "danger" : "info"}
        />
        <StatCard
          label="Pending Refund Approvals"
          value={pendingRefunds.length}
          subvalue="Awaiting Supervisor / Finance MFA"
          icon={<DollarSign className="h-5 w-5" />}
          accent={pendingRefunds.length > 0 ? "warning" : "success"}
        />
        <StatCard
          label="Gate Manifests & Scans"
          value={`${manifests.length} · ${boardingEvents.length}`}
          subvalue="Stop Manifests · Boarding Events"
          icon={<ClipboardCheck className="h-5 w-5" />}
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

      {/* 4 Supervisor Command Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-border pb-3">
        {[
          { id: "tills" as SupTab, label: "1. Cash Tills & Variances", icon: Wallet, count: flaggedClosings.length },
          { id: "disruptions" as SupTab, label: "2. Disruptions & Coach Swaps", icon: AlertTriangle, count: openIncidents.length },
          { id: "approvals" as SupTab, label: "3. Refund & Override Queue", icon: FileCheck2, count: pendingRefunds.length },
          { id: "boarding" as SupTab, label: "4. Gate & Manifest Monitor", icon: Users, count: manifests.length },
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
              <span>{tr(t.label)}</span>
              {t.count > 0 && (
                <span
                  className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold ${
                    active ? "bg-white/20 text-white" : "bg-muted text-foreground"
                  }`}
                >
                  {t.count}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* TAB 1: CASH TILLS & VARIANCE REVIEW */}
      {tab === "tills" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <Section
            title="Live Station Cash Tills"
            description="Open and recently closed counter drawers across assigned stations"
            className="lg:col-span-6"
          >
            {shifts.length === 0 ? (
              <TableEmpty message="No cash shifts recorded yet." />
            ) : (
              <div className="space-y-3">
                {shifts.slice(0, 12).map((sh) => {
                  const st = stationById[sh.station_id];
                  return (
                    <div
                      key={sh.id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card p-4"
                    >
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-bold text-primary">{sh.doc_number}</span>
                          <Badge tone={statusToTone(sh.status)} dot>
                            {trStatus(sh.status)}
                          </Badge>
                        </div>
                        <p className="mt-1 text-sm font-bold text-foreground">
                          {sh.till_code} · {st ? `${st.code} — ${st.display_name}` : tr("Station")}
                        </p>
                        <p className="khmer-safe mt-0.5 text-xs text-muted-fg">
                          {tr("Opening Float")}:{" "}
                          <strong className="font-mono text-foreground">
                            {formatMoney(sh.opening_float, sh.currency)}
                          </strong>
                        </p>
                      </div>
                      <Button size="sm" variant="outline" onClick={() => router.push(`/ops/shifts/${sh.id}`)}>
                        {tr("Inspect")}
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  );
                })}
              </div>
            )}
          </Section>

          <Section
            title="Shift Closings & Variance Disposition"
            description="Review cash drawer over/short variances and record supervisor sign-off"
            className="lg:col-span-6"
          >
            {closings.length === 0 ? (
              <TableEmpty message="No shift closings submitted yet." />
            ) : (
              <div className="space-y-3">
                {closings.slice(0, 12).map((cl) => {
                  const sh = shiftById[cl.shift_id];
                  const varianceNum = Number(cl.variance || 0);
                  const isZero = Math.abs(varianceNum) < 0.005;
                  return (
                    <div
                      key={cl.id}
                      className={`rounded-xl border p-4 ${
                        cl.variance_flagged ? "border-warning/50 bg-warning-soft/40" : "border-border bg-card"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-bold text-primary">
                            {sh?.doc_number || cl.shift_id.slice(0, 8)}
                          </span>
                          <span className="text-xs font-semibold text-foreground">{sh?.till_code || ""}</span>
                        </div>
                        <Badge tone={isZero ? "success" : "warning"} dot>
                          {isZero ? "Balanced" : `${varianceNum > 0 ? "+" : ""}${formatMoney(varianceNum, "USD")}`}
                        </Badge>
                      </div>
                      <div className="mt-2 grid grid-cols-2 gap-2 text-xs text-muted-fg">
                        <span>
                          {tr("Expected")}: <strong className="font-mono text-foreground">{formatMoney(cl.expected, "USD")}</strong>
                        </span>
                        <span>
                          {tr("Counted")}: <strong className="font-mono text-foreground">{formatMoney(cl.counted, "USD")}</strong>
                        </span>
                      </div>
                      {cl.disposition_note && (
                        <p className="mt-2 text-xs text-muted-fg">{cl.disposition_note}</p>
                      )}
                      {cl.variance_flagged && !cl.reviewed_by && (
                        <div className="mt-3 flex justify-end">
                          <Button size="sm" variant="primary" onClick={() => setReviewModal(cl)}>
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            {tr("Review Variance")}
                          </Button>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </Section>
        </div>
      )}

      {/* TAB 2: DISRUPTIONS & VEHICLE SWAPS */}
      {tab === "disruptions" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <Section
            title="Operational Incidents & Delays"
            description="Log delays or disruptions and broadcast passenger notices"
            className="lg:col-span-6"
            actions={
              <Button size="sm" variant="primary" onClick={() => setIncidentModal(true)}>
                <Plus className="h-3.5 w-3.5" />
                {tr("Log Incident")}
              </Button>
            }
          >
            {incidents.length === 0 ? (
              <TableEmpty message="No operational incidents recorded." />
            ) : (
              <div className="space-y-3">
                {incidents.slice(0, 12).map((inc) => {
                  const trp = tripById[inc.trip_id];
                  return (
                    <div key={inc.id} className="rounded-xl border border-border bg-card p-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-bold text-primary">{inc.doc_number}</span>
                          <Badge tone="warning">{inc.incident_type}</Badge>
                          {Number(inc.delay_minutes) > 0 && (
                            <span className="inline-flex items-center gap-1 font-mono text-xs font-bold text-danger">
                              <Clock className="h-3 w-3" />+{inc.delay_minutes}m
                            </span>
                          )}
                        </div>
                        <Badge tone={statusToTone(inc.status)} dot>
                          {trStatus(inc.status)}
                        </Badge>
                      </div>
                      <p className="mt-1.5 text-xs font-semibold text-foreground">
                        {trp ? `${trp.service_code} · ${trp.service_date}` : inc.trip_id.slice(0, 8)}
                      </p>
                      <p className="mt-1 text-xs text-muted-fg">{inc.note}</p>
                    </div>
                  );
                })}
              </div>
            )}
          </Section>

          <Section
            title="Vehicle Swaps & Reaccommodation"
            description="Substitute standby coaches and track displaced traveler cases"
            className="lg:col-span-6"
            actions={
              <Button size="sm" variant="primary" onClick={() => setSwapModal(true)}>
                <Bus className="h-3.5 w-3.5" />
                {tr("Swap Coach")}
              </Button>
            }
          >
            <div className="space-y-4">
              {swaps.length === 0 ? (
                <TableEmpty message="No vehicle swaps recorded yet." />
              ) : (
                swaps.slice(0, 8).map((sw) => {
                  const trp = tripById[sw.trip_id];
                  const oldV = vehicleById[sw.old_vehicle_id];
                  const newV = vehicleById[sw.new_vehicle_id];
                  return (
                    <div
                      key={sw.id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card p-4"
                    >
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-bold text-primary">{sw.doc_number}</span>
                          <Badge tone={statusToTone(sw.status)} dot>
                            {trStatus(sw.status)}
                          </Badge>
                        </div>
                        <p className="mt-1 text-sm font-bold text-foreground">
                          {oldV?.fleet_no || "?"} → {newV?.fleet_no || "?"}{" "}
                          <span className="font-normal text-muted-fg">
                            ({trp ? `${trp.service_code} · ${trp.service_date}` : ""})
                          </span>
                        </p>
                      </div>
                    </div>
                  );
                })
              )}

              {openCases.length > 0 && (
                <div className="space-y-2 rounded-xl border border-warning/50 bg-warning-soft/30 p-3.5">
                  <p className="khmer-safe text-xs font-bold text-foreground">
                    {tr("Passengers without a bus")}: {openCases.length}
                  </p>
                  {openCases.slice(0, 8).map((c) => (
                    <div
                      key={c.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-card p-2.5"
                    >
                      <span className="khmer-safe min-w-0 text-xs font-semibold text-foreground">
                        {caseLabels["booking-items"]?.[c.item_id] || "…"}
                      </span>
                      <Button size="sm" variant="primary" onClick={() => setHelpCaseId(c.id)}>
                        {tr("New Bus or Refund")}
                      </Button>
                    </div>
                  ))}
                  {openCases.length > 8 && (
                    <Button size="sm" variant="outline" onClick={() => router.push("/ops/reaccommodations")}>
                      {tr("See All")}
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Button>
                  )}
                </div>
              )}
            </div>
          </Section>
        </div>
      )}

      {/* TAB 3: REFUND & OVERRIDE APPROVAL QUEUE */}
      {tab === "approvals" && (
        <Section
          title="Refund Approval & Payout Queue"
          description="Approve requested refunds (requires TOTP 2FA) and submit payouts"
        >
          {refunds.length === 0 ? (
            <TableEmpty message="No refund requests recorded." />
          ) : (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {refunds.slice(0, 16).map((rf) => (
                <div
                  key={rf.id}
                  className={`flex flex-col justify-between gap-3 rounded-xl border p-4 ${
                    rf.status === "requested" ? "border-warning/50 bg-warning-soft/30" : "border-border bg-card"
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-bold text-primary">{rf.doc_number}</span>
                      <Badge tone={statusToTone(rf.status)} dot>
                        {trStatus(rf.status)}
                      </Badge>
                    </div>
                    <p className="mt-2 text-lg font-extrabold text-foreground tabular-nums">
                      {formatDualMoney(rf.amount, rate)}
                    </p>
                    <p className="mt-0.5 font-mono text-[11px] text-muted-fg">
                      {new Date(rf.created_at).toLocaleDateString()}
                    </p>
                  </div>

                  <div className="flex flex-wrap justify-end gap-2">
                    {rf.status === "requested" && (
                      <Button size="sm" variant="primary" disabled={busy} onClick={() => handleApproveRefund(rf.id)}>
                        <ShieldAlert className="h-3.5 w-3.5" />
                        {tr("Approve (MFA)")}
                      </Button>
                    )}
                    {rf.status === "approved" && (
                      <Button size="sm" variant="primary" disabled={busy} onClick={() => handleSubmitRefund(rf.id)}>
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        {tr("Submit Payout")}
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </Section>
      )}

      {/* TAB 4: GATE & MANIFEST MONITOR */}
      {tab === "boarding" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <Section
            title="Generated Stop Manifests"
            description="Select a manifest to inspect visual passenger boarding progress"
            className="lg:col-span-4"
            actions={
              <Button size="sm" variant="outline" onClick={() => router.push("/ops/manifests")}>
                {tr("Generate")}
              </Button>
            }
          >
            {manifests.length === 0 ? (
              <TableEmpty message="No stop manifests generated yet." />
            ) : (
              <div className="space-y-2">
                {manifests.map((m) => {
                  const trp = tripById[m.trip_id];
                  const count = Array.isArray(m.entries) ? m.entries.length : 0;
                  const active = m.id === selectedManifest?.id;
                  return (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => setSelectedManifestId(m.id)}
                      className={`w-full rounded-xl border p-3.5 text-left transition-all ${
                        active ? "border-primary bg-accent/60" : "border-border bg-card hover:border-primary/40"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-xs font-bold text-primary">
                          {trp?.service_code || m.trip_id.slice(0, 8)}
                        </span>
                        <Badge tone={m.offline_mode ? "warning" : "info"}>
                          {m.offline_mode ? "Offline" : `Rev ${m.revision}`}
                        </Badge>
                      </div>
                      <p className="mt-1 text-xs font-semibold text-foreground">
                        {trp?.service_date || ""} · {count} {tr("Passengers")}
                      </p>
                    </button>
                  );
                })}
              </div>
            )}
          </Section>

          <Section
            title={tr("Visual Passenger Boarding Checklist")}
            description="Live gate roster replacing raw manifest JSON entries"
            className="lg:col-span-8"
          >
            {!selectedManifest || manifestEntries.length === 0 ? (
              <TableEmpty message="Select a manifest with passengers to view boarding progress." />
            ) : (
              <div className="space-y-4">
                <div className="rounded-xl border border-border bg-muted/20 p-4">
                  <div className="flex items-center justify-between text-xs font-semibold">
                    <span className="khmer-safe text-foreground">{tr("Boarding Progress")}</span>
                    <span className="font-mono text-primary">
                      {boardedCount} / {manifestEntries.length} (
                      {Math.round((boardedCount / Math.max(manifestEntries.length, 1)) * 100)}%)
                    </span>
                  </div>
                  <div className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-muted">
                    <div
                      className="h-full rounded-full bg-success transition-all"
                      style={{ width: `${Math.round((boardedCount / Math.max(manifestEntries.length, 1)) * 100)}%` }}
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  {manifestEntries.map((entry: any, idx: number) => {
                    const isBoarded = Boolean(entry.boarded || entry.status === "boarded");
                    return (
                      <div
                        key={entry.ticket_id || idx}
                        className="flex items-center justify-between gap-3 rounded-xl border border-border bg-card p-3"
                      >
                        <div className="flex items-center gap-3">
                          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary/10 font-mono text-xs font-bold text-primary">
                            {entry.seat_label || "—"}
                          </span>
                          <div>
                            <p className="khmer-safe text-xs font-bold text-foreground">
                              {entry.traveler_name || entry.name || tr("Passenger")}
                            </p>
                            <p className="font-mono text-[11px] text-muted-fg">
                              {entry.serial || entry.pnr || ""}
                            </p>
                          </div>
                        </div>
                        <Badge tone={isBoarded ? "success" : "warning"} dot>
                          {isBoarded ? "Boarded" : "Pending"}
                        </Badge>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </Section>
        </div>
      )}

      <ReaccommodationDialog
        caseId={helpCaseId}
        onClose={() => setHelpCaseId(null)}
        onDone={async (text) => {
          setHelpCaseId(null);
          await loadAll();
          setBanner({ tone: "success", text });
        }}
      />

      {/* Modal: Review Cash Closing Variance */}
      <Modal
        open={Boolean(reviewModal)}
        onClose={() => setReviewModal(null)}
        title="Supervisor Variance Review"
      >
        <form onSubmit={handleReviewVariance} className="space-y-4">
          <div>
            <FieldLabel required>Disposition Note</FieldLabel>
            <ChoiceInput
              allowOther
              value={reviewNote}
              onChange={setReviewNote}
              options={[
                "Variance verified against physical till slip.",
                "Counting mistake corrected",
                "Wrong change given to passenger",
              ].map((v) => ({ value: v, label: v }))}
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setReviewModal(null)}>
              {tr("Cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={busy || !reviewNote.trim()}>
              {tr("Approve & Sign Off")}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Modal: Log & Announce Incident */}
      <Modal open={incidentModal} onClose={() => setIncidentModal(false)} title="Log Incident & Announce Delay">
        <form onSubmit={handleOpenAndAnnounceIncident} className="space-y-4">
          <div>
            <FieldLabel required>Departure Trip</FieldLabel>
            <Select
              value={incidentForm.trip_id}
              onChange={(v) => setIncidentForm((p) => ({ ...p, trip_id: v }))}
              options={tripOptions}
              searchable
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <FieldLabel required>Incident Type</FieldLabel>
              <Select
                value={incidentForm.incident_type}
                onChange={(v) => setIncidentForm((p) => ({ ...p, incident_type: v }))}
                options={[
                  { value: "DELAY", label: "Delay" },
                  { value: "VEHICLE_SWAP", label: "Vehicle swap" },
                  { value: "SEAT_BLOCK", label: "Seat block" },
                  { value: "CANCELLATION", label: "Cancellation" },
                ]}
              />
            </div>
            <div>
              <FieldLabel>Delay (Minutes)</FieldLabel>
              <Input
                type="number"
                min={0}
                value={incidentForm.delay_minutes}
                onChange={(e) => setIncidentForm((p) => ({ ...p, delay_minutes: e.target.value }))}
              />
            </div>
          </div>
          <div>
            <FieldLabel required>Passenger Notice / Operational Note</FieldLabel>
            <ChoiceInput
              allowOther
              value={incidentForm.note}
              onChange={(v) => setIncidentForm((p) => ({ ...p, note: v }))}
              placeholder="20-minute delay due to traffic on National Road 6"
              options={["Heavy rain", "Traffic", "Road works", "Vehicle breakdown"].map((v) => ({ value: v, label: v }))}
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setIncidentModal(false)}>
              {tr("Cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={busy || !incidentForm.note.trim()}>
              <Megaphone className="h-4 w-4" />
              {tr("Log & Announce")}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Modal: Coach Vehicle Swap */}
      <Modal open={swapModal} onClose={() => setSwapModal(false)} title="Apply Standby Coach Swap">
        <form onSubmit={handleCreateAndApplySwap} className="space-y-4">
          <div>
            <FieldLabel required>Departure Trip</FieldLabel>
            <Select
              value={swapForm.trip_id}
              onChange={(v) => setSwapForm((p) => ({ ...p, trip_id: v }))}
              options={tripOptions}
              searchable
            />
          </div>
          <div>
            <FieldLabel required>Original Vehicle</FieldLabel>
            <Select
              value={swapForm.old_vehicle_id}
              onChange={(v) => setSwapForm((p) => ({ ...p, old_vehicle_id: v }))}
              options={vehicleOptions}
            />
          </div>
          <div>
            <FieldLabel required>Replacement Standby Vehicle</FieldLabel>
            <Select
              value={swapForm.new_vehicle_id}
              onChange={(v) => setSwapForm((p) => ({ ...p, new_vehicle_id: v }))}
              options={vehicleOptions}
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setSwapModal(false)}>
              {tr("Cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={busy}>
              <Bus className="h-4 w-4" />
              {tr("Apply Vehicle Swap")}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
