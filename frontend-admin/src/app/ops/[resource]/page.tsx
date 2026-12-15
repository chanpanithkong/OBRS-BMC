"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  CheckCircle2,
  Download,
  Eye,
  Layers,
  Plus,
  QrCode,
  RefreshCw,
  Search,
  Wallet,
  XCircle,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { TableRowsSkeleton } from "@/components/skeletons";
import {
  Badge,
  Button,
  FieldLabel,
  Input,
  Modal,
  PageHeader,
  PaginationBar,
  PillSwitch,
  Section,
  Select,
  statusToTone,
  TableEmpty,
  Th,
} from "@/components/ui";
import { OPS_BY_SLUG, OpsActionSpec, OpsFieldSpec } from "@/lib/ops-catalog";
import { apiFetch, downloadFile, formatMoney } from "@/lib/api";
import { useBarcodeScanner } from "@/lib/use-barcode-scanner";

export default function OpsResourcePage() {
  const params = useParams();
  const router = useRouter();
  const slug = String(params?.resource || "");
  const meta = OPS_BY_SLUG[slug];
  const { tr, trStatus, can, activeStation, user } = useAuth();

  const [items, setItems] = useState<any[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState("");
  const [loading, setLoading] = useState(true);
  const [banner, setBanner] = useState<{ tone: "success" | "danger" | "info"; text: string } | null>(null);

  // Create modal state
  const [createOpen, setCreateOpen] = useState(false);
  const [formValues, setFormValues] = useState<Record<string, any>>({});
  const [relationOptions, setRelationOptions] = useState<Record<string, { value: string; label: string }[]>>({});
  const [saving, setSaving] = useState(false);

  // Row action prompt modal
  const [activeAction, setActiveAction] = useState<{ action: OpsActionSpec; row: any } | null>(null);
  const [actionInput, setActionInput] = useState("");

  // Specialized operational modals: Counter POS, Gate Scanner, Open Cash Shift, Generate Manifest, Price Quote
  const [posOpen, setPosOpen] = useState(false);
  const [posShifts, setPosShifts] = useState<any[]>([]);
  const [posTrips, setPosTrips] = useState<any[]>([]);
  const [posCalls, setPosCalls] = useState<any[]>([]);
  const [posSeats, setPosSeats] = useState<any[]>([]);
  const [posForm, setPosForm] = useState({
    shift_id: "",
    trip_id: "",
    from_call_id: "",
    to_call_id: "",
    seat_id: "",
    traveler_name: "",
    contact_phone: "",
  });

  const [gateOpen, setGateOpen] = useState(false);
  const [gateDevices, setGateDevices] = useState<any[]>([]);
  const [gateCalls, setGateCalls] = useState<any[]>([]);
  const [gateForm, setGateForm] = useState({
    device_assignment_id: "",
    trip_id: "",
    call_id: "",
    opaque_credential: "",
  });
  const [gateOutcome, setGateOutcome] = useState<any | null>(null);

  const [shiftModalOpen, setShiftModalOpen] = useState(false);
  const [shiftForm, setShiftForm] = useState({
    till_code: "TILL-PP-02",
    currency: "USD",
    opening_float: "50.00",
  });

  const [manifestModalOpen, setManifestModalOpen] = useState(false);
  const [manifestTrips, setManifestTrips] = useState<any[]>([]);
  const [manifestCalls, setManifestCalls] = useState<any[]>([]);
  const [manifestForm, setManifestForm] = useState({ trip_id: "", call_id: "", offline_mode: false });

  const loadData = useCallback(async () => {
    if (!meta) return;
    setLoading(true);
    try {
      const qs = new URLSearchParams({
        page: String(page),
        page_size: String(pageSize),
      });
      if (query.trim()) qs.set("q", query.trim());
      if (sort) qs.set("sort", sort);
      const res = await apiFetch(`/${meta.slug}?${qs.toString()}`);
      setItems(res.items || []);
      setTotal(res.total || 0);
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to load records" });
    } finally {
      setLoading(false);
    }
  }, [meta, page, pageSize, query, sort]);

  useEffect(() => {
    setPage(1);
    setQuery("");
    setSort("");
    setBanner(null);
  }, [slug]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // HID Keyboard-Wedge QR/Barcode Scanner on Gate Boarding Scans & Tickets & Counter POS!
  useBarcodeScanner(
    (scannedCode) => {
      if (slug === "scans" || gateOpen) {
        setGateOpen(true);
        setGateForm((prev) => ({ ...prev, opaque_credential: scannedCode }));
      } else {
        setQuery(scannedCode);
      }
    },
    slug === "scans" || slug === "tickets" || slug === "counter-sales" || gateOpen
  );

  const openCreateModal = async () => {
    if (!meta) return;
    const defaults: Record<string, any> = {};
    for (const f of meta.fields) {
      if (f.type === "boolean") defaults[f.name] = true;
      else if (f.options?.length) defaults[f.name] = f.options[0].value;
      else defaults[f.name] = "";
    }
    setFormValues(defaults);
    setCreateOpen(true);

    // Load relational dropdown options
    const rels: Record<string, { value: string; label: string }[]> = {};
    await Promise.all(
      meta.fields
        .filter((f) => f.type === "relation" && f.relationEndpoint)
        .map(async (f) => {
          try {
            const res = await apiFetch(`${f.relationEndpoint}?page_size=100`);
            rels[f.name] = (res.items || []).map((it: any) => ({
              value: String(it.id),
              label: `${it[f.relationLabelKey || "id"]}${
                f.relationSecondaryKey && it[f.relationSecondaryKey]
                  ? ` (${String(it[f.relationSecondaryKey]).slice(0, 24)})`
                  : ""
              }`,
            }));
            if (rels[f.name].length > 0 && !defaults[f.name]) {
              setFormValues((prev) => ({ ...prev, [f.name]: rels[f.name][0].value }));
            }
          } catch {
            rels[f.name] = [];
          }
        })
    );
    setRelationOptions(rels);
  };

  const handleCreateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!meta) return;
    setSaving(true);
    setBanner(null);
    try {
      const payload: Record<string, any> = {};
      for (const f of meta.fields) {
        const raw = formValues[f.name];
        if (raw === "" || raw === undefined) continue;
        if (f.type === "json") {
          payload[f.name] = JSON.parse(raw);
        } else if (f.type === "number") {
          payload[f.name] = Number(raw);
        } else {
          payload[f.name] = raw;
        }
      }
      await apiFetch(`/${meta.slug}`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setCreateOpen(false);
      setBanner({ tone: "success", text: tr("Record created successfully") });
      loadData();
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Creation failed" });
    } finally {
      setSaving(false);
    }
  };

  const triggerRowAction = async (action: OpsActionSpec, row: any, extraValue?: string) => {
    setSaving(true);
    setBanner(null);
    try {
      const path = action.pathTemplate.replace("{id}", row.id);
      const body: Record<string, any> = {};
      if (row.row_version !== undefined) body.row_version = row.row_version;
      if (action.promptReason) body.reason = extraValue || "Authorized operational action";
      if (action.promptField && extraValue) body[action.promptField.name] = extraValue;
      if (action.id === "suspend") body.sales_enabled = !row.sales_enabled;
      if (action.id === "disable") body.enabled = !row.enabled;
      if (action.id === "retire") body.available = !row.available;

      await apiFetch(path, {
        method: action.method,
        body: action.method === "POST" ? JSON.stringify(body) : undefined,
      });
      setActiveAction(null);
      setActionInput("");
      setBanner({ tone: "success", text: `${tr(action.label)} — ${tr("completed")}` });
      loadData();
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Action failed" });
    } finally {
      setSaving(false);
    }
  };

  // Counter POS Loader & Submit (API-BKG-012)
  const openCounterPos = async () => {
    setPosOpen(true);
    try {
      const [shRes, trRes] = await Promise.all([
        apiFetch("/shifts?status=open&page_size=50"),
        apiFetch("/trips?status=published&page_size=50"),
      ]);
      const shifts = shRes.items || [];
      const trips = trRes.items || [];
      setPosShifts(shifts);
      setPosTrips(trips);
      if (trips[0]) {
        await loadPosTripDetails(trips[0], shifts[0]?.id || "");
      }
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Could not load POS data" });
    }
  };

  const loadPosTripDetails = async (tripObj: any, shiftId: string) => {
    try {
      const [scRes, avRes] = await Promise.all([
        apiFetch("/stop-calls?page_size=100"),
        apiFetch(`/trips/${tripObj.id}/availability`),
      ]);
      const routeCalls = (scRes.items || [])
        .filter((c: any) => c.route_id === tripObj.route_id)
        .sort((a: any, b: any) => a.ordinal - b.ordinal);
      const freeSeats = (avRes.seat_list || []).filter((s: any) => s.selectable);
      setPosCalls(routeCalls);
      setPosSeats(freeSeats);
      setPosForm({
        shift_id: shiftId,
        trip_id: tripObj.id,
        from_call_id: routeCalls[0]?.id || "",
        to_call_id: routeCalls[routeCalls.length - 1]?.id || "",
        seat_id: freeSeats[0]?.seat_id || "",
        traveler_name: "",
        contact_phone: "",
      });
    } catch {
      // ignore
    }
  };

  const submitCounterPos = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setBanner(null);
    try {
      const res = await apiFetch("/counter-sales/sell", {
        method: "POST",
        idempotencyKey: `pos-${Date.now()}`,
        body: JSON.stringify({
          shift_id: posForm.shift_id,
          trip_id: posForm.trip_id,
          from_call_id: posForm.from_call_id,
          to_call_id: posForm.to_call_id,
          selections: [{ seat_id: posForm.seat_id }],
          travelers: [{ name_display: posForm.traveler_name || "Walk-in Passenger", category: "ADULT" }],
          contact: posForm.contact_phone
            ? { contact_value: posForm.contact_phone, channel: "sms", purpose: "service" }
            : undefined,
        }),
      });
      setPosOpen(false);
      setBanner({
        tone: "success",
        text: `${tr("Cash sale confirmed")} · PNR: ${res.booking?.pnr || ""}`,
      });
      loadData();
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Counter sale failed" });
    } finally {
      setSaving(false);
    }
  };

  // Gate Scanner Loader & Submit (API-BRD-014)
  const openGateScanner = async () => {
    setGateOpen(true);
    setGateOutcome(null);
    try {
      const [devRes, scRes] = await Promise.all([
        apiFetch("/device-assignments?page_size=50"),
        apiFetch("/stop-calls?page_size=100"),
      ]);
      // A crew member boards with their own scanner; the server rejects anyone else's (FR-097)
      const devs = (devRes.items || []).filter(
        (d: any) =>
          !d.revoked &&
          new Date(d.expires_at).getTime() > Date.now() &&
          (user?.role_code !== "CREW" || d.staff_id === user?.id)
      );
      const calls = scRes.items || [];
      setGateDevices(devs);
      setGateCalls(calls);
      setGateForm((prev) => ({
        ...prev,
        device_assignment_id: devs[0]?.id || "",
        trip_id: devs[0]?.trip_id || "",
        call_id: calls[0]?.id || "",
      }));
    } catch {
      // ignore
    }
  };

  const submitGateScan = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setGateOutcome(null);
    try {
      const res = await apiFetch("/scans/board", {
        method: "POST",
        idempotencyKey: `scan-${Date.now()}`,
        body: JSON.stringify({
          device_assignment_id: gateForm.device_assignment_id,
          trip_id: gateForm.trip_id,
          call_id: gateForm.call_id,
          opaque_credential: gateForm.opaque_credential.trim(),
        }),
      });
      setGateOutcome(res);
      loadData();
    } catch (err: any) {
      setGateOutcome({ accepted: false, reason: err?.code || "DENIED", message: err?.message });
    } finally {
      setSaving(false);
    }
  };

  if (!meta) {
    return (
      <Section title="Unknown Operational Screen">
        <TableEmpty message="The requested operational module route does not exist." />
      </Section>
    );
  }

  const allowCreate = meta.canCreate && can(meta.moduleCode, "create");

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<Layers className="h-5 w-5" />}
        title={meta.title}
        subtitle={tr(meta.subtitle)}
        action={
          <>
            <Button variant="outline" size="sm" onClick={loadData}>
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              {tr("Refresh")}
            </Button>

            {slug === "counter-sales" && can("BKG", "manage") && (
              <Button variant="primary" size="sm" onClick={openCounterPos}>
                <Wallet className="h-3.5 w-3.5" />
                {tr("Sell Cash Ticket")}
              </Button>
            )}

            {slug === "scans" && can("BRD", "manage") && (
              <Button variant="primary" size="sm" onClick={openGateScanner}>
                <QrCode className="h-3.5 w-3.5" />
                {tr("Board Passenger Scan")}
              </Button>
            )}

            {slug === "shifts" && can("FIN", "manage") && (
              <Button variant="primary" size="sm" onClick={() => setShiftModalOpen(true)}>
                <Plus className="h-3.5 w-3.5" />
                {tr("Open Cash Shift")}
              </Button>
            )}

            {slug === "manifests" && can("BRD", "manage") && (
              <Button
                variant="primary"
                size="sm"
                onClick={async () => {
                  setManifestModalOpen(true);
                  const [trRes, scRes] = await Promise.all([
                    apiFetch("/trips?page_size=50"),
                    apiFetch("/stop-calls?page_size=100"),
                  ]);
                  setManifestTrips(trRes.items || []);
                  setManifestCalls(scRes.items || []);
                  setManifestForm({
                    trip_id: trRes.items?.[0]?.id || "",
                    call_id: scRes.items?.[0]?.id || "",
                    offline_mode: false,
                  });
                }}
              >
                <Plus className="h-3.5 w-3.5" />
                {tr("Generate Stop Manifest")}
              </Button>
            )}

            {allowCreate && (
              <Button variant="primary" size="sm" onClick={openCreateModal}>
                <Plus className="h-3.5 w-3.5" />
                {tr("Create New")}
              </Button>
            )}
          </>
        }
      />

      {banner && (
        <div
          className={`khmer-safe flex items-center justify-between rounded-xl border px-4 py-3 text-xs font-medium ${
            banner.tone === "success"
              ? "border-success/25 bg-success-soft text-success"
              : banner.tone === "danger"
              ? "border-danger/25 bg-danger-soft text-danger"
              : "border-info/25 bg-info-soft text-info"
          }`}
        >
          <span>{banner.text}</span>
          <button type="button" onClick={() => setBanner(null)} className="underline">
            {tr("Dismiss")}
          </button>
        </div>
      )}

      <Section
        title={meta.title}
        description={meta.moduleName}
        flush
        actions={
          <div className="relative w-64">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-muted-fg" />
            <Input
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPage(1);
              }}
              placeholder="Search records..."
              className="pl-8 text-xs"
            />
          </div>
        }
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr>
                {meta.columns.map((col) => (
                  <Th
                    key={col.key}
                    sortKey={col.key}
                    currentSort={sort}
                    onSort={setSort}
                    align={col.kind === "money" ? "right" : "left"}
                  >
                    {col.label}
                  </Th>
                ))}
                <Th align="right">Actions</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {loading ? (
                <TableRowsSkeleton columns={meta.columns.length + 1} rows={8} />
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={meta.columns.length + 1}>
                    <TableEmpty message="No matching records found" />
                  </td>
                </tr>
              ) : (
                items.map((row) => (
                  <tr key={row.id} className="transition-colors hover:bg-card-hover">
                    {meta.columns.map((col) => {
                      const val = row[col.key];
                      if (col.kind === "badge") {
                        return (
                          <td key={col.key} className="px-4 py-3">
                            <Badge tone={statusToTone(String(val || ""))} dot>
                              {trStatus(String(val ?? "—"))}
                            </Badge>
                          </td>
                        );
                      }
                      if (col.kind === "bool") {
                        return (
                          <td key={col.key} className="px-4 py-3">
                            <Badge tone={val ? "success" : "neutral"}>{val ? "Yes" : "No"}</Badge>
                          </td>
                        );
                      }
                      if (col.kind === "money") {
                        return (
                          <td key={col.key} className="px-4 py-3 text-right font-semibold tabular-nums">
                            {formatMoney(val, row.currency || "USD")}
                          </td>
                        );
                      }
                      if (col.kind === "code") {
                        return (
                          <td key={col.key} className="px-4 py-3 font-mono text-xs font-semibold text-primary">
                            {val ? String(val).slice(0, 22) : "—"}
                          </td>
                        );
                      }
                      if (col.kind === "date") {
                        return (
                          <td key={col.key} className="px-4 py-3 text-xs text-muted-fg tabular-nums">
                            {val ? new Date(val).toLocaleString() : "—"}
                          </td>
                        );
                      }
                      return (
                        <td key={col.key} className="khmer-safe px-4 py-3 text-xs text-foreground">
                          {val !== null && val !== undefined && val !== "" ? String(val) : "—"}
                        </td>
                      );
                    })}
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                        {slug === "artifacts" && (
                          <Button
                            variant="secondary"
                            size="sm"
                            onClick={() => downloadFile(`/artifacts/${row.id}/pdf`, `ticket_${row.id}.pdf`)}
                          >
                            <Download className="h-3.5 w-3.5" />
                            {tr("PDF")}
                          </Button>
                        )}
                        {(meta.actions || [])
                          .filter((a) => a.rowLevel && can(meta.moduleCode, "manage"))
                          .map((act) => (
                            <Button
                              key={act.id}
                              variant={act.tone === "danger" ? "danger" : "secondary"}
                              size="sm"
                              onClick={() => {
                                if (act.promptReason || act.promptField) {
                                  setActiveAction({ action: act, row });
                                  setActionInput("");
                                } else {
                                  triggerRowAction(act, row);
                                }
                              }}
                            >
                              {tr(act.label)}
                            </Button>
                          ))}
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => router.push(`/ops/${meta.slug}/${row.id}`)}
                        >
                          <Eye className="h-3.5 w-3.5" />
                          {tr("Inspect")}
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        <PaginationBar
          page={page}
          pageSize={pageSize}
          total={total}
          onPageChange={setPage}
          onPageSizeChange={(sz) => {
            setPageSize(sz);
            setPage(1);
          }}
        />
      </Section>

      {/* Generic Create Record Modal */}
      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title={`Create ${tr(meta.title)}`}
        subtitle={tr(meta.subtitle)}
        footer={
          <>
            <Button variant="outline" onClick={() => setCreateOpen(false)}>
              {tr("Cancel")}
            </Button>
            <Button variant="primary" disabled={saving} onClick={handleCreateSubmit}>
              {saving ? tr("Saving...") : tr("Create Record")}
            </Button>
          </>
        }
      >
        <form onSubmit={handleCreateSubmit} className="space-y-4">
          {meta.fields.map((f: OpsFieldSpec) => (
            <div key={f.name}>
              {f.type === "boolean" ? (
                <PillSwitch
                  label={f.label}
                  checked={Boolean(formValues[f.name])}
                  onChange={(v) => setFormValues((prev) => ({ ...prev, [f.name]: v }))}
                />
              ) : (
                <>
                  <FieldLabel required={f.required}>{f.label}</FieldLabel>
                  {f.type === "select" ? (
                    <Select
                      value={String(formValues[f.name] || "")}
                      onChange={(v) => setFormValues((prev) => ({ ...prev, [f.name]: v }))}
                      options={f.options || []}
                    />
                  ) : f.type === "relation" ? (
                    <Select
                      searchable
                      value={String(formValues[f.name] || "")}
                      onChange={(v) => setFormValues((prev) => ({ ...prev, [f.name]: v }))}
                      options={relationOptions[f.name] || []}
                    />
                  ) : (
                    <Input
                      type={f.type === "number" ? "number" : f.type === "date" ? "date" : f.type === "datetime" ? "datetime-local" : "text"}
                      required={f.required}
                      value={String(formValues[f.name] ?? "")}
                      onChange={(e) => setFormValues((prev) => ({ ...prev, [f.name]: e.target.value }))}
                      placeholder={f.placeholder}
                    />
                  )}
                </>
              )}
            </div>
          ))}
        </form>
      </Modal>

      {/* Action Reason / Evidence Prompt Modal */}
      <Modal
        open={Boolean(activeAction)}
        onClose={() => setActiveAction(null)}
        title={activeAction ? activeAction.action.label : "Confirm Action"}
        subtitle="Provide mandatory audit reason or reference"
        size="sm"
        footer={
          <>
            <Button variant="outline" onClick={() => setActiveAction(null)}>
              {tr("Cancel")}
            </Button>
            <Button
              variant="primary"
              disabled={saving}
              onClick={() =>
                activeAction && triggerRowAction(activeAction.action, activeAction.row, actionInput)
              }
            >
              {tr("Confirm")}
            </Button>
          </>
        }
      >
        {activeAction && (
          <div>
            <FieldLabel required>
              {activeAction.action.promptField?.label || "Audit Reason"}
            </FieldLabel>
            <Input
              autoFocus
              value={actionInput}
              onChange={(e) => setActionInput(e.target.value)}
              placeholder={activeAction.action.promptField?.placeholder || "Enter reason..."}
            />
          </div>
        )}
      </Modal>

      {/* Assisted Station Counter Cash Sale POS Modal (WF-05, API-BKG-012) */}
      <Modal
        open={posOpen}
        onClose={() => setPosOpen(false)}
        title="Assisted Station Counter Cash Sale"
        subtitle="Shared live seat-leg inventory with instant cash drawer posting"
        footer={
          <>
            <Button variant="outline" onClick={() => setPosOpen(false)}>
              {tr("Cancel")}
            </Button>
            <Button variant="primary" disabled={saving || !posForm.shift_id || !posForm.seat_id} onClick={submitCounterPos}>
              {saving ? tr("Posting Cash...") : tr("Collect Cash & Issue Ticket")}
            </Button>
          </>
        }
      >
        <form onSubmit={submitCounterPos} className="space-y-4">
          <div>
            <FieldLabel required>Open Cash Shift Drawer</FieldLabel>
            <Select
              value={posForm.shift_id}
              onChange={(v) => setPosForm((p) => ({ ...p, shift_id: v }))}
              options={posShifts.map((s) => ({
                value: s.id,
                label: `${s.doc_number} · ${s.till_code} (${s.currency})`,
              }))}
            />
          </div>
          <div>
            <FieldLabel required>Published Departure</FieldLabel>
            <Select
              value={posForm.trip_id}
              onChange={(v) => {
                const trObj = posTrips.find((t) => t.id === v);
                if (trObj) loadPosTripDetails(trObj, posForm.shift_id);
              }}
              options={posTrips.map((t) => ({
                value: t.id,
                label: `${t.service_code} · ${t.service_date}`,
              }))}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <FieldLabel required>Origin Stop</FieldLabel>
              <Select
                value={posForm.from_call_id}
                onChange={(v) => setPosForm((p) => ({ ...p, from_call_id: v }))}
                options={posCalls.filter((c) => c.pickup).map((c) => ({ value: c.id, label: `Stop #${c.ordinal}` }))}
              />
            </div>
            <div>
              <FieldLabel required>Destination Stop</FieldLabel>
              <Select
                value={posForm.to_call_id}
                onChange={(v) => setPosForm((p) => ({ ...p, to_call_id: v }))}
                options={posCalls.filter((c) => c.dropoff).map((c) => ({ value: c.id, label: `Stop #${c.ordinal}` }))}
              />
            </div>
          </div>
          <div>
            <FieldLabel required>Available Seat</FieldLabel>
            <Select
              searchable
              value={posForm.seat_id}
              onChange={(v) => setPosForm((p) => ({ ...p, seat_id: v }))}
              options={posSeats.map((s) => ({
                value: s.seat_id,
                label: `${s.seat_label} (${s.seat_class})`,
              }))}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <FieldLabel required>Traveler Name (Khmer / Latin)</FieldLabel>
              <Input
                required
                value={posForm.traveler_name}
                onChange={(e) => setPosForm((p) => ({ ...p, traveler_name: e.target.value }))}
                placeholder="សុខ ដារ៉ា / Sok Dara"
              />
            </div>
            <div>
              <FieldLabel>Contact Phone</FieldLabel>
              <Input
                value={posForm.contact_phone}
                onChange={(e) => setPosForm((p) => ({ ...p, contact_phone: e.target.value }))}
                placeholder="+85512887766"
              />
            </div>
          </div>
        </form>
      </Modal>

      {/* Connected Gate Boarding Scanner Modal (WF-08, API-BRD-014, NFR-20) */}
      <Modal
        open={gateOpen}
        onClose={() => setGateOpen(false)}
        title="Connected Gate Boarding Scanner"
        subtitle="Live barcode and QR gate verification ready for handheld scanners"
        footer={
          <>
            <Button variant="outline" onClick={() => setGateOpen(false)}>
              {tr("Close")}
            </Button>
            <Button variant="primary" disabled={saving || !gateForm.opaque_credential} onClick={submitGateScan}>
              <QrCode className="h-4 w-4" />
              {tr("Verify & Board")}
            </Button>
          </>
        }
      >
        <form onSubmit={submitGateScan} className="space-y-4">
          <div>
            <FieldLabel required>Assigned Scanner Device</FieldLabel>
            <Select
              value={gateForm.device_assignment_id}
              onChange={(v) => {
                const d = gateDevices.find((x) => x.id === v);
                setGateForm((p) => ({ ...p, device_assignment_id: v, trip_id: d?.trip_id || p.trip_id }));
              }}
              options={gateDevices.map((d) => ({
                value: d.id,
                label: `${d.device_code} (Trip ${String(d.trip_id).slice(0, 8)})`,
              }))}
            />
          </div>
          <div>
            <FieldLabel required>Authorized Pickup Stop Occurrence</FieldLabel>
            <Select
              value={gateForm.call_id}
              onChange={(v) => setGateForm((p) => ({ ...p, call_id: v }))}
              options={gateCalls.map((c) => ({
                value: c.id,
                label: `Ordinal #${c.ordinal} (${String(c.id).slice(0, 8)})`,
              }))}
            />
          </div>
          <div>
            <FieldLabel required>Opaque Boarding QR Credential</FieldLabel>
            <Input
              data-scanner-allow="true"
              value={gateForm.opaque_credential}
              onChange={(e) => setGateForm((p) => ({ ...p, opaque_credential: e.target.value }))}
              placeholder="OBRS1...."
            />
          </div>

          {/* Section 14.1 & NFR-20: Large Gate Boarding Outcome Display */}
          {gateOutcome && (
            <div
              className={`rounded-2xl border-2 p-5 text-center ${
                gateOutcome.accepted
                  ? "border-success bg-success-soft text-success"
                  : "border-danger bg-danger-soft text-danger"
              }`}
            >
              <div className="mb-1 flex items-center justify-center gap-2 text-2xl font-black tracking-wide">
                {gateOutcome.accepted ? (
                  <>
                    <CheckCircle2 className="h-7 w-7" />
                    <span>{tr("BOARDING ACCEPTED")}</span>
                  </>
                ) : (
                  <>
                    <XCircle className="h-7 w-7" />
                    <span>{gateOutcome.reason || tr("SCAN DENIED")}</span>
                  </>
                )}
              </div>
              {gateOutcome.accepted ? (
                <p className="khmer-safe text-sm font-bold">
                  {tr("Seat")}: {gateOutcome.seat_label} · {gateOutcome.traveler_name}
                </p>
              ) : (
                <p className="khmer-safe text-xs font-semibold">{gateOutcome.message || gateOutcome.reason}</p>
              )}
            </div>
          )}
        </form>
      </Modal>

      {/* Open Cash Shift Modal (API-FIN-006) */}
      <Modal
        open={shiftModalOpen}
        onClose={() => setShiftModalOpen(false)}
        title="Open Station Cash Shift"
        subtitle="Isolated cash drawer balance by cashier, till, and currency"
        size="sm"
        footer={
          <>
            <Button variant="outline" onClick={() => setShiftModalOpen(false)}>
              {tr("Cancel")}
            </Button>
            <Button
              variant="primary"
              disabled={saving}
              onClick={async () => {
                setSaving(true);
                try {
                  await apiFetch("/shifts/open", {
                    method: "POST",
                    body: JSON.stringify({
                      station_id: activeStation?.id,
                      till_code: shiftForm.till_code,
                      currency: shiftForm.currency,
                      opening_float: shiftForm.opening_float,
                    }),
                  });
                  setShiftModalOpen(false);
                  setBanner({ tone: "success", text: tr("Cash shift opened") });
                  loadData();
                } catch (err: any) {
                  setBanner({ tone: "danger", text: err?.message || "Failed to open shift" });
                } finally {
                  setSaving(false);
                }
              }}
            >
              {tr("Open Shift")}
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <div>
            <FieldLabel required>Till Code</FieldLabel>
            <Input
              value={shiftForm.till_code}
              onChange={(e) => setShiftForm((p) => ({ ...p, till_code: e.target.value }))}
              placeholder="TILL-PP-02"
            />
          </div>
          <div>
            <FieldLabel required>Drawer Currency</FieldLabel>
            <Select
              value={shiftForm.currency}
              onChange={(v) => setShiftForm((p) => ({ ...p, currency: v }))}
              options={[
                { value: "USD", label: "USD — US Dollar" },
                { value: "KHR", label: "KHR — Cambodian Riel" },
              ]}
            />
          </div>
          <div>
            <FieldLabel required>Opening Float</FieldLabel>
            <Input
              type="number"
              value={shiftForm.opening_float}
              onChange={(e) => setShiftForm((p) => ({ ...p, opening_float: e.target.value }))}
              placeholder="50.00"
            />
          </div>
        </div>
      </Modal>

      {/* Generate Stop Manifest Modal (API-BRD-005) */}
      <Modal
        open={manifestModalOpen}
        onClose={() => setManifestModalOpen(false)}
        title="Generate Pickup Stop Manifest"
        subtitle="Verified passenger pickup manifest by departure and stop"
        size="sm"
        footer={
          <>
            <Button variant="outline" onClick={() => setManifestModalOpen(false)}>
              {tr("Cancel")}
            </Button>
            <Button
              variant="primary"
              disabled={saving}
              onClick={async () => {
                setSaving(true);
                try {
                  await apiFetch("/manifests/generate", {
                    method: "POST",
                    body: JSON.stringify(manifestForm),
                  });
                  setManifestModalOpen(false);
                  setBanner({ tone: "success", text: tr("Pickup manifest snapshot generated") });
                  loadData();
                } catch (err: any) {
                  setBanner({ tone: "danger", text: err?.message || "Manifest generation failed" });
                } finally {
                  setSaving(false);
                }
              }}
            >
              {tr("Generate Manifest")}
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <div>
            <FieldLabel required>Departure Trip</FieldLabel>
            <Select
              value={manifestForm.trip_id}
              onChange={(v) => setManifestForm((p) => ({ ...p, trip_id: v }))}
              options={manifestTrips.map((t) => ({ value: t.id, label: `${t.service_code} · ${t.service_date}` }))}
            />
          </div>
          <div>
            <FieldLabel required>Pickup Stop Occurrence</FieldLabel>
            <Select
              value={manifestForm.call_id}
              onChange={(v) => setManifestForm((p) => ({ ...p, call_id: v }))}
              options={manifestCalls.map((c) => ({ value: c.id, label: `Stop #${c.ordinal} (${String(c.id).slice(0, 8)})` }))}
            />
          </div>
          <PillSwitch
            label="Offline Outage Supervision Mode"
            description="Timestamp for supervised offline gate admission"
            checked={manifestForm.offline_mode}
            onChange={(v) => setManifestForm((p) => ({ ...p, offline_mode: v }))}
          />
        </div>
      </Modal>
    </div>
  );
}
