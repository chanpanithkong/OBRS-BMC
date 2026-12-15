"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, ArrowRight, Clock, Receipt, ShieldAlert, Tag } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { ContactOtpVerifier, OtpChannel } from "@/components/contact-otp-verifier";
import { Badge, Button, FieldLabel, Input, PageHeader, Section, TableEmpty } from "@/components/ui";
import { apiFetch, formatMoney } from "@/lib/api";

export default function CheckoutQuotePage() {
  const router = useRouter();
  const { authenticated, tr, applyAuthResponse } = useAuth();

  const [cart, setCart] = useState<any | null>(null);
  const [promoCode, setPromoCode] = useState("");
  const [quote, setQuote] = useState<any | null>(null);
  const [contactChannel, setContactChannel] = useState<OtpChannel>("email");
  const [guestContact, setGuestContact] = useState("guest.traveler@obrs.kh");
  const [otpVerified, setOtpVerified] = useState(false);
  const [loading, setLoading] = useState(false);
  const [acquiring, setAcquiring] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    if (typeof window === "undefined") return;
    const raw = window.sessionStorage.getItem("obrs_cart");
    if (raw) {
      setCart(JSON.parse(raw));
    }
  }, []);

  const fetchQuote = useCallback(
    async (promoOverride?: string) => {
      if (!cart) return;
      setLoading(true);
      setErrorMsg("");
      try {
        const res = await apiFetch("/quotes/price", {
          method: "POST",
          skipAuth: !authenticated,
          body: JSON.stringify({
            trip_id: cart.trip_id,
            from_call_id: cart.from_call_id,
            to_call_id: cart.to_call_id,
            traveler_count: cart.seats.length,
            seat_classes: cart.seats.map((s: any) => s.seat_class || "STANDARD"),
            currency: "USD",
            promo_code: (promoOverride ?? promoCode).trim() || undefined,
          }),
        });
        setQuote(res);
      } catch (err: any) {
        setErrorMsg(err?.message || "Failed to price itinerary");
      } finally {
        setLoading(false);
      }
    },
    [cart, promoCode, authenticated]
  );

  useEffect(() => {
    if (cart) fetchQuote("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cart]);

  const handleAcquireHoldAndProceed = async () => {
    if (!cart || !quote) return;
    if (!authenticated && !otpVerified) {
      setErrorMsg(tr("Please confirm your email or phone number with the 6-digit OTP before locking seats."));
      return;
    }
    setAcquiring(true);
    setErrorMsg("");
    try {
      const hold = await apiFetch("/holds/acquire", {
        method: "POST",
        idempotencyKey: `web-hold-${quote.id}`,
        body: JSON.stringify({
          trip_id: cart.trip_id,
          quote_id: quote.id,
          layout_revision: cart.layout_revision,
          selections: cart.seats.map((s: any, idx: number) => ({
            seat_id: s.seat_id,
            from_call_id: cart.from_call_id,
            to_call_id: cart.to_call_id,
            traveler_ref: `T${idx + 1}`,
          })),
        }),
      });

      if (typeof window !== "undefined") {
        window.sessionStorage.setItem(
          "obrs_checkout",
          JSON.stringify({
            cart,
            quote,
            hold,
            guestContact,
            contactChannel,
            otpVerified,
          })
        );
      }
      router.push("/checkout/pay");
    } catch (err: any) {
      setErrorMsg(err?.message || "Could not lock selected seats");
    } finally {
      setAcquiring(false);
    }
  };

  if (!cart) {
    return (
      <Section title="Fare Review">
        <TableEmpty message="No active seat selection found. Start from Find a Bus." />
        <div className="mt-4 flex justify-center">
          <Button onClick={() => router.push("/search")}>{tr("Find a Bus")}</Button>
        </div>
      </Section>
    );
  }

  const fb = quote?.fare_breakdown || {};

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<Receipt className="h-5 w-5" />}
        title="Fare Review & Disclosure"
        subtitle="Review your complete fare breakdown, promotional savings, and booking terms before payment"
        action={
          <Button variant="outline" size="sm" onClick={() => router.back()}>
            <ArrowLeft className="h-3.5 w-3.5" />
            {tr("Back to Seat Map")}
          </Button>
        }
      />

      {errorMsg && (
        <div className="khmer-safe rounded-xl border border-danger/25 bg-danger-soft px-4 py-3 text-xs font-medium text-danger">
          {errorMsg}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Section
          title="Itinerary & Promotional Discount"
          description="Bound to selected departure, traveler count, and seat class"
          className="lg:col-span-7"
        >
          <div className="space-y-5">
            <div className="rounded-xl border border-border bg-muted/30 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Badge tone="primary">{cart.service_code}</Badge>
                  <span className="font-bold text-foreground">
                    {cart.orig} → {cart.dest}
                  </span>
                </div>
                <span className="text-xs text-muted-fg tabular-nums">{cart.date}</span>
              </div>
              <p className="khmer-safe mt-2 text-xs text-muted-fg">
                {tr("Seats")}:{" "}
                <strong className="font-mono text-foreground">
                  {cart.seats.map((s: any) => s.seat_label).join(", ")}
                </strong>{" "}
                ({cart.seats.length} {tr("Traveler(s)")})
              </p>
            </div>

            <div>
              <FieldLabel>Promotional Code</FieldLabel>
              <div className="flex gap-2">
                <Input
                  value={promoCode}
                  onChange={(e) => setPromoCode(e.target.value.toUpperCase())}
                  placeholder="Enter promo code"
                />
                <Button variant="secondary" disabled={loading} onClick={() => fetchQuote(promoCode)}>
                  <Tag className="h-3.5 w-3.5" />
                  {tr("Apply")}
                </Button>
              </div>
              <div className="mt-2">
                <button
                  type="button"
                  onClick={() => {
                    setPromoCode("KHMER1");
                    fetchQuote("KHMER1");
                  }}
                  className="khmer-safe text-xs font-semibold text-primary hover:underline"
                >
                  {tr("Apply seasonal promo KHMER1 ($1.00 off per passenger)")}
                </button>
              </div>
            </div>

            {!authenticated && (
              <ContactOtpVerifier
                channel={contactChannel}
                contactValue={guestContact}
                verified={otpVerified}
                onChannelChange={(ch) => {
                  setContactChannel(ch);
                  setGuestContact(ch === "email" ? "guest.traveler@obrs.kh" : "+855 12 345 678");
                }}
                onContactChange={setGuestContact}
                onResetVerification={() => setOtpVerified(false)}
                onVerified={({ contactValue, channel, authPayload }) => {
                  setGuestContact(contactValue);
                  setContactChannel(channel);
                  setOtpVerified(true);
                  setErrorMsg("");
                  if (authPayload) {
                    applyAuthResponse({
                      ...authPayload,
                      principal_type: "guest",
                      user: { email: contactValue, full_name: "Verified Guest", role_code: "PAX" },
                    });
                  }
                }}
              />
            )}
          </div>
        </Section>

        <Section
          title="Mandatory Charges & Controlling Currency"
          description="Itemized fare total and dual-currency summary"
          className="lg:col-span-5"
        >
          {quote ? (
            <div className="space-y-4">
              <div className="space-y-2.5 text-sm">
                {/* One line per seat class, because a group may mix VIP and standard seats */}
                {Object.entries((fb.fare_by_class || {}) as Record<string, string>).map(([seatClass, fare]) => {
                  const count = (fb.seat_classes || []).filter((c: string) => c === seatClass).length;
                  return (
                    <div key={seatClass} className="flex justify-between">
                      <span className="khmer-safe text-muted-fg">
                        {tr("Base Fare")} · {seatClass} ({count} × {formatMoney(fare, quote.currency)})
                      </span>
                      <span className="font-semibold tabular-nums">
                        {formatMoney(count * Number(fare), quote.currency)}
                      </span>
                    </div>
                  );
                })}
                {Number(fb.discount_total || 0) > 0 && (
                  <div className="flex justify-between text-success">
                    <span className="khmer-safe">
                      {tr("Promo Discount")} ({fb.promo_code})
                    </span>
                    <span className="font-semibold tabular-nums">-{formatMoney(fb.discount_total, quote.currency)}</span>
                  </div>
                )}
                <div className="flex justify-between">
                  <span className="khmer-safe text-muted-fg">
                    {tr("Mandatory Booking Fee")} ({fb.fee_refundable ? tr("Refundable") : tr("Non-refundable")})
                  </span>
                  <span className="font-semibold tabular-nums">{formatMoney(fb.fees_total, quote.currency)}</span>
                </div>
                {Number(fb.tax_total || 0) > 0 && (
                  <div className="flex justify-between">
                    <span className="khmer-safe text-muted-fg">{tr("Service Tax")}</span>
                    <span className="font-semibold tabular-nums">{formatMoney(fb.tax_total, quote.currency)}</span>
                  </div>
                )}
              </div>

              <div className="border-t border-border pt-3">
                <div className="flex items-baseline justify-between">
                  <span className="khmer-safe text-sm font-bold text-foreground">
                    {tr("Total Payable")} ({quote.currency})
                  </span>
                  <span className="text-2xl font-black text-primary tabular-nums">
                    {formatMoney(quote.amount, quote.currency)}
                  </span>
                </div>
                <p className="mt-1 text-right text-xs text-muted-fg tabular-nums">
                  {tr("Equivalent")}: ៛{Number(fb.khr_equivalent || 0).toLocaleString("en-US")} (@ 1 USD = ៛
                  {Number(fb.rate_snapshot_khr || 4000).toLocaleString("en-US")})
                </p>
              </div>

              <div className="rounded-xl border border-info/25 bg-info-soft p-3 text-xs text-info">
                <div className="flex items-center gap-1.5 font-semibold">
                  <Clock className="h-3.5 w-3.5" />
                  <span className="khmer-safe">{tr("Quote Valid Until")}:</span>
                  <span className="font-mono tabular-nums">{new Date(quote.expires_at).toLocaleTimeString()}</span>
                </div>
                <p className="khmer-safe mt-1 flex items-center gap-1.5 opacity-90">
                  <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
                  {tr("Standard Policy v1: Cancel up to 60 mins before boarding ($2.00 penalty per seat; booking fee retained).")}
                </p>
              </div>

              <Button
                variant="primary"
                size="lg"
                className="w-full"
                disabled={acquiring || (!authenticated && !otpVerified)}
                onClick={handleAcquireHoldAndProceed}
              >
                {acquiring ? tr("Locking Seats...") : tr("Lock Seats & Continue to Payment")}
                <ArrowRight className="h-4 w-4" />
              </Button>
              {!authenticated && !otpVerified && (
                <p className="khmer-safe text-center text-xs text-muted-fg">
                  {tr("Complete Email or Phone OTP verification above to continue.")}
                </p>
              )}
            </div>
          ) : (
            <p className="khmer-safe py-6 text-center text-xs text-muted-fg">{tr("Calculating fare...")}</p>
          )}
        </Section>
      </div>
    </div>
  );
}
