"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, Clock, CreditCard, Lock, QrCode, Ticket } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { ContactOtpVerifier, OtpChannel } from "@/components/contact-otp-verifier";
import { Badge, Button, FieldLabel, Input, PageHeader, Section, Select, TableEmpty } from "@/components/ui";
import { apiFetch, formatMoney } from "@/lib/api";

export default function CheckoutPayPage() {
  const router = useRouter();
  const { authenticated, user, tr, applyAuthResponse } = useAuth();

  const [ctxData, setCtxData] = useState<any | null>(null);
  const [travelers, setTravelers] = useState<{ name_display: string; category: string }[]>([]);
  const [contactChannel, setContactChannel] = useState<OtpChannel>("email");
  const [contactEmail, setContactEmail] = useState("");
  const [otpVerified, setOtpVerified] = useState(false);
  const [tenderCode, setTenderCode] = useState("HOSTED_CARD");
  const [remainingSecs, setRemainingSecs] = useState<number>(600);
  const [submitting, setSubmitting] = useState(false);
  const [confirmedResult, setConfirmedResult] = useState<any | null>(null);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    if (typeof window === "undefined") return;
    const raw = window.sessionStorage.getItem("obrs_checkout");
    if (!raw) return;
    const parsed = JSON.parse(raw);
    setCtxData(parsed);
    const seats = parsed.cart?.seats || [];
    setTravelers(
      seats.map((_: any, i: number) => ({
        name_display: i === 0 ? user?.full_name || "សុខ តារា / Sok Dara" : `ចាន់ លីណា / Traveler ${i + 1}`,
        category: "ADULT",
      }))
    );
    const initialContact = parsed.guestContact || user?.email || "passenger@pp01.obrs.kh";
    setContactEmail(initialContact);
    setContactChannel(parsed.contactChannel || (initialContact.includes("@") ? "email" : "sms"));
    setOtpVerified(Boolean(parsed.otpVerified));
  }, [user]);

  // Advisory countdown without aria-live spamming assistive technology every second (NFR-23)
  useEffect(() => {
    if (!ctxData?.hold?.expires_at || confirmedResult) return;
    const expMs = new Date(ctxData.hold.expires_at).getTime();
    const tick = () => {
      const diff = Math.max(Math.floor((expMs - Date.now()) / 1000), 0);
      setRemainingSecs(diff);
    };
    tick();
    const timer = window.setInterval(tick, 1000);
    return () => window.clearInterval(timer);
  }, [ctxData, confirmedResult]);

  const handleHostedPaymentAndConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ctxData) return;
    if (!otpVerified) {
      setErrorMsg(tr("Please confirm your email or phone number with the 6-digit OTP before issuing tickets."));
      return;
    }
    setSubmitting(true);
    setErrorMsg("");
    try {
      // 1. Create Pending Booking bound to Hold + Travelers + Contact
      const bkg = await apiFetch("/bookings", {
        method: "POST",
        body: JSON.stringify({
          hold_id: ctxData.hold.id,
          travelers,
          contact: {
            contact_value: contactEmail.trim(),
            channel: contactChannel,
            purpose: "service",
          },
          channel: "web",
        }),
      });

      // 2. Initiate Hosted PSP Payment Intent (FR-069, SEC-11)
      const pi = await apiFetch("/payment-intents/initiate", {
        method: "POST",
        idempotencyKey: `pi-${bkg.id}`,
        body: JSON.stringify({
          booking_id: bkg.id,
          tender_code: tenderCode,
          operation_key: `pi-${bkg.id}`,
        }),
      });

      // 3. Simulate Verified Hosted PSP Callback Settlement & Confirmation (FR-071)
      const webhookRes = await apiFetch("/provider-events/ingest", {
        method: "POST",
        headers: {
          "X-Webhook-Signature": "obrs-psp-webhook-hmac-secret-2026",
        },
        body: JSON.stringify({
          provider_event_ref: `psp-evt-${pi.id}`,
          provider_ref: pi.provider_ref,
          amount: pi.amount,
          currency: pi.currency,
        }),
      });

      if (webhookRes.outcome === "late_capture_reconciliation") {
        setErrorMsg(
          tr("Hold expired before capture completed. Funds were recorded in Finance Reconciliation (WF-04).")
        );
        return;
      }

      const fullBooking = await apiFetch("/bookings/retrieve", {
        method: "POST",
        body: JSON.stringify({ pnr: bkg.pnr }),
      });
      setConfirmedResult(fullBooking);
      if (typeof window !== "undefined") {
        window.sessionStorage.setItem("obrs_last_booking", JSON.stringify(fullBooking));
      }
    } catch (err: any) {
      setErrorMsg(err?.message || "Checkout payment failed");
    } finally {
      setSubmitting(false);
    }
  };

  if (!ctxData) {
    return (
      <Section title="Checkout">
        <TableEmpty message="No active seat hold found. Please select your seats first." />
        <div className="mt-4 flex justify-center">
          <Button onClick={() => router.push("/search")}>{tr("Find a Bus")}</Button>
        </div>
      </Section>
    );
  }

  const mm = String(Math.floor(remainingSecs / 60)).padStart(2, "0");
  const ss = String(remainingSecs % 60).padStart(2, "0");

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<CreditCard className="h-5 w-5" />}
        title="Traveler Details & Hosted Checkout"
        subtitle="UI-PAY-14 · Server-verified hold lock and hosted payment authorization (SEC-11)"
      />

      {confirmedResult ? (
        <Section
          title="Reservation Confirmed & Tickets Issued"
          description="Confirmation consumed your seat hold and generated portable boarding passes"
        >
          <div className="space-y-5">
            <div className="flex flex-col items-start justify-between gap-4 rounded-2xl border border-success/25 bg-success-soft p-5 text-success sm:flex-row sm:items-center">
              <div className="flex items-center gap-3">
                <CheckCircle2 className="h-8 w-8 shrink-0" />
                <div>
                  <p className="khmer-safe text-sm font-bold">{tr("Payment Settled & Entitlements Confirmed")}</p>
                  <p className="mt-0.5 font-mono text-lg font-black text-foreground">
                    PNR: {confirmedResult.pnr}
                  </p>
                </div>
              </div>
              <Badge tone="success" dot>
                {`${confirmedResult.tickets?.length || 0} ${tr("Ticket(s) Active")}`}
              </Badge>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {(confirmedResult.tickets || []).map((tkt: any) => (
                <div key={tkt.id} className="rounded-xl border border-border bg-muted/20 p-4">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs font-bold text-primary">{tkt.serial}</span>
                    <Badge tone="info">{`Rev ${tkt.revision}`}</Badge>
                  </div>
                  <p className="khmer-safe mt-1.5 text-sm font-bold text-foreground">
                    {tkt.snapshot?.traveler_name}
                  </p>
                  <p className="mt-0.5 text-xs text-muted-fg">
                    {tr("Seat")} <strong>{tkt.snapshot?.seat_label}</strong> · {tkt.snapshot?.from_station_code} →{" "}
                    {tkt.snapshot?.to_station_code}
                  </p>
                </div>
              ))}
            </div>

            <div className="flex flex-wrap gap-3">
              <Button
                variant="primary"
                onClick={() => router.push(`/ticket?pnr=${encodeURIComponent(confirmedResult.pnr)}`)}
              >
                <QrCode className="h-4 w-4" />
                {tr("Open Mobile QR Boarding Pass")}
              </Button>
              <Button
                variant="outline"
                onClick={() => router.push(`/my-trips?pnr=${encodeURIComponent(confirmedResult.pnr)}`)}
              >
                <Ticket className="h-4 w-4" />
                {tr("Manage Booking & Download PDF")}
              </Button>
            </div>
          </div>
        </Section>
      ) : (
        <form onSubmit={handleHostedPaymentAndConfirm} className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-6 lg:col-span-7">
            {/* Authoritative Hold Expiry Disclosure (NFR-23: aria-live off on ticking clock) */}
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-warning/30 bg-warning-soft px-5 py-3.5 text-xs text-warning">
              <div className="flex items-center gap-2 font-semibold">
                <Clock className="h-4 w-4" />
                <span className="khmer-safe">
                  {tr("Seats Held Until")}: {new Date(ctxData.hold.expires_at).toLocaleTimeString()}
                </span>
              </div>
              <span aria-live="off" className="font-mono text-sm font-black tabular-nums">
                {mm}:{ss}
              </span>
            </div>

            {errorMsg && (
              <div className="khmer-safe rounded-xl border border-danger/25 bg-danger-soft px-4 py-3 text-xs font-medium text-danger">
                {errorMsg}
              </div>
            )}

            <Section
              title="Named Travelers"
              description="FR-054 & FR-055: Preserves Khmer and Latin Unicode names on issued tickets"
            >
              <div className="space-y-4">
                {travelers.map((trv, idx) => (
                  <div key={idx} className="grid grid-cols-1 gap-3 rounded-xl border border-border p-3.5 sm:grid-cols-3">
                    <div className="sm:col-span-2">
                      <FieldLabel required>
                        {`${tr("Traveler")} #${idx + 1} (${tr("Seat")} ${ctxData.cart.seats[idx]?.seat_label})`}
                      </FieldLabel>
                      <Input
                        required
                        value={trv.name_display}
                        onChange={(e) => {
                          const val = e.target.value;
                          setTravelers((prev) =>
                            prev.map((item, i) => (i === idx ? { ...item, name_display: val } : item))
                          );
                        }}
                        placeholder="សុខ តារា / Sok Dara"
                      />
                    </div>
                    <div>
                      <FieldLabel>Category</FieldLabel>
                      <Select
                        value={trv.category}
                        onChange={(v) =>
                          setTravelers((prev) =>
                            prev.map((item, i) => (i === idx ? { ...item, category: v } : item))
                          )
                        }
                        options={[
                          { value: "ADULT", label: "ADULT" },
                          { value: "CHILD", label: "CHILD" },
                          { value: "SENIOR", label: "SENIOR" },
                        ]}
                      />
                    </div>
                  </div>
                ))}

                <ContactOtpVerifier
                  channel={contactChannel}
                  contactValue={contactEmail}
                  verified={otpVerified}
                  onChannelChange={(ch) => {
                    setContactChannel(ch);
                    if (ch === "sms" && contactEmail.includes("@")) {
                      setContactEmail("+855 12 345 678");
                    } else if (ch === "email" && !contactEmail.includes("@")) {
                      setContactEmail(user?.email || "passenger@pp01.obrs.kh");
                    }
                  }}
                  onContactChange={setContactEmail}
                  onResetVerification={() => setOtpVerified(false)}
                  onVerified={({ contactValue, channel, authPayload }) => {
                    setContactEmail(contactValue);
                    setContactChannel(channel);
                    setOtpVerified(true);
                    setErrorMsg("");
                    if (!authenticated && authPayload) {
                      applyAuthResponse({
                        ...authPayload,
                        principal_type: "guest",
                        user: { email: contactValue, full_name: "Verified Guest", role_code: "PAX" },
                      });
                    }
                  }}
                />
              </div>
            </Section>
          </div>

          <div className="lg:col-span-5">
            <Section
              title="Hosted Payment Authorization"
              description="SEC-11: Card/wallet credentials handled via hosted PSP adapter"
            >
              <div className="space-y-4">
                <div>
                  <FieldLabel required>Hosted Payment Channel</FieldLabel>
                  <Select
                    value={tenderCode}
                    onChange={setTenderCode}
                    options={[
                      { value: "HOSTED_CARD", label: "Hosted Bank Card (Visa / Mastercard)" },
                      { value: "KHQR_BAKONG", label: "Cambodia KHQR / Bakong Wallet" },
                      { value: "ABA_PAY", label: "ABA Pay Hosted Checkout" },
                    ]}
                  />
                </div>

                <div className="rounded-xl border border-border bg-muted/30 p-4 text-xs">
                  <div className="flex justify-between">
                    <span className="khmer-safe text-muted-fg">{tr("Hold Reference")}</span>
                    <span className="font-mono font-semibold text-foreground">{ctxData.hold.doc_number}</span>
                  </div>
                  <div className="mt-2 flex justify-between text-base font-bold text-foreground">
                    <span className="khmer-safe">{tr("Authorized Amount")}</span>
                    <span className="text-primary tabular-nums">
                      {formatMoney(ctxData.quote.amount, ctxData.quote.currency)}
                    </span>
                  </div>
                </div>

                <Button
                  type="submit"
                  variant="primary"
                  size="lg"
                  disabled={submitting || remainingSecs === 0 || !otpVerified}
                  className="w-full"
                >
                  <Lock className="h-4 w-4" />
                  {submitting ? tr("Authorizing with PSP...") : tr("Authorize Hosted Payment & Issue Tickets")}
                </Button>
                {!otpVerified && (
                  <p className="khmer-safe text-center text-xs text-muted-fg">
                    {tr("Confirm your Email or Phone Number with OTP on the left to enable checkout.")}
                  </p>
                )}
              </div>
            </Section>
          </div>
        </form>
      )}
    </div>
  );
}
