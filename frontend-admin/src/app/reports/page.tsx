"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  BookOpenCheck,
  CheckCircle2,
  Download,
  FileBarChart2,
  FileSpreadsheet,
  Play,
  Search,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { TableRowsSkeleton } from "@/components/skeletons";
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
  Th,
} from "@/components/ui";
import { apiFetch, downloadFile, formatMoney } from "@/lib/api";

export default function ReportsWorkspacePage() {
  const { stations, tr } = useAuth();

  const [mode, setMode] = useState<"explorer" | "journal">("explorer");
  const [catalog, setCatalog] = useState<any[]>([]);
  const [selectedDomain, setSelectedDomain] = useState("ALL");
  const [searchTerm, setSearchTerm] = useState("");
  const [selectedCode, setSelectedCode] = useState("RPT-01");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [stationId, setStationId] = useState("");
  const [reportResult, setReportResult] = useState<any | null>(null);
  const [running, setRunning] = useState(false);

  const [journalData, setJournalData] = useState<any | null>(null);

  useEffect(() => {
    apiFetch("/reports/catalog")
      .then((res) => setCatalog(res.items || []))
      .catch(() => {});
    apiFetch("/reports/journal")
      .then((res) => setJournalData(res))
      .catch(() => {});
  }, []);

  const runSelectedReport = async (codeOverride?: string) => {
    const code = codeOverride || selectedCode;
    setRunning(true);
    try {
      const filters: Record<string, string> = {};
      if (dateFrom) filters.date_from = dateFrom;
      if (dateTo) filters.date_to = dateTo;
      if (stationId) filters.station_id = stationId;
      const res = await apiFetch("/reports/execute", {
        method: "POST",
        body: JSON.stringify({ report_code: code, filters }),
      });
      setReportResult(res);
    } catch {
      setReportResult(null);
    } finally {
      setRunning(false);
    }
  };

  useEffect(() => {
    if (mode === "explorer") {
      runSelectedReport(selectedCode);
    } else {
      apiFetch("/reports/journal")
        .then((res) => setJournalData(res))
        .catch(() => {});
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedCode, mode]);

  const domains = useMemo(() => {
    const set = new Set<string>();
    for (const r of catalog) set.add(r.domain);
    return ["ALL", ...Array.from(set)];
  }, [catalog]);

  const filteredCatalog = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    return catalog.filter((r) => {
      if (selectedDomain !== "ALL" && r.domain !== selectedDomain) return false;
      if (!q) return true;
      return (
        r.code.toLowerCase().includes(q) ||
        r.title.toLowerCase().includes(q) ||
        tr(r.title).toLowerCase().includes(q) ||
        r.domain.toLowerCase().includes(q)
      );
    });
  }, [catalog, selectedDomain, searchTerm, tr]);

  const handleExport = async (fmt: "pdf" | "xlsx") => {
    const qs = new URLSearchParams({ format: fmt });
    if (dateFrom) qs.set("date_from", dateFrom);
    if (dateTo) qs.set("date_to", dateTo);
    if (stationId) qs.set("station_id", stationId);
    await downloadFile(`/reports/export/${selectedCode}?${qs.toString()}`, `${selectedCode}.${fmt}`);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<FileBarChart2 className="h-5 w-5" />}
        title="Enterprise Reports & Double-Entry Journal"
        subtitle="Operational intelligence, financial reconciliation exports (PDF & Excel), and double-entry accounting ledger"
        action={
          <div className="inline-flex rounded-xl border border-border bg-card p-1">
            <button
              type="button"
              onClick={() => setMode("explorer")}
              className={`khmer-safe inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold ${
                mode === "explorer" ? "bg-primary text-primary-fg shadow-xs" : "text-muted-fg"
              }`}
            >
              <FileBarChart2 className="h-3.5 w-3.5" />
              {tr("Report Explorer (15)")}
            </button>
            <button
              type="button"
              onClick={() => setMode("journal")}
              className={`khmer-safe inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold ${
                mode === "journal" ? "bg-primary text-primary-fg shadow-xs" : "text-muted-fg"
              }`}
            >
              <BookOpenCheck className="h-3.5 w-3.5" />
              {tr("Double-Entry Journal")}
            </button>
          </div>
        }
      />

      {mode === "explorer" ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left Report Catalog Explorer */}
          <div className="space-y-4 lg:col-span-4">
            <Section title="Report Catalogue" description="Operational, occupancy, boarding, and financial reports">
              <div className="space-y-3">
                <div className="relative">
                  <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-muted-fg" />
                  <Input
                    value={searchTerm}
                    onChange={(e) => setSearchTerm(e.target.value)}
                    placeholder="Filter reports..."
                    className="pl-8 text-xs"
                  />
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {domains.map((dom) => (
                    <button
                      key={dom}
                      type="button"
                      onClick={() => setSelectedDomain(dom)}
                      className={`khmer-safe rounded-full border px-2.5 py-1 text-[11px] font-semibold transition-colors ${
                        selectedDomain === dom
                          ? "border-primary bg-accent text-primary"
                          : "border-border bg-card text-muted-fg hover:bg-card-hover"
                      }`}
                    >
                      {dom === "ALL" ? tr("All Domains") : tr(dom)}
                    </button>
                  ))}
                </div>
                <div className="max-h-[480px] space-y-1.5 overflow-y-auto pr-1">
                  {filteredCatalog.map((rpt) => {
                    const active = rpt.code === selectedCode;
                    return (
                      <button
                        key={rpt.code}
                        type="button"
                        onClick={() => setSelectedCode(rpt.code)}
                        className={`flex w-full items-start justify-between gap-2 rounded-xl border p-3 text-left transition-all ${
                          active
                            ? "border-primary bg-accent/60 shadow-xs"
                            : "border-border bg-card hover:bg-card-hover"
                        }`}
                      >
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="khmer-safe text-xs font-bold text-foreground">
                              {tr(rpt.title)}
                            </span>
                          </div>
                          <p className="khmer-safe mt-1 text-[11px] text-muted-fg">{tr(rpt.domain)}</p>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            </Section>
          </div>

          {/* Right Parameters & Output Table */}
          <div className="space-y-6 lg:col-span-8">
            <Section
              title={reportResult ? tr(reportResult.title) : tr("Report Preview")}
              description="Scoped by operator and station with reproducible cutoff timestamps"
              actions={
                <>
                  <Button variant="outline" size="sm" onClick={() => handleExport("pdf")}>
                    <Download className="h-3.5 w-3.5" />
                    {tr("Export A4 PDF")}
                  </Button>
                  <Button variant="secondary" size="sm" onClick={() => handleExport("xlsx")}>
                    <FileSpreadsheet className="h-3.5 w-3.5" />
                    {tr("Export Excel (.xlsx)")}
                  </Button>
                  <Button variant="primary" size="sm" disabled={running} onClick={() => runSelectedReport()}>
                    <Play className="h-3.5 w-3.5" />
                    {running ? tr("Running...") : tr("Run Report")}
                  </Button>
                </>
              }
            >
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div>
                  <FieldLabel>Service Date From</FieldLabel>
                  <Input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
                </div>
                <div>
                  <FieldLabel>Service Date To</FieldLabel>
                  <Input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
                </div>
                <div>
                  <FieldLabel>Station Scope</FieldLabel>
                  <Select
                    value={stationId}
                    onChange={setStationId}
                    options={[
                      { value: "", label: "All Authorized Stations" },
                      ...stations.map((s) => ({ value: s.id, label: `${s.code} — ${s.display_name}` })),
                    ]}
                  />
                </div>
              </div>

              {reportResult && (
                <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-muted/30 px-4 py-2.5 text-xs text-muted-fg">
                  <span className="khmer-safe">
                    {tr("Recorded Cutoff")}:{" "}
                    <strong className="font-mono text-foreground tabular-nums">
                      {new Date(reportResult.cutoff_at).toLocaleString()}
                    </strong>
                  </span>
                  <Badge tone="info">{`${reportResult.row_count} ${tr("Rows")}`}</Badge>
                </div>
              )}
            </Section>

            <Section title="Report Output" flush>
              {running ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <tbody>
                      <TableRowsSkeleton columns={Math.max((reportResult?.columns || []).length, 5)} rows={7} />
                    </tbody>
                  </table>
                </div>
              ) : !reportResult || (reportResult.rows || []).length === 0 ? (
                <TableEmpty message="No rows returned for the selected parameters and cutoff." />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr>
                        {(reportResult.columns || []).map((col: string) => (
                          <Th key={col}>{col.replace(/_/g, " ")}</Th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {reportResult.rows.map((row: any, rIdx: number) => (
                        <tr key={rIdx} className="hover:bg-card-hover">
                          {(reportResult.columns || []).map((col: string) => (
                            <td key={col} className="khmer-safe px-4 py-2.5 font-medium text-foreground tabular-nums">
                              {String(row[col] ?? "—")}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Section>
          </div>
        </div>
      ) : (
        /* Double-Entry Journal & Live Trial Balance Mode */
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <StatCard
              label="Total Debits (USD)"
              value={formatMoney(journalData?.total_debit_usd || 0, "USD")}
              subvalue="Asset Clearing & Reversals"
              accent="primary"
            />
            <StatCard
              label="Total Credits (USD)"
              value={formatMoney(journalData?.total_credit_usd || 0, "USD")}
              subvalue="Passenger Advances & Unapplied Receipts"
              accent="info"
            />
            <StatCard
              label="Trial Balance Equality"
              value={journalData?.balanced !== false ? tr("BALANCED") : tr("VARIANCE")}
              subvalue="Total Debits match Total Credits across all postings"
              icon={<CheckCircle2 className="h-5 w-5" />}
              accent={journalData?.balanced !== false ? "success" : "danger"}
            />
          </div>

          <Section
            title="Account Trial Balance Summary"
            description="Clearing, advance liability, refund payable, and transport revenue accounts"
            flush
            actions={
              <Badge tone={journalData?.balanced !== false ? "success" : "danger"} dot>
                {journalData?.balanced !== false ? "BALANCED" : "UNBALANCED"}
              </Badge>
            }
          >
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr>
                    <Th>Account Code</Th>
                    <Th>Account Title</Th>
                    <Th align="right">Total Debit</Th>
                    <Th align="right">Total Credit</Th>
                    <Th align="right">Net Balance</Th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {(journalData?.trial_balance || []).map((tb: any) => (
                    <tr key={tb.account_code} className="hover:bg-card-hover">
                      <td className="px-4 py-3 font-mono text-xs font-bold text-primary">{tb.account_code}</td>
                      <td className="khmer-safe px-4 py-3 text-xs font-semibold text-foreground">{tr(tb.account_name)}</td>
                      <td className="px-4 py-3 text-right text-xs font-semibold tabular-nums">
                        {formatMoney(tb.debit, "USD")}
                      </td>
                      <td className="px-4 py-3 text-right text-xs font-semibold tabular-nums">
                        {formatMoney(tb.credit, "USD")}
                      </td>
                      <td className="px-4 py-3 text-right text-xs font-bold tabular-nums">
                        {formatMoney(tb.net, "USD")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Section>

          <Section
            title="Double-Entry Journal Postings"
            description="Idempotent event references prevent duplicate journal postings"
            flush
          >
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr>
                    <Th>Event Reference</Th>
                    <Th>Account</Th>
                    <Th>Description</Th>
                    <Th align="right">Debit</Th>
                    <Th align="right">Credit</Th>
                    <Th>Currency</Th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {(journalData?.entries || []).length === 0 ? (
                    <tr>
                      <td colSpan={6}>
                        <TableEmpty message="No journal postings recorded yet" />
                      </td>
                    </tr>
                  ) : (
                    journalData.entries.map((je: any) => (
                      <tr key={je.id} className="hover:bg-card-hover">
                        <td className="px-4 py-2.5 font-mono font-semibold text-primary">{je.event_ref}</td>
                        <td className="px-4 py-2.5 font-semibold">
                          {je.account_code} · {je.account_name}
                        </td>
                        <td className="khmer-safe px-4 py-2.5 text-muted-fg">{je.description || "—"}</td>
                        <td className="px-4 py-2.5 text-right font-semibold tabular-nums">
                          {formatMoney(je.debit, je.currency)}
                        </td>
                        <td className="px-4 py-2.5 text-right font-semibold tabular-nums">
                          {formatMoney(je.credit, je.currency)}
                        </td>
                        <td className="px-4 py-2.5 font-mono">{je.currency}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </Section>
        </div>
      )}
    </div>
  );
}
