"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  Ban,
  CalendarPlus,
  CheckCircle2,
  ClipboardCheck,
  Download,
  Eye,
  Layers,
  Megaphone,
  Play,
  Plus,
  QrCode,
  RefreshCw,
  Repeat,
  RotateCcw,
  Search,
  Send,
  Wallet,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { ImportRowsEditor } from "@/components/import-rows-editor";
import { FieldControl, fetchLabels, RecordLabels, RecordValue, useRecordLabels } from "@/components/record-ui";
import { TableRowsSkeleton } from "@/components/skeletons";
import {
  Button,
  FieldLabel,
  Input,
  Modal,
  PageHeader,
  PaginationBar,
  PillSwitch,
  Section,
  Select,
  TableEmpty,
  Th,
  revealMessage,
} from "@/components/ui";
import { ReaccommodationDialog } from "@/components/reaccommodation-dialog";
import { actionAllowed, actionConfirm, actionLabel } from "@/lib/action-rules";
import { OPS_BY_SLUG, OpsActionSpec, OpsFieldSpec } from "@/lib/ops-catalog";
import { apiFetch, downloadFile, fetchAll, fetchDeskReference } from "@/lib/api";
import { useBarcodeScanner } from "@/lib/use-barcode-scanner";

const ACTION_ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  announce: Megaphone,
  apply: Repeat,
  approve: CheckCircle2,
  cancel: Ban,
  cancel_item: Ban,
  commit: CheckCircle2,
  disable: Ban,
  dispatch: Send,
  materialize: CalendarPlus,
  publish: Send,
  resolve: CheckCircle2,
  reverse: RotateCcw,
  review: ClipboardCheck,
  run: Play,
  submit: Send,
  suspend: Ban,
  validate: ClipboardCheck,
};

const actionIcon = (id: string) => {
  const Icon = ACTION_ICONS[id];
  return Icon ? <Icon className="h-3.5 w-3.5" /> : null;
};

/** Stops and seats chosen for another route or departure no longer fit. */
const clearedDependents = (fields: OpsFieldSpec[]) =>
  Object.fromEntries(
    fields.filter((f) => ["/stop-calls", "/seats"].includes(f.relationEndpoint || "")).map((f) => [f.name, ""])
  );

async function fetchAllLabels(refs: Record<string, string[]>): Promise<RecordLabels> {
  const merged: RecordLabels = {};
  await Promise.all(
    Object.entries(refs).flatMap(([kind, all]) => {
      const ids = Array.from(new Set(all));
      // The API names at most 200 records of one kind per request
      return Array.from({ length: Math.ceil(ids.length / 200) }, async (_, i) => {
        const part = await fetchLabels({ [kind]: ids.slice(i * 200, (i + 1) * 200) });
        merged[kind] = { ...merged[kind], ...part[kind] };
      });
    })
  );
  return merged;
}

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
  const [relationRows, setRelationRows] = useState<Record<string, any[]>>({});
  const [relationLabels, setRelationLabels] = useState<RecordLabels>({});
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);

  // Row action prompt modal
  const [activeAction, setActiveAction] = useState<{ action: OpsActionSpec; row: any } | null>(null);
  const [actionInput, setActionInput] = useState("");
  const [helpCaseId, setHelpCaseId] = useState<string | null>(null);

  // Specialized operational modals: Counter POS, Gate Scanner, Open Cash Shift, Generate Manifest, Price Quote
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

  const labels = useRecordLabels(items);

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

  // A code from a handheld scanner searches the list; on the scan log it opens the boarding desk
  useBarcodeScanner(
    (scannedCode) => {
      if (slug === "scans") router.push("/boarding");
      else setQuery(scannedCode);
    },
    slug === "scans" || slug === "tickets" || slug === "counter-sales"
  );

  const openCreateModal = async () => {
    if (!meta) return;
    const defaults: Record<string, any> = {};
    for (const f of meta.fields) {
      if (f.type === "boolean") defaults[f.name] = true;
      else if (f.type === "import-rows") defaults[f.name] = [];
      else if (f.type === "timezone") defaults[f.name] = "Asia/Phnom_Penh";
      else if (f.options?.length) defaults[f.name] = f.options[0].value;
      else defaults[f.name] = "";
    }
    setFormValues(defaults);
    setFormError("");
    setCreateOpen(true);

    const lists = await Promise.all(
      meta.fields
        .filter((f) => f.type === "relation" && f.relationEndpoint)
        .map(async (f) => [f.name, await fetchAll(f.relationEndpoint!, 3).catch(() => [])] as const)
    );
    const rows = Object.fromEntries(lists);
    const refs: Record<string, string[]> = {};
    for (const f of meta.fields) {
      if (rows[f.name]) (refs[f.relationEndpoint!.slice(1)] ||= []).push(...rows[f.name].map((r: any) => r.id));
      // Stops of different routes share names, so the list also says which route each belongs to
      if (f.relationEndpoint === "/stop-calls") (refs.routes ||= []).push(...rows[f.name].map((r: any) => r.route_id));
    }
    setRelationRows(rows);
    setRelationLabels(await fetchAllLabels(refs));
  };

  /** Choices for a linked field, narrowed to the route, departure or coach already picked in the form. */
  const relationOptions = (f: OpsFieldSpec): { value: string; label: string }[] => {
    const kind = (f.relationEndpoint || "").slice(1);
    const trip = relationRows.trip_id?.find((t) => t.id === formValues.trip_id);
    const routeId = formValues.route_id || trip?.route_id;
    let rows = relationRows[f.name] || [];
    if (kind === "stop-calls" && routeId) rows = rows.filter((c) => c.route_id === routeId);
    if (kind === "seats" && trip) rows = rows.filter((c) => c.layout_id === trip.layout_id);
    if (kind === "stop-calls") rows = [...rows].sort((a, b) => a.ordinal - b.ordinal);
    if (kind === "seats") rows = [...rows].sort((a, b) => a.row_no - b.row_no || a.col_no - b.col_no);
    return rows.map((row) => {
      const name = relationLabels[kind]?.[row.id] || row.doc_number || row.display_name || row.id.slice(0, 8);
      const route = kind === "stop-calls" && !routeId ? relationLabels.routes?.[row.route_id]?.split(" · ")[0] : "";
      return { value: row.id, label: route ? `${route} · ${name}` : name };
    });
  };

  const handleCreateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!meta) return;
    const missing = meta.fields.filter(
      (f) => f.required && f.type !== "boolean" && (!formValues[f.name] || formValues[f.name].length === 0)
    );
    if (missing.length) {
      setFormError(`${tr("Please fill in")}: ${missing.map((f) => tr(f.label)).join(", ")}`);
      return;
    }
    setSaving(true);
    setBanner(null);
    setFormError("");
    try {
      const payload: Record<string, any> = {};
      for (const f of meta.fields) {
        const raw = formValues[f.name];
        if (raw === "" || raw === undefined) continue;
        if (f.type === "number") {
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
      setFormError(err?.message || tr("Creation failed"));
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
      setBanner({ tone: "success", text: `${tr(actionLabel(slug, action.id, row, action.label))} — ${tr("completed")}` });
      loadData();
    } catch (err: any) {
      // The message sits on the page, so the question must not cover it
      setActiveAction(null);
      setBanner({ tone: "danger", text: err?.message || "Action failed" });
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

  const needsAnswer = Boolean(activeAction?.action.promptReason || activeAction?.action.promptField);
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
              <Button variant="primary" size="sm" onClick={() => router.push("/counter")}>
                <Wallet className="h-3.5 w-3.5" />
                {tr("Sell Cash Ticket")}
              </Button>
            )}

            {slug === "scans" && can("BRD", "manage") && (
              <Button variant="primary" size="sm" onClick={() => router.push("/boarding")}>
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
                  try {
                    const ref = await fetchDeskReference();
                    const names = Object.fromEntries(ref.stations.map((s) => [s.id, s.display_name]));
                    setManifestTrips(ref.trips);
                    setManifestCalls(
                      ref.stop_calls.filter((c) => c.pickup).map((c) => ({ ...c, name: names[c.station_id] }))
                    );
                    setManifestForm({ trip_id: ref.trips[0]?.id || "", call_id: "", offline_mode: false });
                  } catch (err: any) {
                    setBanner({ tone: "danger", text: err?.message || "Failed to load records" });
                  }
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
          key={banner.text}
          ref={revealMessage}
          role="status"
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
          <div className="relative w-full sm:w-64">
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
                      return (
                        <td key={col.key} className={`px-4 py-3 text-foreground ${col.kind === "money" ? "text-right" : ""}`}>
                          <RecordValue name={col.key} value={row[col.key]} row={row} kind={col.kind} labels={labels} />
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
                        {slug === "reaccommodations" &&
                          row.outcome_code === "PENDING_REVIEW" &&
                          can(meta.moduleCode, "manage") && (
                            <Button variant="primary" size="sm" onClick={() => setHelpCaseId(row.id)}>
                              <Repeat className="h-3.5 w-3.5" />
                              {tr("New Bus or Refund")}
                            </Button>
                          )}
                        {(meta.actions || [])
                          .filter(
                            (a) => a.rowLevel && can(meta.moduleCode, "manage") && actionAllowed(slug, a.id, row, items)
                          )
                          .map((act) => (
                            <Button
                              key={act.id}
                              variant={act.tone === "danger" ? "danger" : "secondary"}
                              size="sm"
                              onClick={() => {
                                if (act.promptReason || act.promptField || actionConfirm(slug, act.id)) {
                                  setActiveAction({ action: act, row });
                                  setActionInput("");
                                } else {
                                  triggerRowAction(act, row);
                                }
                              }}
                            >
                              {actionIcon(act.id)}
                              {tr(actionLabel(slug, act.id, row, act.label))}
                            </Button>
                          ))}
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => router.push(`/ops/${meta.slug}/${row.id}`)}
                        >
                          <Eye className="h-3.5 w-3.5" />
                          {tr("View")}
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
        title={`${tr("Create New")} · ${tr(meta.title)}`}
        subtitle={meta.subtitle}
        size={meta.fields.some((f) => f.type === "import-rows") ? "lg" : "md"}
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
          {formError && (
            <p
              role="alert"
              className="khmer-safe rounded-lg border border-danger/25 bg-danger-soft px-3 py-2 text-xs font-medium text-danger"
            >
              {formError}
            </p>
          )}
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
                  {f.type === "import-rows" ? (
                    <ImportRowsEditor
                      key={formValues.import_kind}
                      kind={formValues.import_kind || "routes"}
                      rows={formValues[f.name] || []}
                      onChange={(rows) => setFormValues((prev) => ({ ...prev, [f.name]: rows }))}
                    />
                  ) : (
                    <FieldControl
                      field={f}
                      value={formValues[f.name]}
                      onChange={(v) =>
                        setFormValues((prev) => ({
                          ...prev,
                          // Rows and stops belong to what was picked before them
                          ...(f.name === "import_kind" ? { source_rows: [] } : {}),
                          ...(f.name === "route_id" || f.name === "trip_id" ? clearedDependents(meta.fields) : {}),
                          [f.name]: v,
                        }))
                      }
                      relationOptions={relationOptions(f)}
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
        title={
          activeAction
            ? actionLabel(slug, activeAction.action.id, activeAction.row, activeAction.action.label)
            : "Confirm Action"
        }
        subtitle="This is kept in the audit history"
        size="sm"
        footer={
          <>
            <Button variant="outline" onClick={() => setActiveAction(null)}>
              {tr("Cancel")}
            </Button>
            <Button
              variant={activeAction?.action.tone === "danger" ? "danger" : "primary"}
              disabled={saving || (needsAnswer && !actionInput.trim())}
              onClick={() =>
                activeAction && triggerRowAction(activeAction.action, activeAction.row, actionInput)
              }
            >
              {tr("Confirm")}
            </Button>
          </>
        }
      >
        {activeAction && actionConfirm(slug, activeAction.action.id) && (
          <p className="khmer-safe mb-3 text-sm text-foreground">{tr(actionConfirm(slug, activeAction.action.id)!)}</p>
        )}
        {activeAction && needsAnswer && (
          <div>
            <FieldLabel required>
              {activeAction.action.promptField?.label || "Reason"}
            </FieldLabel>
            <FieldControl
              field={{
                name: "answer",
                label: activeAction.action.promptField?.label || "Reason",
                type: activeAction.action.promptField?.type || "text",
                suggestions: activeAction.action.reasons,
                placeholder: activeAction.action.promptField?.placeholder || "Enter reason...",
                min: 0,
              }}
              value={actionInput}
              onChange={setActionInput}
            />
          </div>
        )}
      </Modal>

      <ReaccommodationDialog
        caseId={helpCaseId}
        onClose={() => setHelpCaseId(null)}
        onDone={(text) => {
          setHelpCaseId(null);
          setBanner({ tone: "success", text });
          loadData();
        }}
      />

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
              disabled={saving || !manifestForm.trip_id || !manifestForm.call_id}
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
              onChange={(v) => setManifestForm((p) => ({ ...p, trip_id: v, call_id: "" }))}
              options={manifestTrips.map((t) => ({ value: t.id, label: `${t.service_code} · ${t.service_date}` }))}
            />
          </div>
          <div>
            <FieldLabel required>Pickup Stop Occurrence</FieldLabel>
            <Select
              value={manifestForm.call_id}
              onChange={(v) => setManifestForm((p) => ({ ...p, call_id: v }))}
              options={manifestCalls
                .filter((c) => c.route_id === manifestTrips.find((t) => t.id === manifestForm.trip_id)?.route_id)
                .map((c) => ({ value: c.id, label: `${c.ordinal}. ${c.name}` }))}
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
