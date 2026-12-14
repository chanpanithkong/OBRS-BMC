"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import QRCode from "qrcode";
import { ArrowLeft, Download, MapPin, QrCode, ShieldCheck } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { BoardingPassSkeleton } from "@/components/skeletons";
import { Badge, Button, PageHeader, Section, Select, statusToTone, TableEmpty } from "@/components/ui";
import { apiFetch, downloadFile } from "@/lib/api";

function MobileTicketContent() {
  const router = useRouter();
  const sp = useSearchParams();
  const { authenticated, locale, tr, trStatus } = useAuth();

  const [booking, setBooking] = useState<any | null>(null);
  const [selectedTicketId, setSelectedTicketId] = useState(sp.get("ticket_id") || "");
  const [qrDataUrl, setQrDataUrl] = useState<string>("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const load = async () => {
      setLoading(true);
      const pnr = sp.get("pnr");
      try {
        if (pnr && authenticated) {
          const res = await apiFetch("/bookings/retrieve", {
            method: "POST",
            body: JSON.stringify({ pnr }),
          });
          setBooking(res);
          const first = res.tickets?.find((t: any) => t.id === sp.get("ticket_id")) || res.tickets?.[0];
          if (first) setSelectedTicketId(first.id);
          return;
        }
        if (typeof window !== "undefined") {
          const cached = window.sessionStorage.getItem("obrs_last_booking");
          if (cached) {
            const parsed = JSON.parse(cached);
            setBooking(parsed);
            if (!selectedTicketId && parsed.tickets?.[0]) setSelectedTicketId(parsed.tickets[0].id);
            return;
          }
        }
        if (authenticated) {
          const list = await apiFetch("/bookings?page_size=5");
          if (list.items?.[0]) {
            const full = await apiFetch("/bookings/retrieve", {
              method: "POST",
              body: JSON.stringify({ pnr: list.items[0].pnr }),
            });
            setBooking(full);
            if (full.tickets?.[0]) setSelectedTicketId(full.tickets[0].id);
          }
        }
      } catch {
        // ignore
      } finally {
        setLoading(false);
      }
    };
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authenticated, sp]);

  const activeTicket =
    booking?.tickets?.find((t: any) => t.id === selectedTicketId) || booking?.tickets?.[0] || null;

  useEffect(() => {
    const cred = activeTicket?.snapshot?.opaque_credential;
    if (!cred) return;
    QRCode.toDataURL(cred, { width: 240, margin: 2 })
      .then((url) => setQrDataUrl(url))
      .catch(() => setQrDataUrl(""));
  }, [activeTicket]);

  const snap = activeTicket?.snapshot || {};
  const art = activeTicket?.artifacts?.[0];

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<QrCode className="h-5 w-5" />}
        title="Mobile Boarding Pass"
        subtitle="Present this digital QR boarding pass at the departure gate"
        action={
          <Button variant="outline" size="sm" onClick={() => router.push("/my-trips")}>
            <ArrowLeft className="h-3.5 w-3.5" />
            {tr("Manage Booking")}
          </Button>
        }
      />

      {loading ? (
        <BoardingPassSkeleton />
      ) : !activeTicket ? (
        <Section>
          <TableEmpty message="No active ticket loaded. Retrieve your booking PNR in Manage Booking first." />
          <div className="mt-4 flex justify-center">
            <Button onClick={() => router.push("/my-trips")}>{tr("Retrieve Booking")}</Button>
          </div>
        </Section>
      ) : (
        <div className="mx-auto max-w-lg space-y-4">
          {booking?.tickets?.length > 1 && (
            <div>
              <Select
                value={activeTicket.id}
                onChange={setSelectedTicketId}
                options={booking.tickets.map((t: any) => ({
                  value: t.id,
                  label: `${t.serial} · ${t.snapshot?.traveler_name} (${t.snapshot?.seat_label})`,
                }))}
              />
            </div>
          )}

          {/* Portable Boarding Pass Card */}
          <div className="overflow-hidden rounded-3xl border border-border bg-card shadow-xl">
            <div className="bg-primary px-6 py-5 text-primary-fg">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider opacity-90">
                  {snap.operator_name || "ICT BMC OBRS"}
                </span>
                <span className="rounded-full bg-white/20 px-2.5 py-0.5 font-mono text-xs font-bold">
                  Rev {activeTicket.revision}
                </span>
              </div>
              <div className="mt-3 flex items-baseline justify-between">
                <div>
                  <p className="text-3xl font-black tracking-tight">{snap.from_station_code}</p>
                  <p className="khmer-safe text-xs opacity-90">{snap.from_station_name}</p>
                </div>
                <span className="text-xl font-bold opacity-80">→</span>
                <div className="text-right">
                  <p className="text-3xl font-black tracking-tight">{snap.to_station_code}</p>
                  <p className="khmer-safe text-xs opacity-90">{snap.to_station_name}</p>
                </div>
              </div>
            </div>

            <div className="space-y-5 p-6">
              <div className="grid grid-cols-3 gap-3 rounded-2xl border border-border bg-muted/30 p-3.5 text-center">
                <div>
                  <p className="khmer-safe text-[10px] font-semibold uppercase text-muted-fg">{tr("PNR")}</p>
                  <p className="mt-0.5 font-mono text-sm font-black text-foreground">{snap.pnr}</p>
                </div>
                <div>
                  <p className="khmer-safe text-[10px] font-semibold uppercase text-muted-fg">{tr("Seat")}</p>
                  <p className="mt-0.5 font-mono text-lg font-black text-primary">{snap.seat_label}</p>
                </div>
                <div>
                  <p className="khmer-safe text-[10px] font-semibold uppercase text-muted-fg">{tr("Service")}</p>
                  <p className="mt-0.5 font-mono text-sm font-black text-foreground">{snap.service_code}</p>
                </div>
              </div>

              <div className="space-y-2 text-xs">
                <div className="flex justify-between">
                  <span className="khmer-safe text-muted-fg">{tr("Traveler")}</span>
                  <span className="khmer-safe font-bold text-foreground">{snap.traveler_name}</span>
                </div>
                <div className="flex justify-between">
                  <span className="khmer-safe text-muted-fg">{tr("Departure (Local)")}</span>
                  <span className="font-semibold text-foreground tabular-nums">{snap.departure_local}</span>
                </div>
                <div className="flex justify-between">
                  <span className="khmer-safe text-muted-fg">{tr("Arrival (Local)")}</span>
                  <span className="font-semibold text-foreground tabular-nums">{snap.arrival_local}</span>
                </div>
                <div className="flex items-start justify-between gap-4 pt-1">
                  <span className="khmer-safe shrink-0 text-muted-fg">{tr("Pickup Address")}</span>
                  <span className="khmer-safe inline-flex items-center gap-1 text-right font-medium text-foreground">
                    <MapPin className="h-3.5 w-3.5 shrink-0 text-primary" />
                    {snap.from_boarding_address}
                  </span>
                </div>
              </div>

              {/* Opaque Verifiable QR Credential */}
              <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-border bg-muted/20 p-5">
                {qrDataUrl && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={qrDataUrl}
                    alt="Opaque Boarding Pass QR"
                    className="h-48 w-48 rounded-xl border border-border bg-white p-2"
                  />
                )}
                <p className="mt-2 font-mono text-[11px] font-semibold text-muted-fg">{activeTicket.serial}</p>
                <div className="mt-2 flex items-center gap-2">
                  <Badge tone={statusToTone(activeTicket.status)} dot>
                    {trStatus(activeTicket.status)}
                  </Badge>
                  <span className="khmer-safe inline-flex items-center gap-1 text-[11px] text-success">
                    <ShieldCheck className="h-3.5 w-3.5" />
                    {tr("Zero PII in QR")}
                  </span>
                </div>
              </div>

              {art && (
                <Button
                  variant="outline"
                  className="w-full"
                  onClick={() =>
                    downloadFile(
                      `/artifacts/${art.id}/pdf?locale=${locale}`,
                      `${activeTicket.serial}_rev${activeTicket.revision}.pdf`
                    )
                  }
                >
                  <Download className="h-4 w-4" />
                  {tr("Download Printable A4 Boarding Pass PDF")}
                </Button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function MobileTicketPage() {
  return (
    <Suspense fallback={<BoardingPassSkeleton />}>
      <MobileTicketContent />
    </Suspense>
  );
}
