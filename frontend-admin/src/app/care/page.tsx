"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Ban,
  CheckCircle2,
  DollarSign,
  Headphones,
  Mail,
  RefreshCw,
  Search,
  Send,
  Ticket,
  Users,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { ChoiceInput } from "@/components/choice-input";
import {
  Badge,
  Button,
  FieldLabel,
  Input,
  Modal,
  PageHeader,
  Section,
  StatCard,
  statusToTone,
  TableEmpty,
  revealMessage,
} from "@/components/ui";
import { apiFetch, formatDualMoney, formatMoney } from "@/lib/api";

export default function CustomerCareDeskPage() {
  const router = useRouter();
  const { authenticated, principalType, can, operator, tr, trStatus } = useAuth();

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<{ tone: "success" | "danger" | "info"; text: string } | null>(null);

  const [accounts, setAccounts] = useState<any[]>([]);
  const [recentBookings, setRecentBookings] = useState<any[]>([]);
  const [cancellations, setCancellations] = useState<any[]>([]);
  const [refunds, setRefunds] = useState<any[]>([]);

  // Active PNR lookup & detail
  const [pnrQuery, setPnrQuery] = useState("");
  const [activeBooking, setActiveBooking] = useState<any | null>(null);
  const [accountSearch, setAccountSearch] = useState("");

  // Cancellation preview modal
  const [cancelPreview, setCancelPreview] = useState<{ itemId: string; seatLabel: string; preview: any } | null>(
    null
  );
  const [cancelReason, setCancelReason] = useState("PASSENGER_REQUEST");

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [accRes, bkgRes, canRes, rfdRes] = await Promise.all([
        apiFetch("/accounts?page=1&page_size=100&sort=-created_at").catch(() => ({ items: [] })),
        apiFetch("/bookings?page=1&page_size=30&sort=-created_at").catch(() => ({ items: [] })),
        apiFetch("/cancellations?page=1&page_size=50&sort=-requested_at").catch(() => ({ items: [] })),
        apiFetch("/refunds?page=1&page_size=50&sort=-created_at").catch(() => ({ items: [] })),
      ]);
      setAccounts(accRes.items || []);
      setRecentBookings(bkgRes.items || []);
      setCancellations(canRes.items || []);
      setRefunds(rfdRes.items || []);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!authenticated || principalType !== "staff") return;
    loadAll();
  }, [authenticated, principalType, loadAll]);

  const retrievePnr = async (pnrCode: string) => {
    const clean = pnrCode.trim().toUpperCase();
    if (!clean) return;
    setBusy(true);
    setBanner(null);
    try {
      const res = await apiFetch("/bookings/retrieve", {
        method: "POST",
        body: JSON.stringify({ pnr: clean }),
      });
      setActiveBooking(res);
      setPnrQuery(clean);
    } catch (err: any) {
      setActiveBooking(null);
      setBanner({ tone: "danger", text: err?.message || "Booking PNR not found" });
    } finally {
      setBusy(false);
    }
  };

  const handleResendTicket = async (ticketId: string) => {
    setBusy(true);
    setBanner(null);
    try {
      await apiFetch(`/tickets/${ticketId}/resend`, {
        method: "POST",
        body: JSON.stringify({ channel: "email" }),
      });
      setBanner({ tone: "success", text: tr("E-ticket delivery queued for passenger.") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Could not resend e-ticket" });
    } finally {
      setBusy(false);
    }
  };

  const handleOpenCancelPreview = async (itemId: string, seatLabel: string) => {
    setBusy(true);
    setBanner(null);
    try {
      const prev = await apiFetch(`/cancellations/${itemId}/preview`);
      setCancelPreview({ itemId, seatLabel, preview: prev });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Could not load cancellation policy preview" });
    } finally {
      setBusy(false);
    }
  };

  const handleCommitCancellation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cancelPreview) return;
    setBusy(true);
    setBanner(null);
    try {
      const res = await apiFetch(`/cancellations/${cancelPreview.itemId}/cancel`, {
        method: "POST",
        idempotencyKey: `care-cancel-${cancelPreview.itemId}-${Date.now()}`,
        body: JSON.stringify({ reason_code: cancelReason.trim() || "PASSENGER_REQUEST" }),
      });
      setCancelPreview(null);
      await loadAll();
      if (activeBooking?.pnr) {
        await retrievePnr(activeBooking.pnr);
      }
      setBanner({
        tone: "success",
        text: `${tr("Seat cancelled. Refundable amount")}: ${formatMoney(res.refundable_amount || 0, "USD")}`,
      });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Cancellation failed" });
    } finally {
      setBusy(false);
    }
  };

  if (!authenticated || principalType !== "staff") return null;

  if (!can("CUS", "view") && !can("CHG", "view")) {
    return (
      <Section title="Customer Care Desk">
        <TableEmpty message="This workspace requires Customer Support or Changes permissions." />
      </Section>
    );
  }

  const rate = Number(operator?.exchange_rate_khr || 4000);
  const filteredAccounts = accounts.filter((a) => {
    const q = accountSearch.trim().toLowerCase();
    if (!q) return true;
    return (
      String(a.full_name || "").toLowerCase().includes(q) ||
      String(a.email || "").toLowerCase().includes(q) ||
      String(a.phone || "").toLowerCase().includes(q)
    );
  });

  const pendingRefundCount = refunds.filter((r) => r.status === "requested").length;

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<Headphones className="h-5 w-5" />}
        title="Customer Care & Support Desk"
        subtitle="Instant PNR retrieval, e-ticket resend, policy cancellation previews, and passenger directory"
        action={
          <Button variant="outline" size="sm" onClick={loadAll} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            {tr("Refresh")}
          </Button>
        }
      />

      {/* Care KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Registered Travelers"
          value={accounts.length}
          subvalue="Verified Passenger Profiles"
          icon={<Users className="h-5 w-5" />}
          accent="primary"
        />
        <StatCard
          label="Recent Bookings"
          value={recentBookings.length}
          subvalue="Web, Mobile & Counter PNRs"
          icon={<Ticket className="h-5 w-5" />}
          accent="info"
        />
        <StatCard
          label="Cancellations"
          value={cancellations.length}
          subvalue="Policy-Evaluated Requests"
          icon={<Ban className="h-5 w-5" />}
          accent="warning"
        />
        <StatCard
          label="Pending Refunds"
          value={pendingRefundCount}
          subvalue="Awaiting Finance Approval"
          icon={<DollarSign className="h-5 w-5" />}
          accent={pendingRefundCount > 0 ? "warning" : "success"}
        />
      </div>

      {banner && (
        <div
          key={banner.text}
          ref={revealMessage}
          role="status"
          className={`khmer-safe rounded-xl border px-4 py-3 text-xs font-medium ${
            banner.tone === "success"
              ? "border-success/25 bg-success-soft text-success"
              : banner.tone === "danger"
                ? "border-danger/25 bg-danger-soft text-danger"
                : "border-info/25 bg-info-soft text-info"
          }`}
        >
          {banner.text}
        </div>
      )}

      {/* Main Split: PNR Retrieval & Actions (Left) + Recent PNRs & Directory (Right) */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="space-y-6 lg:col-span-7">
          <Section
            title="1. Booking PNR Lookup & Passenger Actions"
            description="Retrieve any booking by PNR to resend tickets or process voluntary cancellations"
          >
            <form
              onSubmit={(e) => {
                e.preventDefault();
                retrievePnr(pnrQuery);
              }}
              className="flex gap-2"
            >
              <Input
                value={pnrQuery}
                onChange={(e) => setPnrQuery(e.target.value.toUpperCase())}
                placeholder="Enter PNR (e.g. OB26121001)"
                className="font-mono"
              />
              <Button type="submit" variant="primary" disabled={busy || !pnrQuery.trim()}>
                <Search className="h-4 w-4" />
                {tr("Retrieve")}
              </Button>
            </form>

            {activeBooking && (
              <div className="mt-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-primary/25 bg-accent/40 p-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-base font-black text-primary">{activeBooking.pnr}</span>
                      <Badge tone={statusToTone(activeBooking.status)} dot>
                        {trStatus(activeBooking.status)}
                      </Badge>
                      <Badge tone="neutral">{String(activeBooking.channel || "web").toUpperCase()}</Badge>
                    </div>
                    <p className="mt-1 text-xs text-muted-fg">
                      {tr("Service Date")}:{" "}
                      <strong className="font-mono text-foreground">{activeBooking.origin_service_date}</strong> ·{" "}
                      {tr("Total")}:{" "}
                      <strong className="font-mono text-foreground">
                        {formatDualMoney(activeBooking.total || 0, rate)}
                      </strong>
                    </p>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => router.push(`/ops/bookings/${activeBooking.id}`)}
                  >
                    {tr("Full Record")}
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Button>
                </div>

                {/* Tickets & Entitlements */}
                <div className="space-y-2.5">
                  {(activeBooking.tickets || []).length === 0 ? (
                    <TableEmpty message="No tickets issued for this booking." />
                  ) : (
                    (activeBooking.tickets || []).map((tkt: any) => (
                      <div
                        key={tkt.id}
                        className="flex flex-col justify-between gap-3 rounded-xl border border-border bg-card p-4 sm:flex-row sm:items-center"
                      >
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-xs font-bold text-primary">{tkt.serial}</span>
                            <Badge tone={statusToTone(tkt.status)} dot>
                              {trStatus(tkt.status)}
                            </Badge>
                          </div>
                          <p className="khmer-safe mt-1 text-sm font-bold text-foreground">
                            {tkt.snapshot?.traveler_name || tr("Passenger")}
                          </p>
                          <p className="mt-0.5 text-xs text-muted-fg">
                            {tr("Seat")} <strong>{tkt.snapshot?.seat_label || "—"}</strong> ·{" "}
                            {tkt.snapshot?.from_station_code || ""} → {tkt.snapshot?.to_station_code || ""}
                          </p>
                        </div>

                        <div className="flex flex-wrap gap-2">
                          {tkt.status === "issued" && (
                            <>
                              <Button
                                size="sm"
                                variant="secondary"
                                disabled={busy}
                                onClick={() => handleResendTicket(tkt.id)}
                              >
                                <Send className="h-3.5 w-3.5" />
                                {tr("Resend Ticket")}
                              </Button>
                              <Button
                                size="sm"
                                variant="outline"
                                disabled={busy}
                                onClick={() =>
                                  handleOpenCancelPreview(tkt.item_id, tkt.snapshot?.seat_label || "Seat")
                                }
                              >
                                <Ban className="h-3.5 w-3.5 text-danger" />
                                {tr("Cancel Seat")}
                              </Button>
                            </>
                          )}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}
          </Section>

          {/* Recent Bookings Quick Click List */}
          <Section title="Recent Bookings Queue" description="Click any PNR to load passenger tickets and actions">
            {recentBookings.length === 0 ? (
              <TableEmpty message="No recent bookings found." />
            ) : (
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {recentBookings.slice(0, 10).map((b) => (
                  <button
                    key={b.id}
                    type="button"
                    onClick={() => retrievePnr(b.pnr)}
                    className="flex items-center justify-between rounded-xl border border-border bg-card px-3.5 py-2.5 text-left text-xs transition-colors hover:border-primary/50"
                  >
                    <div>
                      <p className="font-mono font-bold text-primary">{b.pnr}</p>
                      <p className="text-[11px] text-muted-fg">{b.origin_service_date}</p>
                    </div>
                    <div className="text-right">
                      <Badge tone={statusToTone(b.status)} dot>
                        {trStatus(b.status)}
                      </Badge>
                      <p className="mt-0.5 font-mono font-semibold text-foreground">
                        {formatMoney(b.total, b.currency)}
                      </p>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </Section>
        </div>

        {/* Right: Passenger Directory */}
        <Section
          title="2. Passenger Directory"
          description="Search registered traveler accounts by name, email, or phone"
          className="lg:col-span-5"
        >
          <div className="space-y-3">
            <Input
              value={accountSearch}
              onChange={(e) => setAccountSearch(e.target.value)}
              placeholder="Filter passengers by name, email, or phone..."
            />

            {filteredAccounts.length === 0 ? (
              <TableEmpty message="No matching passenger profiles." />
            ) : (
              <div className="max-h-[520px] space-y-2 overflow-y-auto pr-1">
                {filteredAccounts.slice(0, 20).map((acc) => (
                  <div
                    key={acc.id}
                    className="flex items-center justify-between gap-3 rounded-xl border border-border bg-card p-3 text-xs"
                  >
                    <div className="min-w-0">
                      <p className="khmer-safe truncate font-bold text-foreground">
                        {acc.full_name || acc.email || acc.phone}
                      </p>
                      {acc.email && (
                        <p className="flex items-center gap-1 truncate text-muted-fg">
                          <Mail className="h-3 w-3 shrink-0" />
                          {acc.email}
                        </p>
                      )}
                      {acc.phone && <p className="font-mono text-[11px] text-muted-fg">{acc.phone}</p>}
                    </div>
                    <Badge tone={acc.verified_at ? "success" : "neutral"} dot>
                      {acc.verified_at ? "Verified" : "Unverified"}
                    </Badge>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Section>
      </div>

      {/* Modal: Cancellation Policy Preview & Commit */}
      <Modal
        open={Boolean(cancelPreview)}
        onClose={() => setCancelPreview(null)}
        title={`Cancellation Policy Preview · ${cancelPreview?.seatLabel || ""}`}
      >
        {cancelPreview && (
          <form onSubmit={handleCommitCancellation} className="space-y-4">
            <div className="space-y-2 rounded-xl border border-border bg-muted/20 p-4 text-xs">
              <div className="flex justify-between">
                <span className="khmer-safe text-muted-fg">{tr("Policy Eligible")}</span>
                <Badge tone={cancelPreview.preview.eligible ? "success" : "danger"} dot>
                  {cancelPreview.preview.eligible ? "Eligible" : "Cutoff Passed"}
                </Badge>
              </div>
              <div className="flex justify-between">
                <span className="khmer-safe text-muted-fg">{tr("Cancellation Penalty")}</span>
                <span className="font-mono font-bold text-danger">
                  -{formatMoney(cancelPreview.preview.penalty || 0, "USD")}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="khmer-safe text-muted-fg">{tr("Retained Booking Fee")}</span>
                <span className="font-mono font-semibold text-foreground">
                  {formatMoney(cancelPreview.preview.retained_fee || 0, "USD")}
                </span>
              </div>
              <div className="flex justify-between border-t border-border pt-2 text-sm font-bold">
                <span className="khmer-safe text-foreground">{tr("Net Refundable Amount")}</span>
                <span className="font-mono text-success">
                  {formatMoney(cancelPreview.preview.refundable_amount || 0, "USD")}
                </span>
              </div>
            </div>

            <div>
              <FieldLabel required>Cancellation Reason</FieldLabel>
              <ChoiceInput
                allowOther
                value={cancelReason}
                onChange={setCancelReason}
                options={[
                  { value: "PASSENGER_REQUEST", label: "Passenger request" },
                  { value: "CHANGE_OF_PLANS", label: "Change of plans" },
                  { value: "ILLNESS", label: "Illness" },
                  { value: "BOOKED_BY_MISTAKE", label: "Booked by mistake" },
                ]}
              />
            </div>

            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => setCancelPreview(null)}>
                {tr("Cancel")}
              </Button>
              <Button
                type="submit"
                variant="primary"
                disabled={busy || !cancelPreview.preview.eligible || !cancelReason.trim()}
              >
                <CheckCircle2 className="h-4 w-4" />
                {tr("Confirm Cancellation")}
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
