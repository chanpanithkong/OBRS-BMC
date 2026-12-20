/** When a row action makes sense, and the question to ask before one that cannot simply be undone. */
interface ActionRule {
  /** The server refuses the action in any other state, so the button is not shown */
  when?: (row: any, rows: any[]) => boolean;
  confirm?: string;
  /** For actions that switch something on and off */
  label?: (row: any) => string;
}

const inStatus = (...allowed: string[]) => (row: any) => allowed.includes(row.status);
const liveSession = (row: any) => !row.revoked_at && new Date(row.expires_at).getTime() > Date.now();

/** Keys are "<list>.<action id>" from the catalog. Statuses follow Appendix H of the SRS. */
const RULES: Record<string, ActionRule> = {
  "operators.suspend": { label: (r) => (r.sales_enabled ? "Suspend Sales" : "Resume Sales") },
  "staff.disable": { label: (r) => (r.enabled ? "Disable Account" : "Enable Account") },
  "sessions.rotate": { when: liveSession, confirm: "The person must sign in again if their device does not get the new token." },
  "sessions.logout": { when: liveSession, confirm: "This person is signed out on that device right away." },
  "routes.publish": { when: (r) => !r.active, confirm: "After publishing, the stops of this route can no longer be changed." },
  "layouts.publish": { when: (r) => !r.published, confirm: "After publishing, the seats of this layout can no longer be changed." },
  "vehicles.retire": {
    label: (r) => (r.available ? "Retire Vehicle" : "Return to Service"),
    confirm: "This changes whether the vehicle can be used for departures.",
  },
  "trips.publish": { when: inStatus("draft"), confirm: "Passengers can buy tickets for this departure as soon as it is published." },
  "trips.cancel": { when: inStatus("published") },
  "holds.release": { when: inStatus("active"), confirm: "The seats go back on sale, and an unpaid booking on them ends." },
  "holds.expire": { when: inStatus("active"), confirm: "The seats go back on sale, and an unpaid booking on them ends." },
  "accounts.verify": { when: (r) => !r.verified_at, confirm: "Only do this after checking that the contact belongs to this passenger." },
  "bookings.confirm": { when: inStatus("pending"), confirm: "Tickets are issued for this booking." },
  "booking-items.cancel_item": { when: (r) => r.item_state === "active" },
  "reconciliation-cases.resolve": { when: inStatus("open", "investigating") },
  "tickets.reissue": { when: inStatus("issued"), confirm: "The old QR code stops working. The passenger must use the new ticket." },
  "ticket-tokens.verify": { when: (r) => r.active },
  "delivery-attempts.resend": { confirm: "The ticket is sent to the passenger again." },
  "exchanges.exchange": { when: inStatus("proposed", "secured"), confirm: "The passenger moves to the new seat and the old ticket stops working." },
  "refunds.approve": { when: inStatus("requested"), confirm: "You approve paying this money back to the passenger." },
  "refunds.submit": { when: inStatus("approved"), confirm: "The payout is sent to the bank." },
  "refunds.confirm-paid": { when: inStatus("submitted") },
  "incidents.announce": { when: inStatus("open"), confirm: "The passengers of this departure get a message." },
  "swaps.apply": { when: inStatus("draft", "frozen"), confirm: "Passengers are moved to the new vehicle and get new tickets." },
  "notices.dispatch": { confirm: "The passengers of this departure get a message." },
  "shifts.close": { when: inStatus("open") },
  "cash-movements.reverse": {
    when: (r, rows) => r.movement_type !== "REVERSAL" && !r.reversal_of && !rows.some((x) => x.reversal_of === r.id),
  },
  "closings.review": { when: (r) => r.variance_flagged && !r.reviewed_by },
  "journal-exports.export": { confirm: "This entry is sent to the accounting system again." },
  "messages.dispatch": { when: (r) => r.delivery_state !== "sent" },
  "imports.validate": { when: inStatus("staged") },
  "imports.commit": { when: inStatus("validated"), confirm: "All rows of this file are added to the system." },
};

export const actionAllowed = (slug: string, id: string, row: any, rows: any[]): boolean =>
  RULES[`${slug}.${id}`]?.when?.(row, rows) ?? true;

export const actionConfirm = (slug: string, id: string): string | undefined => RULES[`${slug}.${id}`]?.confirm;

export const actionLabel = (slug: string, id: string, row: any, fallback: string): string =>
  RULES[`${slug}.${id}`]?.label?.(row) ?? fallback;
