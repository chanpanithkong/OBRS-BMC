"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { Armchair, ArrowLeft, Compass, Save } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { readableCode } from "@/components/choice-input";
import { FieldControl, humanizeKey, RecordValue, REF_KIND, useRecordLabels } from "@/components/record-ui";
import { DetailContentSkeleton } from "@/components/skeletons";
import {
  Badge,
  Button,
  FieldLabel,
  PageHeader,
  PillSwitch,
  Section,
  statusToTone,
  TableEmpty,
} from "@/components/ui";
import { OPS_BY_SLUG } from "@/lib/ops-catalog";
import { apiFetch } from "@/lib/api";

interface LayoutCell {
  deck?: number;
  row: number;
  col: number;
  kind: string; // "seat" | "aisle" | "driver" | "door" | "empty"
  label?: string;
  seat_class?: string;
}

function LayoutCellsVisualMap({
  cells,
  tr,
  onOpenPlanner,
}: {
  cells: LayoutCell[];
  tr: (k: string) => string;
  onOpenPlanner: () => void;
}) {
  const seatCells = cells.filter((c) => c.kind === "seat");
  const vipCount = seatCells.filter((c) => c.seat_class === "VIP").length;
  const sleeperCount = seatCells.filter((c) => c.seat_class === "SLEEPER").length;
  const stdCount = seatCells.length - vipCount - sleeperCount;

  const rowNums = Array.from(new Set(cells.map((c) => Number(c.row)).filter((r) => r >= 1))).sort((a, b) => a - b);
  const colNums = Array.from(new Set(cells.map((c) => Number(c.col)).filter((c) => c >= 1))).sort((a, b) => a - b);
  const effectiveCols = colNums.length > 0 ? colNums : [1, 2, 3, 4, 5];

  return (
    <Section
      title="Visual Coach Seat Map"
      actions={
        <Button variant="outline" size="sm" onClick={onOpenPlanner}>
          <Compass className="h-3.5 w-3.5" />
          {tr("Planner Studio")}
        </Button>
      }
    >
      {seatCells.length === 0 ? (
        <TableEmpty message="No seat cells defined in this layout yet." />
      ) : (
        <div className="space-y-4">
          {/* Summary & Legend */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-muted/20 px-4 py-2.5 text-xs">
            <div className="flex flex-wrap items-center gap-3">
              <span className="inline-flex items-center gap-1.5 font-semibold text-foreground">
                <Armchair className="h-3.5 w-3.5 text-primary" />
                {seatCells.length} {tr("Seats")}
              </span>
              {stdCount > 0 && (
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded border border-primary/40 bg-primary/15" />
                  STANDARD ({stdCount})
                </span>
              )}
              {vipCount > 0 && (
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded border border-amber-500/50 bg-amber-500/20" />
                  VIP ({vipCount})
                </span>
              )}
              {sleeperCount > 0 && (
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded border border-violet-500/50 bg-violet-500/20" />
                  SLEEPER ({sleeperCount})
                </span>
              )}
            </div>
            <span className="font-mono text-[11px] text-muted-fg">
              {rowNums.length} × {effectiveCols.length}
            </span>
          </div>

          {/* Bus Cabin Grid */}
          <div className="mx-auto max-w-md rounded-3xl border-2 border-border bg-muted/15 p-5">
            <div className="mb-4 flex items-center justify-between border-b border-border pb-2.5 text-xs font-bold text-muted-fg">
              <span className="rounded-lg bg-muted px-2.5 py-1 font-mono">DRV</span>
              <span className="khmer-safe uppercase tracking-wider">{tr("Front of Coach")}</span>
              <span className="rounded-lg bg-muted px-2.5 py-1 font-mono">DOOR</span>
            </div>

            <div className="space-y-2">
              {rowNums.map((r) => (
                <div
                  key={r}
                  className="grid gap-2"
                  style={{ gridTemplateColumns: `repeat(${effectiveCols.length}, minmax(0, 1fr))` }}
                >
                  {effectiveCols.map((c) => {
                    const cell = cells.find((x) => Number(x.row) === r && Number(x.col) === c);
                    if (!cell || cell.kind === "aisle" || cell.kind === "empty") {
                      return (
                        <div
                          key={`${r}-${c}`}
                          className="flex items-center justify-center font-mono text-[10px] text-muted-fg/50"
                        >
                          {cell?.kind === "aisle" ? r : ""}
                        </div>
                      );
                    }
                    const sc = cell.seat_class || "STANDARD";
                    const cls =
                      sc === "VIP"
                        ? "border-amber-500/50 bg-amber-500/15 text-amber-700 dark:text-amber-300"
                        : sc === "SLEEPER"
                          ? "border-violet-500/50 bg-violet-500/15 text-violet-700 dark:text-violet-300"
                          : "border-primary/40 bg-primary/10 text-primary";
                    return (
                      <div
                        key={`${r}-${c}`}
                        className={`flex flex-col items-center justify-center rounded-xl border py-2 font-mono text-xs font-bold ${cls}`}
                      >
                        <span>{cell.label || `${r}-${c}`}</span>
                        <span className="text-[9px] font-medium opacity-75">{sc.slice(0, 3)}</span>
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </Section>
  );
}

const TECHNICAL = /^(id|tenant_id|created_by|created_at|updated_at|row_version|operation_key)$|_(digest|hash|key)$/;

/** Split a record the way people read it: facts first, then linked records, dates, and system fields last. */
function groupRecord(record: Record<string, any>, hidden: string[]) {
  const groups: Record<"main" | "links" | "dates" | "wide" | "technical", [string, any][]> = {
    main: [],
    links: [],
    dates: [],
    wide: [],
    technical: [],
  };
  for (const entry of Object.entries(record)) {
    const [key, value] = entry;
    if (hidden.includes(key)) continue;
    if (TECHNICAL.test(key)) groups.technical.push(entry);
    else if (REF_KIND[key]) groups.links.push(entry);
    else if (value !== null && typeof value === "object" && Object.keys(value).length > 0) groups.wide.push(entry);
    else if (typeof value === "string" && /^\d{4}-\d{2}-\d{2}(T|$)/.test(value)) groups.dates.push(entry);
    else groups.main.push(entry);
  }
  return groups;
}

export default function OpsResourceDetailPage() {
  const params = useParams();
  const router = useRouter();
  const slug = String(params?.resource || "");
  const id = String(params?.id || "");
  const meta = OPS_BY_SLUG[slug];
  const { tr, trStatus, can } = useAuth();

  const [record, setRecord] = useState<any | null>(null);
  const [editValues, setEditValues] = useState<Record<string, any>>({});
  const [history, setHistory] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);

  const labelRows = useMemo(() => (record ? [record] : []), [record]);
  const labels = useRecordLabels(labelRows);

  const loadDetail = useCallback(async () => {
    if (!meta || !id) return;
    setLoading(true);
    try {
      const rec = await apiFetch(`/${meta.slug}/${id}`);
      setRecord(rec);
      setEditValues(rec);
      if (meta.hasHistory) {
        const hist = await apiFetch(`/${meta.slug}/${id}/history`).catch(() => null);
        setHistory(hist);
      }
    } catch (err: any) {
      setMessage({ tone: "danger", text: err?.message || "Record not found" });
    } finally {
      setLoading(false);
    }
  }, [meta, id]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const handleUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!meta || !record) return;
    setSaving(true);
    setMessage(null);
    try {
      const patchBody: Record<string, any> = { row_version: record.row_version };
      for (const f of meta.fields) {
        if (editValues[f.name] !== undefined && editValues[f.name] !== record[f.name]) {
          patchBody[f.name] = editValues[f.name];
        }
      }
      if (Object.keys(patchBody).length === 1) {
        setMessage({ tone: "success", text: tr("Nothing was changed") });
        return;
      }
      const updated = await apiFetch(`/${meta.slug}/${id}`, {
        method: "PATCH",
        body: JSON.stringify(patchBody),
      });
      setRecord(updated);
      setEditValues(updated);
      setMessage({ tone: "success", text: tr("Changes saved") });
      loadDetail();
    } catch (err: any) {
      setMessage({ tone: "danger", text: err?.message || "Update failed" });
    } finally {
      setSaving(false);
    }
  };

  if (!meta) return null;

  const canEdit = meta.canUpdate && can(meta.moduleCode, "update");
  const hasVisualLayoutCells = record && Array.isArray(record.layout_cells);
  const groups = groupRecord(record || {}, hasVisualLayoutCells ? ["layout_cells"] : []);
  const labelFor = (key: string) =>
    meta.columns.find((c) => c.key === key)?.label || meta.fields.find((f) => f.name === key)?.label || humanizeKey(key);
  const recordName =
    record && (record.doc_number || record.pnr || record.serial || record.display_name || record.full_name || record.name_display);
  const events = [...(history?.booking_events || []), ...(history?.audit_events || [])].sort((a: any, b: any) =>
    String(b.occurred_at).localeCompare(String(a.occurred_at))
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title={recordName || `${tr(meta.title)} · ${tr("Detail")}`}
        subtitle={`${tr(meta.moduleName)} · ${tr(meta.title)}`}
        action={
          <Button variant="outline" size="sm" onClick={() => router.push(`/ops/${meta.slug}`)}>
            <ArrowLeft className="h-3.5 w-3.5" />
            {tr("Back to List")}
          </Button>
        }
      />

      {message && (
        <div
          className={`khmer-safe rounded-xl border px-4 py-3 text-xs font-medium ${
            message.tone === "success"
              ? "border-success/25 bg-success-soft text-success"
              : "border-danger/25 bg-danger-soft text-danger"
          }`}
        >
          {message.text}
        </div>
      )}

      {loading && !record ? (
        <DetailContentSkeleton />
      ) : (
        record && (
          <div className="space-y-6">
            {/* Visual Coach Seat Map when inspecting a Coach Layout (replaces raw layout_cells JSON wall) */}
            {hasVisualLayoutCells && (
              <LayoutCellsVisualMap
                cells={record.layout_cells}
                tr={tr}
                onOpenPlanner={() => router.push("/planner")}
              />
            )}

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              {/* Inspector Attributes */}
              <Section
                title="Record Details"
                className="lg:col-span-7"
                actions={
                  record.status ? (
                    <Badge tone={statusToTone(record.status)} dot>
                      {trStatus(record.status)}
                    </Badge>
                  ) : undefined
                }
              >
                <div className="space-y-6">
                  {(
                    [
                      ["main", "Main Details"],
                      ["links", "Linked Records"],
                      ["dates", "Dates & Times"],
                    ] as const
                  ).map(([group, heading]) =>
                    groups[group].length === 0 ? null : (
                      <div key={group}>
                        <h4 className="khmer-safe mb-1 text-xs font-bold text-muted-fg">{tr(heading)}</h4>
                        <dl className="grid grid-cols-1 gap-x-6 sm:grid-cols-2">
                          {groups[group].map(([k, v]) => (
                            <div key={k} className="flex items-center justify-between gap-3 border-b border-border py-2.5">
                              <dt className="khmer-safe shrink-0 text-xs text-muted-fg">{tr(labelFor(k))}</dt>
                              <dd className="min-w-0 text-right">
                                <RecordValue
                                  name={k}
                                  value={v}
                                  row={record}
                                  kind={meta.columns.find((c) => c.key === k)?.kind}
                                  labels={labels}
                                />
                              </dd>
                            </div>
                          ))}
                        </dl>
                      </div>
                    )
                  )}
                  {groups.wide.map(([k, v]) => (
                    <div key={k}>
                      <h4 className="khmer-safe mb-2 text-xs font-bold text-muted-fg">{tr(labelFor(k))}</h4>
                      <div className="rounded-lg border border-border p-3">
                        <RecordValue name={k} value={v} row={record} labels={labels} />
                      </div>
                    </div>
                  ))}
                  <details>
                    <summary className="khmer-safe cursor-pointer text-xs font-semibold text-muted-fg hover:text-foreground">
                      {tr("Technical details")}
                    </summary>
                    <dl className="mt-2 space-y-1.5">
                      {groups.technical.map(([k, v]) => (
                        <div key={k} className="flex flex-wrap justify-between gap-x-3 text-[11px]">
                          <dt className="khmer-safe text-muted-fg">{tr(humanizeKey(k))}</dt>
                          <dd className="break-all font-mono text-foreground">{v === null ? "—" : String(v)}</dd>
                        </div>
                      ))}
                    </dl>
                  </details>
                </div>
              </Section>

              {/* Editable Form + Audit History */}
              <div className="space-y-6 lg:col-span-5">
                {canEdit && meta.fields.length > 0 && (
                  <Section
                    title="Edit Details"
                  >
                    <form onSubmit={handleUpdate} className="space-y-4">
                      {meta.fields
                        .filter((f) => f.type !== "password" && f.type !== "relation" && f.type !== "import-rows")
                        .map((f) => (
                          <div key={f.name}>
                            {f.type === "boolean" ? (
                              <PillSwitch
                                label={f.label}
                                checked={Boolean(editValues[f.name])}
                                onChange={(v) => setEditValues((p) => ({ ...p, [f.name]: v }))}
                              />
                            ) : (
                              <>
                                <FieldLabel>{f.label}</FieldLabel>
                                <FieldControl
                                  field={f}
                                  value={editValues[f.name]}
                                  onChange={(v) => setEditValues((p) => ({ ...p, [f.name]: v }))}
                                />
                              </>
                            )}
                          </div>
                        ))}
                      <Button type="submit" variant="primary" disabled={saving}>
                        <Save className="h-3.5 w-3.5" />
                        {saving ? tr("Saving...") : tr("Save Changes")}
                      </Button>
                    </form>
                  </Section>
                )}

                {meta.hasHistory && (
                  <Section
                    title="History"
                    flush
                  >
                    {events.length === 0 ? (
                      <TableEmpty message="No audit events recorded yet" />
                    ) : (
                      <ol className="max-h-[480px] overflow-y-auto px-5 py-4">
                        {events.map((ev: any) => (
                          <li key={ev.id} className="relative border-l-2 border-border pb-4 pl-4 last:pb-0">
                            <span className="absolute -left-[5px] top-1 h-2 w-2 rounded-full bg-primary" />
                            <p className="khmer-safe text-xs font-semibold text-foreground">
                              {readableCode(trStatus(ev.event_code || ev.event_type))}
                            </p>
                            <div className="mt-0.5 flex flex-wrap items-center gap-x-3 text-muted-fg">
                              <RecordValue name="occurred_at" value={ev.occurred_at} labels={labels} />
                              <RecordValue name="actor_ref" value={ev.actor_ref} labels={labels} />
                            </div>
                            {ev.reason_text && (
                              <p className="khmer-safe mt-0.5 text-xs text-foreground">{ev.reason_text}</p>
                            )}
                          </li>
                        ))}
                      </ol>
                    )}
                  </Section>
                )}
              </div>
            </div>
          </div>
        )
      )}
    </div>
  );
}
