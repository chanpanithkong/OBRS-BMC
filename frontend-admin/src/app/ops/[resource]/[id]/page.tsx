"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, History, Save } from "lucide-react";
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
      ) : record && (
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
              {Object.entries(record).map(([k, v]) => (
                <div key={k} className="rounded-lg border border-border bg-muted/20 p-3">
                  <dt className="font-mono text-[11px] font-semibold text-muted-fg">{k}</dt>
                  <dd className="khmer-safe mt-1 break-all text-xs font-medium text-foreground">
                    {typeof v === "object" && v !== null ? JSON.stringify(v) : String(v ?? "—")}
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
      )}
    </div>
  );
}
