"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { Armchair, ArrowLeft, Compass, Save } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { DetailContentSkeleton } from "@/components/skeletons";
import {
  Badge,
  Button,
  FieldLabel,
  Input,
  PageHeader,
  PillSwitch,
  Section,
  statusToTone,
  TableEmpty,
  Th,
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
      description="Interactive cabin layout rendered from layout_cells"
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

function AttributeValue({ value, tr }: { value: any; tr: (k: string) => string }) {
  if (value === null || value === undefined || value === "") {
    return <span className="text-muted-fg">—</span>;
  }
  if (typeof value === "boolean") {
    return <Badge tone={value ? "success" : "neutral"}>{value ? "Yes" : "No"}</Badge>;
  }
  if (Array.isArray(value)) {
    if (value.length === 0) return <span className="text-muted-fg">[]</span>;
    if (value.every((v) => typeof v !== "object" || v === null)) {
      return (
        <div className="flex flex-wrap gap-1">
          {value.map((v, i) => (
            <Badge key={i} tone="neutral">
              {String(v)}
            </Badge>
          ))}
        </div>
      );
    }
    return (
      <details className="text-xs">
        <summary className="cursor-pointer font-semibold text-primary hover:underline">
          {`${value.length} ${tr("items")}`}
        </summary>
        <pre className="mt-2 max-h-48 overflow-auto rounded-lg bg-background p-2 font-mono text-[11px] text-foreground">
          {JSON.stringify(value, null, 2)}
        </pre>
      </details>
    );
  }
  if (typeof value === "object") {
    const entries = Object.entries(value);
    if (entries.length === 0) return <span className="text-muted-fg">{"{}"}</span>;
    return (
      <div className="space-y-1">
        {entries.slice(0, 8).map(([ek, ev]) => (
          <div key={ek} className="flex items-baseline justify-between gap-2 text-[11px]">
            <span className="font-mono text-muted-fg">{ek}</span>
            <span className="truncate font-semibold text-foreground">
              {typeof ev === "object" && ev !== null ? JSON.stringify(ev) : String(ev ?? "—")}
            </span>
          </div>
        ))}
        {entries.length > 8 && (
          <details className="pt-1 text-[11px]">
            <summary className="cursor-pointer font-semibold text-primary hover:underline">
              {`+${entries.length - 8} ${tr("more fields")}`}
            </summary>
            <pre className="mt-1.5 max-h-48 overflow-auto rounded-lg bg-background p-2 font-mono text-[10px]">
              {JSON.stringify(value, null, 2)}
            </pre>
          </details>
        )}
      </div>
    );
  }
  return <span className="break-words">{String(value)}</span>;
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
        if (editValues[f.name] !== undefined) {
          patchBody[f.name] = editValues[f.name];
        }
      }
      const updated = await apiFetch(`/${meta.slug}/${id}`, {
        method: "PATCH",
        body: JSON.stringify(patchBody),
      });
      setRecord(updated);
      setEditValues(updated);
      setMessage({ tone: "success", text: tr("Changes saved with optimistic row_version lock") });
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

  return (
    <div className="space-y-6">
      <PageHeader
        title={`${tr(meta.title)} · ${tr("Detail")}`}
        subtitle={`${tr(meta.moduleName)} · ${id}`}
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
                title="Record Attributes"
                description="Authoritative persisted state and optimistic concurrency version"
                className="lg:col-span-7"
                actions={
                  record.status ? (
                    <Badge tone={statusToTone(record.status)} dot>
                      {trStatus(record.status)}
                    </Badge>
                  ) : undefined
                }
              >
                <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {Object.entries(record)
                    .filter(([k]) => !(hasVisualLayoutCells && k === "layout_cells"))
                    .map(([k, v]) => (
                      <div key={k} className="rounded-lg border border-border bg-muted/20 p-3">
                        <dt className="font-mono text-[11px] font-semibold text-muted-fg">{k}</dt>
                        <dd className="khmer-safe mt-1 text-xs font-medium text-foreground">
                          <AttributeValue value={v} tr={tr} />
                        </dd>
                      </div>
                    ))}
                </dl>
              </Section>

              {/* Editable Form + Audit History */}
              <div className="space-y-6 lg:col-span-5">
                {canEdit && meta.fields.length > 0 && (
                  <Section
                    title="Edit Editable Fields"
                    description={`Row Version: v${record.row_version ?? 1}`}
                  >
                    <form onSubmit={handleUpdate} className="space-y-4">
                      {meta.fields
                        .filter((f) => f.name !== "password" && f.type !== "relation" && f.type !== "json")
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
                                <Input
                                  value={String(editValues[f.name] ?? "")}
                                  onChange={(e) => setEditValues((p) => ({ ...p, [f.name]: e.target.value }))}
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
                    title="Chronological Audit & Event History"
                    description="Immutable lineage recorded for this entity"
                    flush
                  >
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead>
                          <tr>
                            <Th>Event</Th>
                            <Th>Actor</Th>
                            <Th>Time</Th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border">
                          {[...(history?.booking_events || []), ...(history?.audit_events || [])].length === 0 ? (
                            <tr>
                              <td colSpan={3}>
                                <TableEmpty message="No audit events recorded yet" />
                              </td>
                            </tr>
                          ) : (
                            [...(history?.booking_events || []), ...(history?.audit_events || [])].map((ev: any) => (
                              <tr key={ev.id}>
                                <td className="px-4 py-2.5">
                                  <Badge tone="info">{ev.event_code || ev.event_type}</Badge>
                                </td>
                                <td className="px-4 py-2.5 text-muted-fg">{ev.actor_ref}</td>
                                <td className="px-4 py-2.5 text-muted-fg tabular-nums">
                                  {new Date(ev.occurred_at).toLocaleString()}
                                </td>
                              </tr>
                            ))
                          )}
                        </tbody>
                      </table>
                    </div>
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
