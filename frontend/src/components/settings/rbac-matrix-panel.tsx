"use client";

import React, { useEffect, useMemo, useState } from "react";
import { Check, Grid, Save, Shield, Users } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { Badge, Button, Section, Tooltip } from "@/components/ui";
import { apiFetch } from "@/lib/api";

const FLAG_SHORT: Record<string, string> = {
  view: "V",
  create: "C",
  update: "U",
  delete: "D",
  approve: "A",
  void: "X",
  export: "E",
  manage: "M",
};

function summarizeTier(flags: Record<string, boolean> | undefined): {
  tier: "M" | "A" | "W" | "V" | "—";
  tone: string;
  activeList: string[];
} {
  if (!flags) return { tier: "—", tone: "border-border bg-muted/50 text-muted-fg", activeList: [] };
  const activeList = Object.entries(FLAG_SHORT)
    .filter(([k]) => Boolean(flags[k]))
    .map(([, v]) => v);
  if (flags.manage) {
    return { tier: "M", tone: "border-primary/30 bg-accent text-primary font-bold", activeList };
  }
  if (flags.approve || flags.void) {
    return { tier: "A", tone: "border-warning/30 bg-warning-soft text-warning font-bold", activeList };
  }
  if (flags.create || flags.update || flags.delete) {
    return { tier: "W", tone: "border-success/25 bg-success-soft text-success font-bold", activeList };
  }
  if (flags.view || flags.export) {
    return { tier: "V", tone: "border-info/25 bg-info-soft text-info font-semibold", activeList };
  }
  return { tier: "—", tone: "border-border bg-muted/40 text-muted-fg", activeList: [] };
}

export function RbacMatrixPanel() {
  const { tr, can, refreshProfile } = useAuth();
  const [view, setView] = useState<"matrix" | "editor" | "directory">("matrix");
  const [roles, setRoles] = useState<any[]>([]);
  const [modules, setModules] = useState<any[]>([]);
  const [flags, setFlags] = useState<string[]>([]);
  const [matrix, setMatrix] = useState<Record<string, Record<string, Record<string, boolean>>>>({});
  const [selectedRole, setSelectedRole] = useState("ADM");
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState("");

  const loadMatrix = async () => {
    try {
      const res = await apiFetch("/settings/rbac");
      setRoles(res.roles || []);
      setModules(res.modules || []);
      setFlags(res.flags || []);
      setMatrix(res.matrix || {});
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadMatrix();
  }, []);

  const modulesByDomain = useMemo(() => {
    const grouped: Record<string, any[]> = {};
    for (const m of modules) {
      const dom = m.domain || "Operations";
      if (!grouped[dom]) grouped[dom] = [];
      grouped[dom].push(m);
    }
    return Object.entries(grouped);
  }, [modules]);

  const roleCoverage = useMemo(() => {
    const out: Record<string, { grantedModules: number; pct: number; mCount: number; wCount: number; vCount: number }> = {};
    for (const r of roles) {
      const rMap = matrix[r.code] || {};
      let granted = 0;
      let mCount = 0;
      let wCount = 0;
      let vCount = 0;
      for (const m of modules) {
        const s = summarizeTier(rMap[m.code]);
        if (s.tier !== "—") granted += 1;
        if (s.tier === "M" || s.tier === "A") mCount += 1;
        else if (s.tier === "W") wCount += 1;
        else if (s.tier === "V") vCount += 1;
      }
      const pct = modules.length ? Math.round((granted / modules.length) * 100) : 0;
      out[r.code] = { grantedModules: granted, pct, mCount, wCount, vCount };
    }
    return out;
  }, [roles, modules, matrix]);

  const toggleFlag = (modCode: string, flag: string) => {
    if (!can("IAM", "manage")) return;
    setDirty(true);
    setSavedNotice("");
    setMatrix((prev) => {
      const roleObj = { ...(prev[selectedRole] || {}) };
      const modObj = { ...(roleObj[modCode] || {}) };
      modObj[flag] = !modObj[flag];
      roleObj[modCode] = modObj;
      return { ...prev, [selectedRole]: roleObj };
    });
  };

  const applyRowPreset = (modCode: string, preset: "none" | "view" | "edit" | "full") => {
    if (!can("IAM", "manage")) return;
    setDirty(true);
    setSavedNotice("");
    setMatrix((prev) => {
      const roleObj = { ...(prev[selectedRole] || {}) };
      const nextFlags: Record<string, boolean> = {};
      for (const f of flags) {
        if (preset === "none") nextFlags[f] = false;
        else if (preset === "view") nextFlags[f] = f === "view" || f === "export";
        else if (preset === "edit") nextFlags[f] = ["view", "create", "update"].includes(f);
        else nextFlags[f] = true;
      }
      roleObj[modCode] = nextFlags;
      return { ...prev, [selectedRole]: roleObj };
    });
  };

  const saveRolePermissions = async () => {
    setSaving(true);
    try {
      await apiFetch(`/settings/rbac/${selectedRole}`, {
        method: "PUT",
        body: JSON.stringify({ permissions: matrix[selectedRole] || {} }),
      });
      setDirty(false);
      setSavedNotice(tr("RBAC permissions saved and recorded in immutable Audit Trail"));
      await refreshProfile();
    } catch {
      // ignore
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* 3-View Mode Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-xl border border-border bg-card p-1">
          <button
            type="button"
            onClick={() => setView("matrix")}
            className={`khmer-safe inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold ${
              view === "matrix" ? "bg-primary text-primary-fg" : "text-muted-fg"
            }`}
          >
            <Grid className="h-3.5 w-3.5" />
            {tr("Cross-Role Matrix")}
          </button>
          <button
            type="button"
            onClick={() => setView("editor")}
            className={`khmer-safe inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold ${
              view === "editor" ? "bg-primary text-primary-fg" : "text-muted-fg"
            }`}
          >
            <Shield className="h-3.5 w-3.5" />
            {tr("Inline Role Editor")}
          </button>
          <button
            type="button"
            onClick={() => setView("directory")}
            className={`khmer-safe inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold ${
              view === "directory" ? "bg-primary text-primary-fg" : "text-muted-fg"
            }`}
          >
            <Users className="h-3.5 w-3.5" />
            {tr("Role Directory")}
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          <Badge tone="primary">M = Manage</Badge>
          <Badge tone="warning">A = Approve/Void</Badge>
          <Badge tone="success">W = Create/Update</Badge>
          <Badge tone="info">V = View Only</Badge>
        </div>
      </div>

      {savedNotice && (
        <div className="khmer-safe flex items-center gap-2 rounded-xl border border-success/25 bg-success-soft px-4 py-2.5 text-xs font-semibold text-success">
          <Check className="h-4 w-4" />
          <span>{savedNotice}</span>
        </div>
      )}

      {/* VIEW 1: Cross-Role Matrix Grid */}
      {view === "matrix" && (
        <Section
          title="Cross-Role Capability Matrix (15 SRS Modules × 12 Roles)"
          description="Click any cell to open that role directly in the Inline Role Editor"
          flush
        >
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-border bg-muted/50">
                  <th className="khmer-safe sticky left-0 z-10 bg-card px-4 py-3 font-bold text-foreground">
                    {tr("SRS Module")}
                  </th>
                  {roles.map((r) => (
                    <th key={r.code} className="px-2.5 py-3 text-center font-mono font-bold text-foreground">
                      <Tooltip text={r.name}>
                        <span>{r.code}</span>
                      </Tooltip>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {modulesByDomain.map(([domainName, domMods]) => (
                  <React.Fragment key={domainName}>
                    <tr className="bg-muted/30">
                      <td
                        colSpan={roles.length + 1}
                        className="khmer-safe px-4 py-1.5 text-[11px] font-bold uppercase tracking-wider text-muted-fg"
                      >
                        {tr(domainName)}
                      </td>
                    </tr>
                    {domMods.map((mod) => (
                      <tr key={mod.code} className="hover:bg-card-hover">
                        <td className="sticky left-0 z-10 border-r border-border bg-card px-4 py-2.5">
                          <div className="flex items-center gap-2">
                            <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-[10px] font-bold text-muted-fg">
                              {mod.srs_id}
                            </span>
                            <span className="khmer-safe font-semibold text-foreground">{tr(mod.name)}</span>
                          </div>
                        </td>
                        {roles.map((r) => {
                          const cell = summarizeTier(matrix[r.code]?.[mod.code]);
                          return (
                            <td key={r.code} className="px-2 py-2 text-center">
                              <Tooltip
                                text={
                                  cell.activeList.length
                                    ? `${r.code} · ${mod.code}: ${cell.activeList.join(", ")}`
                                    : `${r.code} · ${mod.code}: No access`
                                }
                              >
                                <button
                                  type="button"
                                  onClick={() => {
                                    setSelectedRole(r.code);
                                    setView("editor");
                                  }}
                                  className={`inline-flex h-7 w-8 items-center justify-center rounded-lg border text-xs transition-transform hover:scale-105 ${cell.tone}`}
                                >
                                  {cell.tier}
                                </button>
                              </Tooltip>
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </React.Fragment>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      {/* VIEW 2: Inline 2-Pane Role Editor */}
      {view === "editor" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-2 lg:col-span-4">
            {roles.map((r) => {
              const cov = roleCoverage[r.code] || { pct: 0, grantedModules: 0 };
              const active = r.code === selectedRole;
              return (
                <button
                  key={r.code}
                  type="button"
                  onClick={() => {
                    setSelectedRole(r.code);
                    setDirty(false);
                  }}
                  className={`w-full rounded-xl border p-3.5 text-left transition-all ${
                    active ? "border-primary bg-accent/60 shadow-xs" : "border-border bg-card hover:bg-card-hover"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs font-bold text-primary">{r.code}</span>
                    <span className="text-[11px] font-semibold text-muted-fg tabular-nums">
                      {cov.grantedModules}/{modules.length} ({cov.pct}%)
                    </span>
                  </div>
                  <p className="khmer-safe mt-0.5 text-xs font-bold text-foreground">{tr(r.name)}</p>
                  <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-muted">
                    <div style={{ width: `${cov.pct}%` }} className="h-full rounded-full bg-primary" />
                  </div>
                </button>
              );
            })}
          </div>

          <div className="lg:col-span-8">
            <Section
              title={`Editing Role: ${selectedRole}`}
              description="Toggle 8 capability flags (V, C, U, D, A, X, E, M) or apply row presets"
              flush
              actions={
                <div className="flex items-center gap-2">
                  {dirty && <Badge tone="warning">Unsaved Changes</Badge>}
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={!dirty || saving || !can("IAM", "manage")}
                    onClick={saveRolePermissions}
                  >
                    <Save className="h-3.5 w-3.5" />
                    {saving ? tr("Saving...") : tr("Save Matrix")}
                  </Button>
                </div>
              }
            >
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-border bg-muted/50">
                      <th className="khmer-safe px-4 py-2.5 font-bold">{tr("Module")}</th>
                      {flags.map((f) => (
                        <th key={f} className="px-2 py-2.5 text-center font-mono uppercase">
                          {FLAG_SHORT[f] || f[0].toUpperCase()}
                        </th>
                      ))}
                      <th className="khmer-safe px-3 py-2.5 text-right">{tr("Quick Presets")}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {modules.map((mod) => {
                      const mFlags = matrix[selectedRole]?.[mod.code] || {};
                      return (
                        <tr key={mod.code} className="hover:bg-card-hover">
                          <td className="khmer-safe px-4 py-2.5 font-semibold text-foreground">
                            <span className="mr-1.5 font-mono text-[11px] text-primary">{mod.srs_id}</span>
                            {tr(mod.name)}
                          </td>
                          {flags.map((f) => {
                            const on = Boolean(mFlags[f]);
                            return (
                              <td key={f} className="px-1.5 py-2 text-center">
                                <button
                                  type="button"
                                  onClick={() => toggleFlag(mod.code, f)}
                                  className={`inline-flex h-6 w-6 items-center justify-center rounded-md border font-mono text-[11px] font-bold transition-colors ${
                                    on
                                      ? "border-primary bg-primary text-primary-fg"
                                      : "border-border bg-muted/40 text-muted-fg hover:border-primary/40"
                                  }`}
                                >
                                  {FLAG_SHORT[f]}
                                </button>
                              </td>
                            );
                          })}
                          <td className="px-3 py-2 text-right">
                            <div className="inline-flex gap-1">
                              {(["none", "view", "edit", "full"] as const).map((preset) => (
                                <button
                                  key={preset}
                                  type="button"
                                  onClick={() => applyRowPreset(mod.code, preset)}
                                  className="khmer-safe rounded border border-border bg-card px-1.5 py-0.5 text-[10px] font-semibold capitalize text-muted-fg hover:border-primary hover:text-primary"
                                >
                                  {tr(preset)}
                                </button>
                              ))}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </Section>
          </div>
        </div>
      )}

      {/* VIEW 3: Role Directory */}
      {view === "directory" && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {roles.map((r) => {
            const cov = roleCoverage[r.code] || { pct: 0, grantedModules: 0, mCount: 0, wCount: 0, vCount: 0 };
            return (
              <div key={r.code} className="rounded-2xl border border-border bg-card p-5 shadow-xs">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <Badge tone="primary">{r.code}</Badge>
                      {r.mfa_required && <Badge tone="warning">2FA Required</Badge>}
                    </div>
                    <h3 className="khmer-safe mt-2 text-sm font-bold text-foreground">{tr(r.name)}</h3>
                  </div>
                  <span className="text-xs font-semibold text-muted-fg tabular-nums">
                    {r.staff_count || 0} {tr("Staff")}
                  </span>
                </div>
                <p className="khmer-safe mt-1.5 text-xs text-muted-fg">{tr(r.description)}</p>
                <div className="mt-4 space-y-1.5">
                  <div className="flex justify-between text-xs">
                    <span className="khmer-safe text-muted-fg">{tr("Module Coverage")}</span>
                    <span className="font-bold tabular-nums">
                      {cov.grantedModules} / {modules.length} ({cov.pct}%)
                    </span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
                    <div style={{ width: `${cov.pct}%` }} className="h-full rounded-full bg-primary" />
                  </div>
                </div>
                <div className="mt-3 flex flex-wrap gap-1.5 pt-2 border-t border-border">
                  <Badge tone="primary">{`${cov.mCount} Manage`}</Badge>
                  <Badge tone="success">{`${cov.wCount} Write`}</Badge>
                  <Badge tone="info">{`${cov.vCount} View`}</Badge>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
