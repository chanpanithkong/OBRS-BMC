"use client";

import React, { useEffect, useState } from "react";
import { Bus, Undo2 } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { Button, FieldLabel, Modal, Select, TableEmpty } from "@/components/ui";
import { apiFetch, formatMoney } from "@/lib/api";

/** One passenger without a bus: move them to another departure, or cancel and refund them in full. */
export function ReaccommodationDialog({
  caseId,
  onClose,
  onDone,
}: {
  caseId: string | null;
  onClose: () => void;
  onDone: (message: string) => void;
}) {
  const { locale, tr } = useAuth();
  const [data, setData] = useState<any | null>(null);
  const [tripId, setTripId] = useState("");
  const [seatId, setSeatId] = useState("");
  const [refunding, setRefunding] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    setData(null);
    setTripId("");
    setSeatId("");
    setRefunding(false);
    setErrorMsg("");
    if (!caseId) return;
    apiFetch(`/reaccommodations/${caseId}/departures`)
      .then(setData)
      .catch((err: any) => setErrorMsg(err?.message || "Failed to load records"));
  }, [caseId]);

  const trips: any[] = (data?.items || []).filter((d: any) => !d.is_current && d.seats.length > 0);
  const trip = trips.find((d) => d.trip_id === tripId);
  const station = (d: any, end: "from" | "to") =>
    locale === "km" && d[`${end}_station_km`] ? d[`${end}_station_km`] : tr(d[`${end}_station`]);

  const decide = async (body: Record<string, string>, message: string) => {
    setBusy(true);
    setErrorMsg("");
    try {
      await apiFetch(`/reaccommodations/${caseId}/accept`, { method: "POST", body: JSON.stringify(body) });
      onDone(tr(message));
    } catch (err: any) {
      setErrorMsg(err?.message || tr("That did not work. Try again."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={Boolean(caseId)}
      onClose={onClose}
      title="Help This Passenger"
      subtitle="Ask the passenger first, then choose"
      footer={
        refunding ? (
          <>
            <Button variant="outline" disabled={busy} onClick={() => setRefunding(false)}>
              {tr("Back")}
            </Button>
            <Button
              variant="danger"
              disabled={busy}
              onClick={() => decide({ decision: "decline" }, "Ticket cancelled. The full refund is waiting for approval.")}
            >
              {tr("Cancel Ticket & Refund")}
            </Button>
          </>
        ) : (
          <>
            <Button variant="outline" disabled={busy || !data} onClick={() => setRefunding(true)}>
              <Undo2 className="h-4 w-4" />
              {tr("Refund Instead")}
            </Button>
            <Button
              variant="primary"
              disabled={busy || !seatId}
              onClick={() =>
                decide(
                  { decision: "accept", trip_id: tripId, seat_id: seatId },
                  "Passenger moved. The new ticket is on its way to them."
                )
              }
            >
              <Bus className="h-4 w-4" />
              {busy ? tr("Saving...") : tr("Move to This Bus")}
            </Button>
          </>
        )
      }
    >
      <div className="space-y-4">
        {errorMsg && (
          <p role="alert" className="khmer-safe rounded-lg border border-danger/25 bg-danger-soft px-3 py-2 text-xs font-medium text-danger">
            {errorMsg}
          </p>
        )}
        {!data ? (
          !errorMsg && <p className="khmer-safe text-xs text-muted-fg">{tr("Loading...")}</p>
        ) : (
          <>
            <div className="rounded-xl border border-border bg-muted/20 p-3.5 text-xs text-muted-fg">
              <p className="khmer-safe text-sm font-bold text-foreground">{data.traveler_name}</p>
              <p className="mt-0.5">
                PNR <span className="font-mono font-bold text-primary">{data.pnr}</span>
                {data.contact ? ` · ${data.contact}` : ""}
              </p>
              <p className="khmer-safe mt-0.5">
                {tr("Old departure")}: {data.service_code} · {data.service_date} · {tr("Paid")}{" "}
                {formatMoney(data.fare, data.currency)}
              </p>
            </div>
            {refunding ? (
              <p className="khmer-safe text-sm text-foreground">
                {tr("The ticket is cancelled without a fee and the full price goes to the refund list. Continue?")}
              </p>
            ) : trips.length === 0 ? (
              <TableEmpty message="No other bus on this route has free seats." />
            ) : (
              <>
                <div>
                  <FieldLabel required>New Bus</FieldLabel>
                  <Select
                    value={tripId}
                    onChange={(v) => {
                      setTripId(v);
                      setSeatId("");
                    }}
                    options={trips.map((d) => ({
                      value: d.trip_id,
                      label: `${d.departure_date} ${d.departure_time} · ${d.service_code} · ${station(d, "from")} → ${station(d, "to")} · ${d.seats.length} ${tr("free seats")}`,
                    }))}
                  />
                </div>
                {trip && (
                  <div>
                    <FieldLabel required>New Seat</FieldLabel>
                    <Select
                      searchable
                      value={seatId}
                      onChange={setSeatId}
                      options={trip.seats.map((s: any) => ({ value: s.seat_id, label: `${s.seat_label} · ${s.seat_class}` }))}
                    />
                  </div>
                )}
                <p className="khmer-safe text-xs text-muted-fg">{tr("The passenger pays nothing extra for the new bus.")}</p>
              </>
            )}
          </>
        )}
      </div>
    </Modal>
  );
}
