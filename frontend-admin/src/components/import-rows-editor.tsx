"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { ArrowRight, Download, Plus, Trash2, Upload, X } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { Button, FieldLabel, Input, Select } from "@/components/ui";
import { fetchAll, fetchDeskReference } from "@/lib/api";

type Row = Record<string, any>;

// Lists inside one spreadsheet cell are separated by "|"
const COLUMNS: Record<string, { name: string; list?: boolean }[]> = {
  routes: [
    { name: "route_code" },
    { name: "display_name" },
    { name: "revision" },
    { name: "stops", list: true },
    { name: "distances_km", list: true },
  ],
  fleet: [{ name: "fleet_no" }, { name: "registration" }, { name: "layout_code" }, { name: "capacity" }],
  timetable: [
    { name: "service_code" },
    { name: "service_date" },
    { name: "route_code" },
    { name: "fleet_no" },
    { name: "times", list: true },
  ],
};
const EXAMPLES: Record<string, string> = {
  routes: "PP09,Phnom Penh to Siem Reap,1,PP|SR,315",
  fleet: "V20,PP-3A-2099,COACH-40,40",
  timetable: "T09,2027-01-15,PP01,V17,2027-01-15T08:00|2027-01-15T11:00|2027-01-15T14:00",
};
const EDITABLE_ROWS = 20;

const emptyRow = (kind: string): Row =>
  kind === "routes"
    ? { route_code: "", display_name: "", revision: 1, stops: [], distances_km: [] }
    : kind === "fleet"
      ? { fleet_no: "", registration: "", layout_code: "", capacity: "" }
      : { service_code: "", service_date: "", route_code: "", fleet_no: "", times: [] };

/** Comma-separated text with "quoted, cells" → rows of cells. */
function parseCsv(text: string): string[][] {
  const rows: string[][] = [[]];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"' && text[i + 1] === '"') {
        cell += '"';
        i += 1;
      } else if (ch === '"') quoted = false;
      else cell += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ",") {
      rows[rows.length - 1].push(cell.trim());
      cell = "";
    } else if (ch === "\n") {
      rows[rows.length - 1].push(cell.trim());
      cell = "";
      rows.push([]);
    } else if (ch !== "\r") cell += ch;
  }
  rows[rows.length - 1].push(cell.trim());
  return rows.filter((r) => r.some(Boolean));
}

/** Build an import by picking stops, coaches and times, or load a spreadsheet saved as CSV. */
export function ImportRowsEditor({
  kind,
  rows,
  onChange,
}: {
  kind: string;
  rows: Row[];
  onChange: (rows: Row[]) => void;
}) {
  const { tr } = useAuth();
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [problem, setProblem] = useState("");
  const [reference, setReference] = useState<{ stations: any[]; routes: any[]; stop_calls: any[] }>({
    stations: [],
    routes: [],
    stop_calls: [],
  });
  const [layouts, setLayouts] = useState<any[]>([]);
  const [vehicles, setVehicles] = useState<any[]>([]);

  useEffect(() => {
    fetchDeskReference().then(setReference).catch(() => undefined);
    fetchAll("/layouts").then(setLayouts).catch(() => undefined);
    fetchAll("/vehicles").then(setVehicles).catch(() => undefined);
  }, []);

  const stationByCode = useMemo(
    () => Object.fromEntries(reference.stations.map((s) => [s.code, s.display_name])),
    [reference.stations]
  );
  const stationById = useMemo(
    () => Object.fromEntries(reference.stations.map((s) => [s.id, s.display_name])),
    [reference.stations]
  );
  const stopsOfRoute = (code: string): string[] => {
    // The import uses the newest published revision of a route
    const route = reference.routes
      .filter((r) => r.route_code === code && r.active)
      .sort((a, b) => b.revision - a.revision)[0];
    return route
      ? reference.stop_calls
          .filter((c) => c.route_id === route.id)
          .sort((a, b) => a.ordinal - b.ordinal)
          .map((c) => stationById[c.station_id] || `#${c.ordinal}`)
      : [];
  };

  const stationOptions = reference.stations
    .filter((s) => !s.retired)
    .map((s) => ({ value: s.code, label: `${s.display_name} (${s.code})` }));
  const routeOptions = Array.from(
    new Map(
      reference.routes
        .filter((r) => r.active)
        .map((r) => [r.route_code, { value: r.route_code, label: `${r.route_code} · ${r.display_name || ""}` }])
    ).values()
  );
  const layoutOptions = layouts
    .filter((l) => l.published)
    .map((l) => ({ value: l.layout_code, label: `${l.layout_code} · ${l.display_name || ""}` }));
  const vehicleOptions = vehicles
    .filter((v) => v.available)
    .map((v) => ({ value: v.fleet_no, label: `${v.fleet_no} · ${v.registration}` }));

  const patch = (index: number, change: Row) =>
    onChange(rows.map((r, i) => (i === index ? { ...r, ...change } : r)));

  const loadFile = async (file: File) => {
    setProblem("");
    const [header, ...body] = parseCsv((await file.text()).replace(/^\uFEFF/, ""));
    const names = (header || []).map((h) => h.toLowerCase().replace(/\s+/g, "_"));
    const missing = COLUMNS[kind].filter((c) => c.name !== "display_name" && c.name !== "revision" && !names.includes(c.name));
    if (missing.length || body.length === 0) {
      setProblem(
        missing.length
          ? `${tr("The file is missing these columns")}: ${missing.map((c) => c.name).join(", ")}`
          : tr("The file has no rows")
      );
      return;
    }
    onChange(
      body.map((cells) => {
        const row: Row = {};
        for (const c of COLUMNS[kind]) {
          const cell = cells[names.indexOf(c.name)] || "";
          if (cell) row[c.name] = c.list ? cell.split("|").map((x) => x.trim()) : cell;
        }
        return row;
      })
    );
  };

  const downloadTemplate = () => {
    const csv = `\uFEFF${COLUMNS[kind].map((c) => c.name).join(",")}\r\n${EXAMPLES[kind]}\r\n`;
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `${kind}-import.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <input
          ref={fileRef}
          type="file"
          accept=".csv,text/csv"
          className="hidden"
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) loadFile(file);
          }}
        />
        <Button variant="secondary" size="sm" onClick={() => fileRef.current?.click()}>
          <Upload className="h-3.5 w-3.5" />
          {tr("Upload spreadsheet (CSV)")}
        </Button>
        <Button variant="outline" size="sm" onClick={downloadTemplate}>
          <Download className="h-3.5 w-3.5" />
          {tr("Download template")}
        </Button>
      </div>
      {problem && <p className="khmer-safe text-xs font-medium text-danger">{problem}</p>}

      {rows.length > EDITABLE_ROWS && (
        <p className="khmer-safe text-xs text-muted-fg">
          {`${rows.length} ${tr("rows loaded. Only the first rows are shown here; all of them will be imported.")}`}
        </p>
      )}
      {rows.slice(0, EDITABLE_ROWS).map((row, i) => (
        <div key={i} className="space-y-3 rounded-xl border border-border p-4">
          <div className="flex items-center justify-between">
            <span className="khmer-safe text-xs font-bold text-foreground">{`${tr("Row")} ${i + 1}`}</span>
            <button
              type="button"
              aria-label={tr("Remove row")}
              onClick={() => onChange(rows.filter((_, x) => x !== i))}
              className="rounded-md p-1.5 text-muted-fg hover:bg-danger-soft hover:text-danger"
            >
              <Trash2 className="h-4 w-4" />
            </button>
          </div>

          {kind === "routes" && (
            <>
              <div className="grid gap-3 sm:grid-cols-2">
                <TextField label="Route Code" value={row.route_code} placeholder="PP09" onChange={(v) => patch(i, { route_code: v })} />
                <TextField label="Route Name" value={row.display_name} placeholder="Phnom Penh → Siem Reap" onChange={(v) => patch(i, { display_name: v })} />
              </div>
              <div>
                <FieldLabel required>Stops in order</FieldLabel>
                <div className="flex flex-wrap items-center gap-2">
                  {(row.stops || []).map((code: string, s: number) => (
                    <React.Fragment key={`${code}-${s}`}>
                      {s > 0 && (
                        <span className="inline-flex items-center gap-1.5">
                          <ArrowRight className="h-3.5 w-3.5 text-muted-fg" />
                          <Input
                            type="number"
                            min={1}
                            step="any"
                            aria-label={tr("Distance (km)")}
                            value={row.distances_km?.[s - 1] ?? ""}
                            onChange={(e) => {
                              const km = [...(row.distances_km || [])];
                              km[s - 1] = e.target.value;
                              patch(i, { distances_km: km });
                            }}
                            className="!w-20 text-center"
                          />
                          <span className="text-xs text-muted-fg">km</span>
                          <ArrowRight className="h-3.5 w-3.5 text-muted-fg" />
                        </span>
                      )}
                      <span className="khmer-safe inline-flex items-center gap-1 rounded-lg bg-accent px-2.5 py-1.5 text-xs font-semibold text-primary">
                        {stationByCode[code] || code}
                        <button
                          type="button"
                          aria-label={tr("Remove stop")}
                          onClick={() =>
                            patch(i, {
                              stops: row.stops.filter((_: string, x: number) => x !== s),
                              distances_km: (row.distances_km || []).filter((_: any, x: number) => x !== Math.max(s - 1, 0)),
                            })
                          }
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </span>
                    </React.Fragment>
                  ))}
                  <Select
                    compact
                    className="w-52"
                    value=""
                    placeholder="Add stop..."
                    options={stationOptions}
                    onChange={(code) =>
                      patch(i, {
                        stops: [...(row.stops || []), code],
                        distances_km: (row.stops || []).length ? [...(row.distances_km || []), ""] : [],
                      })
                    }
                  />
                </div>
              </div>
            </>
          )}

          {kind === "fleet" && (
            <div className="grid gap-3 sm:grid-cols-2">
              <TextField label="Fleet No" value={row.fleet_no} placeholder="V20" onChange={(v) => patch(i, { fleet_no: v })} />
              <TextField label="Registration" value={row.registration} placeholder="PP-3A-2099" onChange={(v) => patch(i, { registration: v })} />
              <div>
                <FieldLabel required>Layout</FieldLabel>
                <Select value={row.layout_code || ""} options={layoutOptions} onChange={(v) => patch(i, { layout_code: v })} />
              </div>
              <TextField label="Capacity" type="number" value={row.capacity} placeholder="40" onChange={(v) => patch(i, { capacity: v })} />
            </div>
          )}

          {kind === "timetable" && (
            <>
              <div className="grid gap-3 sm:grid-cols-2">
                <TextField label="Service Code" value={row.service_code} placeholder="T05" onChange={(v) => patch(i, { service_code: v })} />
                <TextField label="Service Date" type="date" value={row.service_date} onChange={(v) => patch(i, { service_date: v })} />
                <div>
                  <FieldLabel required>Route</FieldLabel>
                  <Select value={row.route_code || ""} options={routeOptions} onChange={(v) => patch(i, { route_code: v, times: [] })} />
                </div>
                <div>
                  <FieldLabel required>Vehicle</FieldLabel>
                  <Select value={row.fleet_no || ""} options={vehicleOptions} onChange={(v) => patch(i, { fleet_no: v })} />
                </div>
              </div>
              {stopsOfRoute(row.route_code).map((stop, s, all) => (
                <div key={s} className="grid items-center gap-2 sm:grid-cols-2">
                  <span className="khmer-safe text-xs font-medium text-foreground">{`${s + 1}. ${stop}`}</span>
                  <Input
                    type="datetime-local"
                    aria-label={stop}
                    // Read by the server as local time at this stop
                    value={row.times?.[s] || ""}
                    onChange={(e) => patch(i, { times: all.map((_, x) => (x === s ? e.target.value : row.times?.[x] || "")) })}
                  />
                </div>
              ))}
            </>
          )}
        </div>
      ))}

      {rows.length < EDITABLE_ROWS && (
        <Button variant="outline" size="sm" onClick={() => onChange([...rows, emptyRow(kind)])}>
          <Plus className="h-3.5 w-3.5" />
          {tr("Add row")}
        </Button>
      )}
    </div>
  );
}

function TextField({
  label,
  value,
  onChange,
  placeholder,
  type = "text",
}: {
  label: string;
  value: any;
  onChange: (v: string) => void;
  placeholder?: string;
  type?: string;
}) {
  return (
    <div>
      <FieldLabel required={label !== "Route Name"}>{label}</FieldLabel>
      <Input type={type} value={value ?? ""} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} />
    </div>
  );
}
