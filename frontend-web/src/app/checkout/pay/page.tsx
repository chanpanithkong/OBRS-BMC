"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, Clock, CreditCard, Lock, QrCode, Ticket } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { ContactOtpVerifier, OtpChannel } from "@/components/contact-otp-verifier";
import { Badge, Button, FieldLabel, Input, PageHeader, Section, Select, TableEmpty } from "@/components/ui";
import { apiFetch, formatClock, formatMoney } from "@/lib/api";
import { cartLegs, readCheckout, saveCheckout, saveLastBooking } from "@/lib/booking-flow";

/** With a return trip the earlier of the two holds decides. */
const heldUntil = (c: any): string =>
  [c.hold.expires_at, c.returnHold?.expires_at].filter(Boolean).sort()[0] as string;

export default function CheckoutPayPage() {
  const router = useRouter();
  const { authenticated, user, operator, principalType, tr, applyAuthResponse } = useAuth();

  const [ctxData, setCtxData] = useState<any | null>(null);
  const [travelers, setTravelers] = useState<{ name_display: string; category: string }[]>([]);
  const [contactChannel, setContactChannel] = useState<OtpChannel>("email");
  const [contactEmail, setContactEmail] = useState("");
  const [otpVerified, setOtpVerified] = useState(false);
  const [tenderCode, setTenderCode] = useState("HOSTED_CARD");
  const [remainingSecs, setRemainingSecs] = useState<number>(600);
  const [submitting, setSubmitting] = useState(false);
  const [khqrPending, setKhqrPending] = useState<{ intentId: string; pnr: string; payload: string; merchant: string } | null>(null);
  const [confirmedResult, setConfirmedResult] = useState<any | null>(null);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    // Signing in by code updates the user; what was typed so far must stay
    if (ctxData) return;
    const parsed = readCheckout();
    if (!parsed) return;
    setCtxData(parsed);
    setTravelers(
      parsed.travelers ||
        (parsed.cart?.seats || []).map((_: any, i: number) => ({
          name_display: i === 0 && principalType === "passenger" ? user?.full_name || "" : "",
          category: "ADULT",
        }))
    );
    const initialContact = parsed.guestContact || (principalType === "passenger" ? user?.email : "") || "";
    setContactEmail(initialContact);
    setContactChannel(!initialContact || initialContact.includes("@") ? parsed.contactChannel || "email" : "sms");
    setOtpVerified(Boolean(parsed.otpVerified));
  }, [user, principalType, ctxData]);

  // Advisory countdown without aria-live spamming assistive technology every second (NFR-23)
  useEffect(() => {
    if (!ctxData?.hold?.expires_at || confirmedResult) return;
    const expMs = new Date(heldUntil(ctxData)).getTime();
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
      // 1. One booking for all held seats. Paying again after a failed attempt uses the same booking.
      const bkg =
        ctxData.booking ||
        (await apiFetch("/bookings", {
          method: "POST",
          body: JSON.stringify({
            hold_id: ctxData.hold.id,
            return_hold_id: ctxData.returnHold?.id,
            travelers,
            contact: {
              contact_value: contactEmail.trim(),
              channel: contactChannel,
              purpose: "service",
            },
            channel: "web",
          }),
        }));
      const next = { ...ctxData, booking: { id: bkg.id, pnr: bkg.pnr }, travelers };
      setCtxData(next);
      saveCheckout(next);

      // 2. Initiate Hosted PSP Payment Intent (FR-069, SEC-11)
      const payKey = `pi-${bkg.id}-${tenderCode}-${ctxData.attempt || 0}`;
      const pi = await apiFetch("/payment-intents/initiate", {
        method: "POST",
        idempotencyKey: payKey,
        body: JSON.stringify({
          booking_id: bkg.id,
          tender_code: tenderCode,
          operation_key: payKey,
        }),
      });

      // 3. A configured provider takes the payment on its own page and confirms it by signed callback (SEC-11, SEC-12)
      if (pi.psp_mode !== "hosted_sandbox" && pi.hosted_checkout_url) {
        window.location.assign(pi.hosted_checkout_url);
        return;
      }
      if (tenderCode === "KHQR_BAKONG" && pi.khqr_payload) {
        setKhqrPending({
          intentId: pi.id,
          pnr: bkg.pnr,
          payload: pi.khqr_payload,
          merchant: pi.merchant || operator?.display_name || "ICT BMC Express",
        });
        return;
      }
      await completeSandboxCapture(pi.id, bkg.pnr);
    } catch (err: any) {
      setErrorMsg(err?.message || tr("The payment did not go through. Try again."));
    } finally {
      setSubmitting(false);
    }
  };

  const completeSandboxCapture = async (intentId: string, pnr: string) => {
    setSubmitting(true);
    setErrorMsg("");
    try {
      const payment = await apiFetch(`/payment-intents/${intentId}/sandbox-pay`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      if (payment.outcome === "late_capture_reconciliation") {
        setErrorMsg(
          tr("Seat hold expired before payment completed. Your payment has been queued for priority refund or rebooking.")
        );
        return;
      }
      const fullBooking = await apiFetch("/bookings/retrieve", {
        method: "POST",
        body: JSON.stringify({ pnr }),
      });
      setKhqrPending(null);
      setConfirmedResult(fullBooking);
      saveLastBooking(fullBooking);
      saveCheckout(null);
    } catch (err: any) {
      setErrorMsg(err?.message || tr("The payment did not go through. Try again."));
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
        title="Travelers & Payment"
        subtitle="Enter who is travelling, then pay"
      />

      {confirmedResult ? (
        <Section
          title="Booking Confirmed"
          description="Your tickets are ready. Show the QR code when you board."
        >
          <div className="space-y-5">
            <div className="flex flex-col items-start justify-between gap-4 rounded-2xl border border-success/25 bg-success-soft p-5 text-success sm:flex-row sm:items-center">
              <div className="flex items-center gap-3">
                <CheckCircle2 className="h-8 w-8 shrink-0" />
                <div>
                  <p className="khmer-safe text-sm font-bold">{tr("Payment received")}</p>
                  <p className="mt-0.5 font-mono text-lg font-black text-foreground">
                    PNR: {confirmedResult.pnr}
                  </p>
                </div>
              </div>
              <Badge tone="success" dot>
                {`${confirmedResult.tickets?.length || 0} ${tr("Ticket(s)")}`}
              </Badge>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {(confirmedResult.tickets || []).map((tkt: any) => (
                <div key={tkt.id} className="rounded-xl border border-border bg-muted/20 p-4">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs font-bold text-primary">{tkt.serial}</span>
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
                {tr("Show My Tickets")}
              </Button>
              <Button
                variant="outline"
                onClick={() => router.push(`/my-trips?pnr=${encodeURIComponent(confirmedResult.pnr)}`)}
              >
                <Ticket className="h-4 w-4" />
                {tr("Open My Booking")}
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
                  {tr("Seats Held Until")}: {formatClock(heldUntil(ctxData), operator?.default_zone)}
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
              title="Who Is Travelling?"
              description="Write each name as on the ID card or passport"
            >
              <div className="space-y-4">
                {travelers.map((trv, idx) => (
                  <div key={idx} className="grid grid-cols-1 gap-3 rounded-xl border border-border p-3.5 sm:grid-cols-3">
                    <div className="sm:col-span-2">
                      <FieldLabel required>
                        {`${tr("Traveler")} ${idx + 1} (${tr("Seat")} ${cartLegs(ctxData.cart)
                          .map((leg) => leg.seats[idx]?.seat_label)
                          .join(" / ")})`}
                      </FieldLabel>
                      <Input
                        required
                        disabled={Boolean(ctxData.booking)}
                        value={trv.name_display}
                        onChange={(e) => {
                          const val = e.target.value;
                          setTravelers((prev) =>
                            prev.map((item, i) => (i === idx ? { ...item, name_display: val } : item))
                          );
                        }}
                        placeholder="Full name"
                      />
                    </div>
                    <div>
                      <FieldLabel>Age Group</FieldLabel>
                      <Select
                        value={trv.category}
                        onChange={(v) =>
                          setTravelers((prev) =>
                            prev.map((item, i) => (i === idx ? { ...item, category: v } : item))
                          )
                        }
                        options={[
                          { value: "ADULT", label: "Adult" },
                          { value: "CHILD", label: "Child" },
                          { value: "SENIOR", label: "Senior" },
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
                    setContactEmail(ch === "email" && principalType === "passenger" ? user?.email || "" : "");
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
                        user: { email: contactValue, full_name: contactValue, role_code: "PAX" },
                      });
                    }
                  }}
                />
              </div>
            </Section>
          </div>

          <div className="lg:col-span-5">
            <Section
              title="Payment"
              description="Choose how you want to pay"
            >
              <div className="space-y-4">
                <div>
                  <FieldLabel required>Pay With</FieldLabel>
                  <Select
                    value={tenderCode}
                    onChange={setTenderCode}
                    options={[
                      { value: "HOSTED_CARD", label: "Bank Card (Visa / Mastercard)" },
                      { value: "KHQR_BAKONG", label: "KHQR / Bakong" },
                      { value: "ABA_PAY", label: "ABA Pay" },
                    ]}
                  />
                </div>

                <div className="rounded-xl border border-border bg-muted/30 p-4 text-xs">
                  <div className="flex justify-between text-base font-bold text-foreground">
                    <span className="khmer-safe">{tr("Total to Pay")}</span>
                    <span className="text-primary tabular-nums">
                      {formatMoney(ctxData.amount, ctxData.currency)}
                    </span>
                  </div>
                </div>

                {khqrPending ? (
                  <div className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
                    <div className="flex items-center justify-between bg-[#E1232E] px-4 py-3 text-white">
                      <span className="text-sm font-black tracking-wide">KHQR · Bakong</span>
                      <span className="font-mono text-xs font-semibold">
                        {mm}:{ss}
                      </span>
                    </div>
                    <div className="space-y-3 p-4 text-center">
                      <div className="text-xs font-semibold text-muted-fg">{khqrPending.merchant}</div>
                      <div className="text-xl font-black text-foreground tabular-nums">
                        {formatMoney(ctxData.amount, ctxData.currency)}
                      </div>
                      <div className="mx-auto flex h-36 w-36 flex-col items-center justify-center rounded-xl border-2 border-dashed border-[#E1232E]/40 bg-muted/30 p-2">
                        <QrCode className="h-20 w-20 text-foreground" />
                        <span className="mt-1 font-mono text-[10px] text-muted-fg">EMVCo KHQR</span>
                      </div>
                      <div className="truncate rounded-lg bg-muted/50 px-2.5 py-1.5 font-mono text-[10px] text-muted-fg">
                        {khqrPending.payload}
                      </div>
                      <Button
                        type="button"
                        variant="primary"
                        size="lg"
                        disabled={submitting || remainingSecs === 0}
                        className="w-full"
                        onClick={() => completeSandboxCapture(khqrPending.intentId, khqrPending.pnr)}
                      >
                        <CheckCircle2 className="h-4 w-4" />
                        {submitting ? tr("Paying...") : tr("Confirm KHQR Payment")}
                      </Button>
                    </div>
                  </div>
                ) : (
                  <Button
                    type="submit"
                    variant="primary"
                    size="lg"
                    disabled={submitting || remainingSecs === 0 || !otpVerified}
                    className="w-full"
                  >
                    <Lock className="h-4 w-4" />
                    {submitting ? tr("Paying...") : `${tr("Pay")} ${formatMoney(ctxData.amount, ctxData.currency)}`}
                  </Button>
                )}
                {remainingSecs === 0 && (
                  <Button type="button" variant="outline" className="w-full" onClick={() => router.push("/search")}>
                    {tr("Time is up. Choose seats again")}
                  </Button>
                )}
                {!otpVerified && remainingSecs > 0 && (
                  <p className="khmer-safe text-center text-xs text-muted-fg">
                    {tr("Confirm your email or phone number first.")}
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
