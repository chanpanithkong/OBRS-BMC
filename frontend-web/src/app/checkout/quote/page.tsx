"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, ArrowRight, Clock, Receipt, ShieldAlert, Tag } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { ContactOtpVerifier, OtpChannel } from "@/components/contact-otp-verifier";
import { Badge, Button, FieldLabel, Input, PageHeader, Section, TableEmpty } from "@/components/ui";
import { apiFetch, formatClock, formatMoney } from "@/lib/api";
import { Cart, CartLeg, cartLegs, readCart, saveCheckout, seatClassName } from "@/lib/booking-flow";

export default function CheckoutQuotePage() {
  const router = useRouter();
  const { authenticated, operator, tr, applyAuthResponse } = useAuth();

  const [cart, setCart] = useState<Cart | null>(null);
  const [promoCode, setPromoCode] = useState("");
  const [quotes, setQuotes] = useState<any[]>([]);
  const [contactChannel, setContactChannel] = useState<OtpChannel>("email");
  const [guestContact, setGuestContact] = useState("");
  const [otpVerified, setOtpVerified] = useState(false);
  const [loading, setLoading] = useState(false);
  const [acquiring, setAcquiring] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    const saved = readCart();
    if (!saved) return;
    setCart(saved);
    setPromoCode(saved.promo_code || "");
  }, []);

  const sumOf = (field: string) => quotes.reduce((sum, q) => sum + Number(q.fare_breakdown?.[field] || 0), 0);
  const total = quotes.reduce((sum, q) => sum + Number(q.amount), 0).toFixed(2);

  const fetchQuote = useCallback(
    async (promoOverride?: string) => {
      if (!cart) return;
      setLoading(true);
      setErrorMsg("");
      const price = (promo: string) =>
        Promise.all(
          cartLegs(cart).map((leg) =>
            apiFetch("/quotes/price", {
              method: "POST",
              skipAuth: !authenticated,
              body: JSON.stringify({
                trip_id: leg.trip_id,
                from_call_id: leg.from_call_id,
                to_call_id: leg.to_call_id,
                traveler_count: leg.seats.length,
                seat_classes: leg.seats.map((s) => s.seat_class || "STANDARD"),
                currency: "USD",
                promo_code: promo || undefined,
              }),
            })
          )
        );
      const promo = (promoOverride ?? promoCode).trim();
      try {
        setQuotes(await price(promo));
      } catch (err: any) {
        setErrorMsg(err?.message || tr("The price could not be calculated. Try again."));
        // A promo code that does not work must not stop the booking: show the normal price
        if (promo) setQuotes(await price("").catch(() => []));
      } finally {
        setLoading(false);
      }
    },
    [cart, promoCode, authenticated, tr]
  );

  useEffect(() => {
    if (cart) fetchQuote(cart.promo_code || "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cart]);

  const holdSeats = (leg: CartLeg, quote: any) =>
    apiFetch("/holds/acquire", {
      method: "POST",
      idempotencyKey: `web-hold-${quote.id}`,
      body: JSON.stringify({
        trip_id: leg.trip_id,
        quote_id: quote.id,
        layout_revision: leg.layout_revision,
        selections: leg.seats.map((s, idx) => ({
          seat_id: s.seat_id,
          from_call_id: leg.from_call_id,
          to_call_id: leg.to_call_id,
          traveler_ref: `T${idx + 1}`,
        })),
      }),
    });

  const handleAcquireHoldAndProceed = async () => {
    if (!cart || quotes.length === 0) return;
    if (!authenticated && !otpVerified) {
      setErrorMsg(tr("Please confirm your email or phone number with the 6-digit OTP before locking seats."));
      return;
    }
    setAcquiring(true);
    setErrorMsg("");
    const holds: any[] = [];
    try {
      for (const [idx, leg] of cartLegs(cart).entries()) holds.push(await holdSeats(leg, quotes[idx]));
      saveCheckout({
        cart,
        hold: holds[0],
        returnHold: holds[1],
        amount: total,
        currency: quotes[0].currency,
        guestContact,
        contactChannel,
        otpVerified,
      });
      router.push("/checkout/pay");
    } catch (err: any) {
      // One way without the other is no use: give the first seats back and price again
      for (const h of holds) {
        await apiFetch(`/holds/${h.id}/release`, { method: "POST", body: JSON.stringify({}) }).catch(() => {});
      }
      if (holds.length) await fetchQuote(quotes[0]?.fare_breakdown?.promo_code || "");
      setErrorMsg(err?.message || tr("Could not lock selected seats"));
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

  const legs = cartLegs(cart);
  const quote = quotes[0];
  const fb = quote?.fare_breakdown || {};

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<Receipt className="h-5 w-5" />}
        title="Check Your Price"
        subtitle="See what you pay before you hold the seats"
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
          title="Your Trip"
          className="lg:col-span-7"
        >
          <div className="space-y-5">
            {legs.map((leg, idx) => (
              <div key={leg.trip_id} className="rounded-xl border border-border bg-muted/30 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Badge tone="primary">{leg.service_code}</Badge>
                    <span className="font-bold text-foreground">
                      {leg.orig} → {leg.dest}
                    </span>
                    {legs.length > 1 && (
                      <span className="khmer-safe text-xs text-muted-fg">{tr(idx === 0 ? "Outbound" : "Return")}</span>
                    )}
                  </div>
                  <span className="text-xs text-muted-fg tabular-nums">{leg.date}</span>
                </div>
                <p className="khmer-safe mt-2 text-xs text-muted-fg">
                  {tr("Seats")}:{" "}
                  <strong className="font-mono text-foreground">{leg.seats.map((s) => s.seat_label).join(", ")}</strong>{" "}
                  ({leg.seats.length} {tr("Traveler(s)")})
                </p>
              </div>
            ))}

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
              {fb.promo_code && (
                <p className="khmer-safe mt-2 text-xs font-semibold text-success">
                  {tr("Promo code applied")}: {fb.promo_code}
                </p>
              )}
            </div>

            {!authenticated && (
              <ContactOtpVerifier
                channel={contactChannel}
                contactValue={guestContact}
                verified={otpVerified}
                onChannelChange={(ch) => {
                  setContactChannel(ch);
                  setGuestContact("");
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
                      user: { email: contactValue, full_name: contactValue, role_code: "PAX" },
                    });
                  }
                }}
              />
            )}
          </div>
        </Section>

        <Section
          title="Price"
          className="lg:col-span-5"
        >
          {quote ? (
            <div className="space-y-4">
              <div className="space-y-2.5 text-sm">
                {/* One line per seat class, because a group may mix VIP and standard seats */}
                {quotes.flatMap((q, legIdx) => {
                  const breakdown = q.fare_breakdown || {};
                  return Object.entries((breakdown.fare_by_class || {}) as Record<string, string>).map(
                    ([seatClass, fare]) => {
                      const count = (breakdown.seat_classes || []).filter((c: string) => c === seatClass).length;
                      return (
                        <div key={`${legIdx}-${seatClass}`} className="flex justify-between gap-3">
                          <span className="khmer-safe text-muted-fg">
                            {quotes.length > 1 ? `${tr(legIdx === 0 ? "Outbound" : "Return")} · ` : ""}
                            {tr(seatClassName(seatClass))} ({count} × {formatMoney(fare, q.currency)})
                          </span>
                          <span className="font-semibold tabular-nums">{formatMoney(count * Number(fare), q.currency)}</span>
                        </div>
                      );
                    }
                  );
                })}
                {sumOf("discount_total") > 0 && (
                  <div className="flex justify-between text-success">
                    <span className="khmer-safe">
                      {tr("Promo Discount")} ({fb.promo_code})
                    </span>
                    <span className="font-semibold tabular-nums">-{formatMoney(sumOf("discount_total"), quote.currency)}</span>
                  </div>
                )}
                <div className="flex justify-between">
                  <span className="khmer-safe text-muted-fg">
                    {tr("Booking Fee")} ({fb.fee_refundable ? tr("Refundable") : tr("Non-refundable")})
                  </span>
                  <span className="font-semibold tabular-nums">{formatMoney(sumOf("fees_total"), quote.currency)}</span>
                </div>
                {sumOf("tax_total") > 0 && (
                  <div className="flex justify-between">
                    <span className="khmer-safe text-muted-fg">{tr("Service Tax")}</span>
                    <span className="font-semibold tabular-nums">{formatMoney(sumOf("tax_total"), quote.currency)}</span>
                  </div>
                )}
              </div>

              <div className="border-t border-border pt-3">
                <div className="flex items-baseline justify-between">
                  <span className="khmer-safe text-sm font-bold text-foreground">
                    {tr("Total Payable")} ({quote.currency})
                  </span>
                  <span className="text-2xl font-black text-primary tabular-nums">
                    {formatMoney(total, quote.currency)}
                  </span>
                </div>
                <p className="mt-1 text-right text-xs text-muted-fg tabular-nums">
                  {tr("Equivalent")}: ៛{sumOf("khr_equivalent").toLocaleString("en-US")} (@ 1 USD = ៛
                  {Number(fb.rate_snapshot_khr || 4000).toLocaleString("en-US")})
                </p>
              </div>

              <div className="rounded-xl border border-info/25 bg-info-soft p-3 text-xs text-info">
                <div className="flex items-center gap-1.5 font-semibold">
                  <Clock className="h-3.5 w-3.5" />
                  <span className="khmer-safe">{tr("This price is valid until")}:</span>
                  <span className="font-mono tabular-nums">{formatClock(quote.expires_at, operator?.default_zone)}</span>
                </div>
                <p className="khmer-safe mt-1 flex items-center gap-1.5 opacity-90">
                  <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
                  {tr("You can cancel up to 60 minutes before boarding. $2.00 per seat and the booking fee are not refunded.")}
                </p>
              </div>

              <Button
                variant="primary"
                size="lg"
                className="w-full"
                disabled={acquiring || loading || (!authenticated && !otpVerified)}
                onClick={handleAcquireHoldAndProceed}
              >
                {acquiring ? tr("Holding seats...") : tr("Hold Seats & Continue")}
                <ArrowRight className="h-4 w-4" />
              </Button>
              {!authenticated && !otpVerified && (
                <p className="khmer-safe text-center text-xs text-muted-fg">
                  {tr("Confirm your email or phone number to continue.")}
                </p>
              )}
            </div>
          ) : (
            <p className="khmer-safe py-6 text-center text-xs text-muted-fg">{loading ? tr("Calculating fare...") : tr("The price could not be calculated. Try again.")}</p>
          )}
        </Section>
      </div>
    </div>
  );
}
