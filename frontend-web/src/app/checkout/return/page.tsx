"use client";

import React, { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertCircle, CheckCircle2, Clock, CreditCard } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { CheckoutWorkspaceSkeleton } from "@/components/skeletons";
import { Button, PageHeader, Section } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { readCheckout, saveCheckout, saveLastBooking } from "@/lib/booking-flow";

type Outcome = "waiting" | "slow" | "paid" | "exchanged" | "failed" | "review" | "unknown";

const POLL_MS = 3000;
const GIVE_UP_AFTER = 40; // two minutes; the bank may still confirm later

const OUTCOME_TEXT: Record<Outcome, { title: string; text: string }> = {
  waiting: { title: "Checking your payment", text: "Please wait. This takes a few seconds." },
  slow: {
    title: "The bank has not answered yet",
    text: "Do not pay again. Your tickets will appear in My Trips as soon as the bank confirms the payment.",
  },
  paid: { title: "Payment received", text: "Your booking is confirmed and your tickets are ready." },
  exchanged: { title: "Your ticket was changed", text: "Your new ticket is ready. The old one no longer works." },
  failed: { title: "The payment did not go through", text: "You can try again while your seats are held." },
  review: {
    title: "Your payment needs a check",
    text: "We received your money, but the booking could not be completed. Our staff will refund you or rebook you.",
  },
  unknown: { title: "We could not find this payment", text: "Open My Trips to see your booking." },
};

/** The bank's page sends the passenger back here. The signed callback decides; this page only waits for it. */
function PaymentReturnContent() {
  const router = useRouter();
  const intentId = useSearchParams().get("intent_id") || "";
  const { loading: authLoading, tr } = useAuth();
  const [outcome, setOutcome] = useState<Outcome>("waiting");
  const [pnr, setPnr] = useState("");
  const tries = useRef(0);

  const check = useCallback(async (): Promise<Outcome> => {
    const pi = await apiFetch(`/payment-intents/${intentId}`);
    const booking = await apiFetch(`/bookings/${pi.booking_id}`).catch(() => null);
    if (booking?.pnr) setPnr(booking.pnr);
    if (pi.status === "failed" || pi.status === "expired" || pi.status === "cancelled") return "failed";
    if (pi.status === "reconciliation") return "review";
    if (pi.status !== "captured") return "waiting";
    if (pi.exchange_id) {
      await apiFetch(`/exchanges/${pi.exchange_id}/exchange`, {
        method: "POST",
        idempotencyKey: `exch-commit-${pi.exchange_id}`,
        body: JSON.stringify({}),
      });
      return "exchanged";
    }
    if (booking?.status === "pending" || !booking) return "waiting";
    if (booking.status === "expired") return "review";
    saveLastBooking(await apiFetch("/bookings/retrieve", { method: "POST", body: JSON.stringify({ pnr: booking.pnr }) }));
    saveCheckout(null);
    return "paid";
  }, [intentId]);

  useEffect(() => {
    if (authLoading) return;
    if (!intentId) {
      setOutcome("unknown");
      return;
    }
    let timer = 0;
    let stopped = false;
    const poll = async () => {
      let next: Outcome = "waiting";
      try {
        next = await check();
      } catch (err: any) {
        // A lost connection is worth another try; a refusal is not
        if (err?.status >= 400 && err?.status < 500) next = err.status === 409 ? "review" : "unknown";
      }
      if (stopped) return;
      tries.current += 1;
      setOutcome(next === "waiting" && tries.current >= GIVE_UP_AFTER ? "slow" : next);
      if (next === "waiting" && tries.current < GIVE_UP_AFTER) timer = window.setTimeout(poll, POLL_MS);
    };
    poll();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [authLoading, intentId, check]);

  const retry = () => {
    const checkout = readCheckout();
    if (!checkout) return router.push(pnr ? `/my-trips?pnr=${encodeURIComponent(pnr)}` : "/search");
    saveCheckout({ ...checkout, attempt: (checkout.attempt || 0) + 1 });
    router.push("/checkout/pay");
  };

  const good = outcome === "paid" || outcome === "exchanged";
  const { title, text } = OUTCOME_TEXT[outcome];
  const Icon = good ? CheckCircle2 : outcome === "waiting" || outcome === "slow" ? Clock : AlertCircle;

  return (
    <div className="space-y-6">
      <PageHeader icon={<CreditCard className="h-5 w-5" />} title="Payment" subtitle="Result of your payment" />
      <Section className="mx-auto max-w-lg">
        <div role="status" aria-live="polite" className="flex flex-col items-center gap-3 py-6 text-center">
          <Icon className={`h-12 w-12 ${good ? "text-success" : outcome === "failed" ? "text-danger" : "text-warning"}`} />
          <p className="khmer-safe text-lg font-bold text-foreground">{tr(title)}</p>
          <p className="khmer-safe max-w-sm text-sm text-muted-fg">{tr(text)}</p>
          {pnr && <p className="font-mono text-lg font-black text-primary">PNR: {pnr}</p>}
          <div className="mt-2 flex flex-wrap justify-center gap-3">
            {outcome === "failed" && (
              <Button variant="primary" onClick={retry}>
                {tr("Try Again")}
              </Button>
            )}
            {good && (
              <Button variant="primary" onClick={() => router.push(`/ticket?pnr=${encodeURIComponent(pnr)}`)}>
                {tr("Show My Tickets")}
              </Button>
            )}
            {outcome !== "waiting" && (
              <Button
                variant="outline"
                onClick={() => router.push(pnr ? `/my-trips?pnr=${encodeURIComponent(pnr)}` : "/my-trips")}
              >
                {tr("Open My Booking")}
              </Button>
            )}
          </div>
        </div>
      </Section>
    </div>
  );
}

export default function PaymentReturnPage() {
  return (
    <Suspense fallback={<CheckoutWorkspaceSkeleton />}>
      <PaymentReturnContent />
    </Suspense>
  );
}
