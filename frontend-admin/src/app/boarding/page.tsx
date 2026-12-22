"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  ClipboardCheck,
  Maximize2,
  Minimize2,
  QrCode,
  RefreshCw,
  ScanLine,
  Smartphone,
  Users,
  Volume2,
  VolumeX,
  XCircle,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import {
  Badge,
  Button,
  FieldLabel,
  Input,
  PageHeader,
  Section,
  Select,
  StatCard,
  TableEmpty,
  revealMessage,
} from "@/components/ui";
import { apiFetch, fetchDeskReference } from "@/lib/api";
import { CameraScanner } from "@/components/camera-scanner";
import { useBarcodeScanner } from "@/lib/use-barcode-scanner";

export default function GateBoardingDeskPage() {
  const { authenticated, principalType, can, user, tr } = useAuth();

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<{ tone: "success" | "danger" | "info"; text: string } | null>(null);

  const [trips, setTrips] = useState<any[]>([]);
  const [stations, setStations] = useState<any[]>([]);
  const [stopCalls, setStopCalls] = useState<any[]>([]);
  const [devices, setDevices] = useState<any[]>([]);
  const [manifests, setManifests] = useState<any[]>([]);

  const [selectedTripId, setSelectedTripId] = useState("");
  const [selectedCallId, setSelectedCallId] = useState("");
  const [selectedDeviceId, setSelectedDeviceId] = useState("");
  const [manualToken, setManualToken] = useState("");
  const [soundEnabled, setSoundEnabled] = useState(true);
  const [kioskMode, setKioskMode] = useState(false);
  const [lastScan, setLastScan] = useState<{
    ok: boolean;
    outcome: string;
    detail: string;
    seat?: string;
    passenger?: string;
  } | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [ref, devRes, manRes] = await Promise.all([
        fetchDeskReference(),
        apiFetch("/device-assignments?page=1&page_size=100").catch(() => ({ items: [] })),
        apiFetch("/manifests?page=1&page_size=50&sort=-generated_at").catch(() => ({ items: [] })),
      ]);
      const trpItems = ref.trips;
      const scItems = ref.stop_calls;
      // The server accepts a scanner only from the person it is assigned to, and only until it expires (FR-097)
      const devItems = (devRes.items || []).filter(
        (d: any) => !d.revoked && d.staff_id === user?.id && new Date(d.expires_at).getTime() > Date.now()
      );

      setTrips(trpItems);
      setStations(ref.stations);
      setStopCalls(scItems);
      setDevices(devItems);
      setManifests(manRes.items || []);

      if (trpItems.length > 0 && !selectedTripId) {
        const first = trpItems[0];
        setSelectedTripId(first.id);
        const rCalls = scItems
          .filter((c: any) => c.route_id === first.route_id)
          .sort((a: any, b: any) => Number(a.ordinal) - Number(b.ordinal));
        if (rCalls[0]) setSelectedCallId(rCalls[0].id);
        const devMatch = devItems.find((d: any) => d.trip_id === first.id);
        if (devMatch) setSelectedDeviceId(devMatch.id);
      }
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to load records" });
    } finally {
      setLoading(false);
    }
  }, [selectedTripId, user?.id]);

  useEffect(() => {
    if (!authenticated || principalType !== "staff") return;
    loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authenticated, principalType]);

  const stationById = useMemo(() => Object.fromEntries(stations.map((s) => [s.id, s])), [stations]);
  const selectedTrip = useMemo(() => trips.find((t) => t.id === selectedTripId) || null, [trips, selectedTripId]);

  const playScanTone = useCallback(
    (ok: boolean) => {
      if (!soundEnabled || typeof window === "undefined") return;
      try {
        const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
        if (!AudioCtx) return;
        const ctx = new AudioCtx();
        const now = ctx.currentTime;
        const freqs = ok ? [880, 1318.5] : [220, 185];
        freqs.forEach((f, idx) => {
          const osc = ctx.createOscillator();
          const gain = ctx.createGain();
          osc.type = ok ? "sine" : "sawtooth";
          osc.frequency.setValueAtTime(f, now + idx * 0.11);
          gain.gain.setValueAtTime(0.14, now + idx * 0.11);
          gain.gain.exponentialRampToValueAtTime(0.001, now + idx * 0.11 + 0.16);
          osc.connect(gain);
          gain.connect(ctx.destination);
          osc.start(now + idx * 0.11);
          osc.stop(now + idx * 0.11 + 0.17);
        });
      } catch {
        // Audio playback may be blocked until first user gesture
      }
    },
    [soundEnabled]
  );

  const tripStopCalls = useMemo(() => {
    if (!selectedTrip) return [];
    return stopCalls
      .filter((c) => c.route_id === selectedTrip.route_id)
      .sort((a, b) => Number(a.ordinal) - Number(b.ordinal));
  }, [stopCalls, selectedTrip]);

  const tripDevices = useMemo(
    () => devices.filter((d) => d.trip_id === selectedTripId && !d.revoked),
    [devices, selectedTripId]
  );

  const activeManifest = useMemo(() => {
    return (
      manifests.find((m) => m.trip_id === selectedTripId && (!selectedCallId || m.call_id === selectedCallId)) ||
      manifests.find((m) => m.trip_id === selectedTripId) ||
      null
    );
  }, [manifests, selectedTripId, selectedCallId]);

  // Keep call & device synced when switching trips
  useEffect(() => {
    if (!selectedTrip) return;
    if (tripStopCalls.length > 0 && !tripStopCalls.some((c) => c.id === selectedCallId)) {
      setSelectedCallId(tripStopCalls[0].id);
    }
    const matchingDev = tripDevices[0];
    setSelectedDeviceId(matchingDev ? matchingDev.id : "");
  }, [selectedTrip, tripStopCalls, tripDevices, selectedCallId]);

  const ensureDeviceAssigned = async (): Promise<string | null> => {
    if (selectedDeviceId) return selectedDeviceId;
    if (!selectedTripId || !user?.id) return null;
    try {
      const expiresAt = new Date(Date.now() + 12 * 3600 * 1000).toISOString();
      const created = await apiFetch("/device-assignments", {
        method: "POST",
        body: JSON.stringify({
          trip_id: selectedTripId,
          device_code: `GATE-${(user.role_code || "CREW").toUpperCase()}-01`,
          staff_id: user.id,
          expires_at: expiresAt,
        }),
      });
      await loadAll();
      setSelectedDeviceId(created.id);
      return created.id;
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Could not assign gate scanner device" });
      return null;
    }
  };

  /** quiet: after a scan the result of the scan is the message, and nothing may scroll the camera away */
  const handleGenerateManifest = async (quiet = false) => {
    if (!selectedTripId || !selectedCallId) return;
    setBusy(true);
    setBanner(null);
    try {
      await apiFetch("/manifests/generate", {
        method: "POST",
        body: JSON.stringify({ trip_id: selectedTripId, call_id: selectedCallId, offline_mode: false }),
      });
      await loadAll();
      if (!quiet) setBanner({ tone: "success", text: tr("Live boarding manifest refreshed.") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to generate manifest" });
    } finally {
      setBusy(false);
    }
  };

  const submitScan = useCallback(
    async (opts: { opaque_credential?: string; ticket_id?: string }) => {
      if (!selectedTripId || !selectedCallId) {
        setBanner({ tone: "danger", text: tr("Select a departure and boarding stop first.") });
        return;
      }
      setBusy(true);
      setBanner(null);
      try {
        const devId = await ensureDeviceAssigned();
        if (!devId) return;
        const res = await apiFetch("/scans/board", {
          method: "POST",
          body: JSON.stringify({
            device_assignment_id: devId,
            trip_id: selectedTripId,
            call_id: selectedCallId,
            ...opts,
          }),
        });
        const outcome = String(res.outcome_code || "BOARDED").toUpperCase();
        const isOk = outcome === "BOARDED" || outcome === "ACCEPTED";
        playScanTone(isOk);
        setLastScan({
          ok: isOk,
          outcome: isOk ? "Boarded" : "Do Not Board",
          detail:
            outcome === "WRONG_TRIP"
              ? `${tr("This ticket is for another bus")}: ${res.service_code || ""} · ${res.service_date || ""}`
              : outcome === "WRONG_STOP"
                ? `${tr("This ticket boards at another stop")}: ${tr(res.from_station_name || "")}`
                : "",
          seat: res.seat_label,
          passenger: res.traveler_name,
        });
        setManualToken("");
        await handleGenerateManifest(true);
      } catch (err: any) {
        playScanTone(false);
        setLastScan({
          ok: false,
          outcome: "Do Not Board",
          detail: err?.message || "Invalid or expired boarding QR credential",
        });
        // Often refused because the passenger boarded at another gate or cancelled: show that in the list
        await handleGenerateManifest(true);
      } finally {
        setBusy(false);
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [selectedTripId, selectedCallId, selectedDeviceId]
  );

  // HID hardware barcode/QR scanner listener (<50ms keystroke bursts)
  useBarcodeScanner(
    (scannedCode) => {
      if (scannedCode && !busy) {
        submitScan({ opaque_credential: scannedCode });
      }
    },
    Boolean(authenticated && principalType === "staff" && selectedTripId)
  );

  if (!authenticated || principalType !== "staff") return null;

  if (!can("BRD", "view")) {
    return (
      <Section title="Gate Boarding Desk">
        <TableEmpty message="This workspace requires Boarding & Manifest permissions." />
      </Section>
    );
  }

  const tripOptions = trips.map((t) => ({
    value: t.id,
    label: `${t.service_code} · ${t.service_date} (${t.status})`,
  }));
  const callOptions = tripStopCalls.map((c) => {
    const st = stationById[c.station_id];
    return { value: c.id, label: `${c.ordinal}. ${st ? `${st.code} — ${st.display_name}` : c.id.slice(0, 8)}` };
  });

  const entries: any[] = Array.isArray(activeManifest?.entries) ? activeManifest.entries : [];
  const boardedCount = entries.filter((e) => e.boarded || e.status === "boarded").length;
  const pct = entries.length > 0 ? Math.round((boardedCount / entries.length) * 100) : 0;

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<QrCode className="h-5 w-5" />}
        title="Boarding"
        subtitle="Scan tickets and see who is on the bus"
        action={
          <div className="flex flex-wrap gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setSoundEnabled((s) => !s)}
              title={tr("Toggle scan sound chimes")}
            >
              {soundEnabled ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
              {soundEnabled ? tr("Sound On") : tr("Muted")}
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setKioskMode((k) => !k)}
              title={tr("Toggle full-width fast-queue kiosk mode")}
            >
              {kioskMode ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
              {kioskMode ? tr("Exit Kiosk") : tr("Kiosk Mode")}
            </Button>
            <Button variant="outline" size="sm" onClick={loadAll} disabled={loading}>
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              {tr("Refresh")}
            </Button>
            <Button variant="primary" size="sm" onClick={() => handleGenerateManifest()} disabled={busy || !selectedTripId}>
              <ClipboardCheck className="h-3.5 w-3.5" />
              {tr("Refresh Manifest")}
            </Button>
          </div>
        }
      />

      {/* Gate KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Active Departure"
          value={selectedTrip ? selectedTrip.service_code : "—"}
          subvalue={selectedTrip ? selectedTrip.service_date : "Select departure"}
          icon={<QrCode className="h-5 w-5" />}
          accent="primary"
        />
        <StatCard
          label="Scanner Device"
          value={selectedDeviceId ? tr("Assigned") : tr("Auto-Assign")}
          subvalue="Camera or USB scanner"
          icon={<Smartphone className="h-5 w-5" />}
          accent={selectedDeviceId ? "success" : "info"}
        />
        <StatCard
          label="Boarded Passengers"
          value={`${boardedCount} / ${entries.length}`}
          subvalue={`${pct}% ${tr("Loaded")}`}
          icon={<Users className="h-5 w-5" />}
          accent={pct === 100 && entries.length > 0 ? "success" : "primary"}
        />
        <StatCard
          label="Last Scan Status"
          value={tr(lastScan ? lastScan.outcome : "Ready")}
          subvalue={lastScan ? lastScan.passenger || lastScan.detail : "Scan QR pass to board"}
          icon={<ScanLine className="h-5 w-5" />}
          accent={lastScan ? (lastScan.ok ? "success" : "danger") : "info"}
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

      {/* Main Split: Scanner & Instant Feedback (Left) + Passenger Manifest Roster (Right) */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Section
          title="1. Scan Tickets"
          description="Use this phone's camera, or a USB or Bluetooth scanner"
          className={kioskMode ? "lg:col-span-12" : "lg:col-span-5"}
        >
          <div className="space-y-4">
            <div>
              <FieldLabel required>Departure Service</FieldLabel>
              <Select
                value={selectedTripId}
                onChange={setSelectedTripId}
                options={tripOptions.length > 0 ? tripOptions : [{ value: "", label: tr("No active departures") }]}
                searchable
              />
            </div>

            <div>
              <FieldLabel required>Boarding Stop</FieldLabel>
              <Select
                value={selectedCallId}
                onChange={setSelectedCallId}
                options={callOptions.length > 0 ? callOptions : [{ value: "", label: tr("Select trip first") }]}
              />
            </div>

            {lastScan && (
              <div
                role="status"
                className={`rounded-2xl border-2 p-4 ${
                  lastScan.ok
                    ? "border-success bg-success-soft text-success"
                    : "border-danger bg-danger-soft text-danger"
                }`}
              >
                <div className="flex items-center gap-3">
                  {lastScan.ok ? (
                    <CheckCircle2 className="h-8 w-8 shrink-0" />
                  ) : (
                    <XCircle className="h-8 w-8 shrink-0" />
                  )}
                  <div>
                    <p className="khmer-safe text-lg font-black tracking-tight">{tr(lastScan.outcome)}</p>
                    {lastScan.passenger && (
                      <p className="khmer-safe text-sm font-bold text-foreground">
                        {lastScan.passenger} {lastScan.seat ? `· ${tr("Seat")} ${lastScan.seat}` : ""}
                      </p>
                    )}
                    {lastScan.detail && <p className="khmer-safe mt-0.5 text-xs opacity-90">{lastScan.detail}</p>}
                  </div>
                </div>
              </div>
            )}
            <CameraScanner paused={busy} onScan={(code) => submitScan({ opaque_credential: code })} />

            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (manualToken.trim()) submitScan({ opaque_credential: manualToken.trim() });
              }}
              className="space-y-3 rounded-xl border border-border bg-muted/20 p-4"
            >
              <FieldLabel>Ticket Code</FieldLabel>
              <div className="flex gap-2">
                <Input
                  value={manualToken}
                  onChange={(e) => setManualToken(e.target.value)}
                  placeholder="Scan or type the ticket code"
                  className="font-mono text-xs"
                />
                <Button type="submit" variant="primary" disabled={busy || !manualToken.trim()}>
                  <ScanLine className="h-4 w-4" />
                  {tr("Board")}
                </Button>
              </div>
            </form>

            {/* Big High-Contrast Gate Verdict Card */}
          </div>
        </Section>

        <Section
          title="2. Live Passenger Manifest Roster"
          description="Tap Admit on any pending passenger if scanning is unavailable"
          className="lg:col-span-7"
        >
          {entries.length === 0 ? (
            <TableEmpty message="No manifest generated for this departure yet. Click Refresh Manifest above." />
          ) : (
            <div className="space-y-4">
              <div className="rounded-xl border border-border bg-muted/20 p-4">
                <div className="flex items-center justify-between text-xs font-semibold">
                  <span className="khmer-safe text-foreground">{tr("Coach Boarding Progress")}</span>
                  <span className="font-mono text-primary">
                    {boardedCount} / {entries.length} ({pct}%)
                  </span>
                </div>
                <div className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-muted">
                  <div className="h-full rounded-full bg-success transition-all" style={{ width: `${pct}%` }} />
                </div>
              </div>

              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                {entries.map((entry: any, idx: number) => {
                  const isBoarded = Boolean(entry.boarded || entry.status === "boarded");
                  return (
                    <div
                      key={entry.ticket_id || idx}
                      className="flex items-center justify-between gap-3 rounded-xl border border-border bg-card p-3"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary/10 font-mono text-xs font-bold text-primary">
                          {entry.seat_label || "—"}
                        </span>
                        <div className="min-w-0">
                          <p className="khmer-safe truncate text-xs font-bold text-foreground">
                            {entry.traveler_name || entry.name || tr("Passenger")}
                          </p>
                          <p className="truncate font-mono text-[11px] text-muted-fg">
                            {entry.serial || entry.pnr || ""}
                          </p>
                        </div>
                      </div>
                      {isBoarded ? (
                        <Badge tone="success" dot>
                          {tr("Boarded")}
                        </Badge>
                      ) : (
                        <Button
                          size="sm"
                          variant="primary"
                          disabled={busy || !entry.ticket_id}
                          onClick={() => submitScan({ ticket_id: entry.ticket_id })}
                        >
                          {tr("Admit")}
                        </Button>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </Section>
      </div>
    </div>
  );
}
