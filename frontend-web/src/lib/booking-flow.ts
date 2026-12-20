/** What the passenger has chosen so far. It lives in sessionStorage between the booking screens. */
export interface CartLeg {
  trip_id: string;
  from_call_id: string;
  to_call_id: string;
  layout_revision: number;
  service_code: string;
  orig: string;
  dest: string;
  date: string;
  seats: { seat_id: string; seat_label: string; seat_class: string }[];
}

export interface Cart extends CartLeg {
  return_leg?: CartLeg;
  promo_code?: string;
}

export const CART_KEY = "obrs_cart";
export const CHECKOUT_KEY = "obrs_checkout";
const OUTBOUND_KEY = "obrs_outbound_leg";
const RETURN_TRIP_KEY = "obrs_return_trip";

export const cartLegs = (cart: Cart): CartLeg[] => (cart.return_leg ? [cart, cart.return_leg] : [cart]);

function read<T>(key: string): T | null {
  if (typeof window === "undefined") return null;
  try {
    return JSON.parse(window.sessionStorage.getItem(key) || "null");
  } catch {
    return null;
  }
}

function write(key: string, value: unknown): void {
  if (typeof window === "undefined") return;
  if (value == null) window.sessionStorage.removeItem(key);
  else window.sessionStorage.setItem(key, JSON.stringify(value));
}

export const readCart = () => read<Cart>(CART_KEY);
export const saveCart = (cart: Cart) => write(CART_KEY, cart);
export const readCheckout = () => read<any>(CHECKOUT_KEY);
export const saveCheckout = (checkout: unknown) => write(CHECKOUT_KEY, checkout);
export const saveLastBooking = (booking: unknown) => write("obrs_last_booking", booking);

/** Seats-page address of the chosen return bus, kept while the outbound seats are being picked. */
export const readReturnTrip = () => read<string>(RETURN_TRIP_KEY);
export const saveReturnTrip = (query: string | null) => write(RETURN_TRIP_KEY, query);
export const readOutboundLeg = () => read<CartLeg>(OUTBOUND_KEY);
export const saveOutboundLeg = (leg: CartLeg | null) => write(OUTBOUND_KEY, leg);

/** Query string that opens the seats page for one search result. */
export function seatsQuery(trip: any, travelers: string, extra: Record<string, string> = {}): string {
  return new URLSearchParams({
    trip_id: trip.trip_id,
    from_call_id: trip.from_call_id,
    to_call_id: trip.to_call_id,
    pax: travelers,
    date: trip.pickup_local_date,
    svc: trip.service_code,
    orig: trip.from_station_code,
    dest: trip.to_station_code,
    ...extra,
  }).toString();
}

/** "VIP" stays; "STANDARD" becomes "Standard". */
export const seatClassName = (code: string) =>
  code.length <= 3 ? code : code.charAt(0).toUpperCase() + code.slice(1).toLowerCase();

/** After a change the old ticket stays on record for staff, but it no longer boards, so passengers do not see it. */
export const currentTickets = (booking: any): any[] =>
  (booking?.tickets || []).filter((t: any) => t.status !== "superseded");

/** Tickets that can still be changed or cancelled. One already used to board cannot, unless that bus was cancelled. */
export const changeableItems = (booking: any): any[] =>
  (booking?.items || []).filter(
    (i: any) =>
      i.item_state === "active" &&
      (i.trip_status === "cancelled" ||
        !(booking.tickets || []).some((t: any) => t.item_id === i.id && t.status === "boarded"))
  );
