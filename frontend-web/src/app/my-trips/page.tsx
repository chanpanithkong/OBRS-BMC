"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertTriangle, Download, QrCode, Repeat, Search, Ticket, Undo2 } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { CheckoutWorkspaceSkeleton } from "@/components/skeletons";
import {
  Badge,
  Button,
  FieldLabel,
  Input,
  PageHeader,
  Section,
  statusToTone,
  TableEmpty,
} from "@/components/ui";
import { apiFetch, downloadFile, formatMoney } from "@/lib/api";
import { saveLastBooking } from "@/lib/booking-flow";

const REFUND_TEXT: Record<string, string> = {
  requested: "We received your refund request and are checking it.",
  approved: "Your refund is approved. We are sending it to your bank.",
  submitted: "Your refund is with the bank.",
  paid: "Your refund is paid.",
  rejected: "This refund was not approved. Contact us for help.",
  reconciliation: "We are checking this refund with the bank.",
};

function ManageBookingContent() {
  const router = useRouter();
  const sp = useSearchParams();
  const { authenticated, principalType, locale, tr, trStatus, applyAuthResponse } = useAuth();

  const [pnrInput, setPnrInput] = useState(sp.get("pnr") || "");
  const [contactInput, setContactInput] = useState("");
  // A visitor proves the booking is theirs with a code sent to its contact
  const [challenge, setChallenge] = useState<{ id: string; pnr: string; preview: string } | null>(null);
  const [code, setCode] = useState("");
  const [otherBooking, setOtherBooking] = useState(false);
  const [bookingList, setBookingList] = useState<any[]>([]);
  const [detail, setDetail] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const needsCode = !authenticated || otherBooking;

  useEffect(() => {
    if (authenticated) {
      apiFetch("/bookings?page_size=20")
        .then((res) => setBookingList(res.items || []))
        .catch(() => {});
    }
    const qPnr = sp.get("pnr");
    if (qPnr && authenticated) {
      retrieveByPnr(qPnr);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authenticated]);

  const openBooking = async (pnr: string) => {
    const res = await apiFetch("/bookings/retrieve", { method: "POST", body: JSON.stringify({ pnr }) });
    setDetail(res);
    saveLastBooking(res);
  };

  const retrieveByPnr = async (targetPnr: string, forceCode = needsCode) => {
    const pnr = targetPnr.trim().toUpperCase();
    setLoading(true);
    setErrorMsg("");
    try {
      if (!forceCode) {
        await openBooking(pnr);
        return;
      }
      // Complete scoped guest retrieval challenge first (FR-060, FR-062)
      if (!challenge || challenge.pnr !== pnr) {
        const ch = await apiFetch("/auth/challenge", {
          method: "POST",
          skipAuth: true,
          body: JSON.stringify({ pnr, contact_value: contactInput.trim(), action: "retrieve" }),
        });
        setCode("");
        setChallenge({ id: ch.challenge_id, pnr, preview: ch.challenge_code_preview || "" });
        return;
      }
      const ver = await apiFetch("/auth/challenge", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({ challenge_id: challenge.id, code: code.trim() }),
      });
      applyAuthResponse({
        ...ver,
        principal_type: "guest",
        user: { email: contactInput, full_name: contactInput, role_code: "PAX" },
      });
      setChallenge(null);
      setOtherBooking(false);
      await openBooking(pnr);
    } catch (err: any) {
      // A guest is signed in for one booking only; another one needs its own code
      if (!forceCode && principalType === "guest" && err?.status < 500) {
        setOtherBooking(true);
        setErrorMsg(tr("Enter the email or phone number of this booking to open it."));
      } else {
        setErrorMsg(err?.message || tr("The booking could not be opened."));
      }
    } finally {
      setLoading(false);
    }
  };

  const openChange = (mode: "cancel" | "exchange") =>
    router.push(
      `/my-trips/change?pnr=${encodeURIComponent(detail.pnr)}&mode=${mode}${cancelledTrip ? `&item=${cancelledTrip.id}` : ""}`
    );

  const activeItems = (detail?.items || []).filter((i: any) => i.item_state === "active");
  const cancelledTrip = activeItems.find((i: any) => i.trip_status === "cancelled");

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<Ticket className="h-5 w-5" />}
        title="My Trips"
        subtitle="Open your tickets, or change or cancel a trip"
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Retrieval Form & My Bookings List */}
        <div className="space-y-6 lg:col-span-5">
          <Section
            title="Find My Booking"
            description="Enter the booking code (PNR) from your email or SMS"
          >
            <form
              onSubmit={(e) => {
                e.preventDefault();
                retrieveByPnr(pnrInput);
              }}
              className="space-y-4"
            >
              <div>
                <FieldLabel required>Booking Code (PNR)</FieldLabel>
                <Input
                  required
                  value={pnrInput}
                  onChange={(e) => setPnrInput(e.target.value.toUpperCase())}
                  placeholder="OB7K4M"
                />
              </div>
              {needsCode && (
                <div>
                  <FieldLabel required>Booking Contact (Email or Phone)</FieldLabel>
                  <Input
                    required
                    value={contactInput}
                    onChange={(e) => {
                      setContactInput(e.target.value);
                      setChallenge(null);
                    }}
                    placeholder="name@example.com"
                  />
                </div>
              )}
              {needsCode && challenge && challenge.pnr === pnrInput.trim().toUpperCase() && (
                <div>
                  <FieldLabel required>6-Digit Code</FieldLabel>
                  <Input
                    required
                    autoFocus
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={6}
                    value={code}
                    onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                    placeholder="123456"
                  />
                  <p className="khmer-safe mt-1 text-[11px] text-muted-fg">
                    {tr("If the booking and contact match, we have sent you a code.")}{" "}
                    <button
                      type="button"
                      onClick={() => setChallenge(null)}
                      className="font-semibold text-primary hover:underline"
                    >
                      {tr("Send a new code")}
                    </button>
                  </p>
                  {challenge.preview && (
                    <p className="khmer-safe mt-1 text-[11px] text-info">
                      {tr("Demo code")}: <strong className="font-mono">{challenge.preview}</strong>
                    </p>
                  )}
                </div>
              )}
              {errorMsg && (
                <p className="khmer-safe rounded-lg border border-danger/25 bg-danger-soft px-3 py-2 text-xs text-danger">
                  {errorMsg}
                </p>
              )}
              <Button type="submit" variant="primary" disabled={loading} className="w-full">
                <Search className="h-4 w-4" />
                {loading
                  ? tr("Please wait...")
                  : needsCode && !(challenge && challenge.pnr === pnrInput.trim().toUpperCase())
                    ? tr("Send Code")
                    : tr("Open Booking")}
              </Button>
            </form>
          </Section>

          {bookingList.length > 0 && (
            <Section title="Your Bookings" description="Tap a booking to open it">
              <div className="space-y-2">
                {bookingList.map((b) => (
                  <button
                    key={b.id}
                    type="button"
                    onClick={() => {
                      setPnrInput(b.pnr);
                      retrieveByPnr(b.pnr);
                    }}
                    className="flex w-full items-center justify-between rounded-xl border border-border p-3 text-left transition-colors hover:border-primary hover:bg-card-hover"
                  >
                    <div>
                      <p className="font-mono text-sm font-bold text-primary">{b.pnr}</p>
                      <p className="text-xs text-muted-fg tabular-nums">{b.origin_service_date}</p>
                    </div>
                    <div className="text-right">
                      <Badge tone={statusToTone(b.status)} dot>
                        {trStatus(b.status)}
                      </Badge>
                      <p className="mt-1 text-xs font-bold tabular-nums">{formatMoney(b.total, b.currency)}</p>
                    </div>
                  </button>
                ))}
              </div>
            </Section>
          )}
        </div>

        {/* Selected Booking Detail & Tickets */}
        <div className="lg:col-span-7">
          <Section
            title="Trip & Tickets"
            description="Show the QR code when you board, or print the PDF"
            actions={
              activeItems.length > 0 && (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => openChange("cancel")}
                >
                  <Repeat className="h-3.5 w-3.5" />
                  {tr("Change or Cancel")}
                </Button>
              )
            }
          >
            {!detail ? (
              <TableEmpty message="Enter your booking code to see your tickets." />
            ) : (
              <div className="space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-muted/30 p-4">
                  <div>
                    <p className="font-mono text-lg font-black text-primary">PNR: {detail.pnr}</p>
                    <p className="khmer-safe text-xs text-muted-fg">
                      {tr("Service Date")}: {detail.origin_service_date} · {tr("Total Paid")}:{" "}
                      <strong>{formatMoney(detail.total, detail.currency)}</strong>
                    </p>
                  </div>
                  <Badge tone={statusToTone(detail.status)} dot>
                    {trStatus(detail.status)}
                  </Badge>
                </div>

                {cancelledTrip && (
                  <div role="alert" className="rounded-xl border border-danger/30 bg-danger-soft p-4 text-danger">
                    <p className="khmer-safe flex items-center gap-2 text-sm font-bold">
                      <AlertTriangle className="h-4 w-4 shrink-0" />
                      {tr("Your bus was cancelled")} ({cancelledTrip.service_code} · {cancelledTrip.service_date})
                    </p>
                    <p className="khmer-safe mt-1 text-xs">
                      {tr("We are sorry. Choose another bus, or cancel and get your money back.")}
                    </p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <Button size="sm" variant="primary" onClick={() => openChange("exchange")}>
                        <Repeat className="h-3.5 w-3.5" />
                        {tr("Choose Another Bus")}
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => openChange("cancel")}>
                        <Undo2 className="h-3.5 w-3.5" />
                        {tr("Cancel & Refund")}
                      </Button>
                    </div>
                  </div>
                )}

                {(detail.refunds || []).map((refund: any) => (
                  <div key={refund.id} className="rounded-xl border border-info/25 bg-info-soft p-4 text-info">
                    <div className="flex items-center justify-between gap-3">
                      <p className="khmer-safe text-sm font-bold">
                        {tr("Refund")} {formatMoney(refund.amount, refund.currency)}
                      </p>
                      <Badge tone={statusToTone(refund.status)} dot>
                        {trStatus(refund.status)}
                      </Badge>
                    </div>
                    <p className="khmer-safe mt-1 text-xs">{tr(REFUND_TEXT[refund.status] || "")}</p>
                  </div>
                ))}

                <div className="space-y-3">
                  {(detail.tickets || []).map((tkt: any) => {
                    const snap = tkt.snapshot || {};
                    const art = tkt.artifacts?.[0];
                    return (
                      <div
                        key={tkt.id}
                        className="flex flex-col justify-between gap-3 rounded-xl border border-border p-4 sm:flex-row sm:items-center"
                      >
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="font-mono text-xs font-bold text-foreground">{tkt.serial}</span>
                            <Badge tone={statusToTone(tkt.status)} dot>
                              {trStatus(tkt.status)}
                            </Badge>
                          </div>
                          <p className="khmer-safe mt-1.5 text-sm font-bold text-foreground">
                            {snap.traveler_name} · {tr("Seat")} {snap.seat_label}
                          </p>
                          <p className="khmer-safe mt-0.5 text-xs text-muted-fg">
                            {snap.from_station_code} ({snap.departure_local}) → {snap.to_station_code} (
                            {snap.arrival_local})
                          </p>
                          <p className="khmer-safe mt-0.5 text-[11px] text-muted-fg">
                            {tr("Pickup")}: {snap.from_boarding_address}
                          </p>
                        </div>

                        <div className="flex shrink-0 flex-wrap gap-2">
                          {tkt.status === "issued" && (
                            <Button
                              variant="primary"
                              size="sm"
                              onClick={() =>
                                router.push(
                                  `/ticket?pnr=${encodeURIComponent(detail.pnr)}&ticket_id=${encodeURIComponent(tkt.id)}`
                                )
                              }
                            >
                              <QrCode className="h-3.5 w-3.5" />
                              {tr("Show QR")}
                            </Button>
                          )}
                          {art && (
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() =>
                                downloadFile(
                                  `/artifacts/${art.id}/pdf?locale=${locale}`,
                                  `${tkt.serial}_rev${tkt.revision}.pdf`
                                )
                              }
                            >
                              <Download className="h-3.5 w-3.5" />
                              {tr("PDF")}
                            </Button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </Section>
        </div>
      </div>
    </div>
  );
}

export default function ManageBookingPage() {
  return (
    <Suspense fallback={<CheckoutWorkspaceSkeleton />}>
      <ManageBookingContent />
    </Suspense>
  );
}
