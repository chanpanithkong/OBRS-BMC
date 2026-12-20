"""Core SRS Section 10.4 & Section 13 Transactional Domain Algorithms (M01 - M15)."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import conflict, forbidden, not_found, unprocessable
from app.core.security import ensure_utc, generate_opaque_ticket_token, sha256_hex, utc_now
from app.models import (
    Account,
    Artifact,
    BoardingEvent,
    Booking,
    BookingEvent,
    BookingItem,
    Calendar,
    CalendarException,
    Cancellation,
    CashMovement,
    Closing,
    Contact,
    CounterSale,
    DeliveryAttempt,
    DeviceAssignment,
    Distance,
    Exchange,
    FareRule,
    FeeRule,
    Hold,
    HoldItem,
    Incident,
    InventoryEvent,
    Layout,
    LegInventory,
    Manifest,
    Message,
    Notice,
    Operator,
    PaymentIntent,
    Policy,
    Preference,
    Promotion,
    ProviderEvent,
    Quote,
    Reaccommodation,
    ReconciliationCase,
    Refund,
    Restriction,
    Route,
    Scan,
    Seat,
    Settlement,
    Shift,
    Station,
    TaxRule,
    StopCall,
    Swap,
    Ticket,
    TicketToken,
    Traveler,
    Trip,
    TripCall,
    Vehicle,
)
from app.services.common import (
    check_idempotency,
    generate_unique_pnr,
    next_document_number,
    post_balanced_journal,
    record_audit_event,
    save_idempotency,
    serialize_model,
    transition_doc_status,
)
from app.services.pdf_service import render_ticket_pdf
from app.services.storage_service import put_private_object

WEEKDAY_TOKENS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]


async def get_ordered_route_calls(db: AsyncSession, route_id: uuid.UUID) -> list[StopCall]:
    return list(
        (
            await db.execute(
                select(StopCall).where(StopCall.route_id == route_id).order_by(StopCall.ordinal.asc())
            )
        ).scalars().all()
    )


async def resolve_call_ordinals(
    db: AsyncSession, route_id: uuid.UUID, from_call_id: uuid.UUID, to_call_id: uuid.UUID
) -> tuple[StopCall, StopCall, list[int]]:
    calls = await get_ordered_route_calls(db, route_id)
    by_id = {c.id: c for c in calls}
    c_from = by_id.get(from_call_id)
    c_to = by_id.get(to_call_id)
    if not c_from or not c_to:
        raise unprocessable("INVALID_STOP_CALL", "Selected stop occurrence does not belong to trip route")
    if c_from.ordinal >= c_to.ordinal:
        raise unprocessable("INVALID_STOP_ORDER", "Destination occurrence must follow pickup occurrence")
    if not c_from.pickup:
        raise unprocessable("PICKUP_NOT_ALLOWED", "Selected origin occurrence is drop-off only")
    if not c_to.dropoff:
        raise unprocessable("DROPOFF_NOT_ALLOWED", "Selected destination occurrence is pickup only")
    # Consecutive leg numbers consumed by [c_from.ordinal, c_to.ordinal)
    # Using index positions 1..N-1 among ordered calls so any ordinal numbering stays contiguous
    idx_map = {c.id: i + 1 for i, c in enumerate(calls)}
    start_idx = idx_map[from_call_id]
    end_idx = idx_map[to_call_id]
    legs = list(range(start_idx, end_idx))
    return c_from, c_to, legs


async def generate_calendar_dates(db: AsyncSession, cal: Calendar) -> list[date]:
    """FR-025, FR-026, FR-027: Materialize operating dates applying single-date exceptions."""
    if cal.valid_to < cal.valid_from:
        raise unprocessable("INVALID_DATE_RANGE", "Calendar valid_to cannot precede valid_from")
    enabled_days = {w.strip().upper()[:3] for w in cal.weekdays.split(",") if w.strip()}
    excs = {
        e.service_date: e.operates
        for e in (
            await db.execute(select(CalendarException).where(CalendarException.calendar_id == cal.id))
        ).scalars().all()
    }
    dates: list[date] = []
    cur = cal.valid_from
    while cur <= cal.valid_to:
        tok = WEEKDAY_TOKENS[cur.weekday()]
        if cur in excs:
            if excs[cur]:
                dates.append(cur)
        elif tok in enabled_days:
            dates.append(cur)
        cur += timedelta(days=1)
    return dates


async def publish_trip_service(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    actor_ref: str,
    trip: Trip,
) -> Trip:
    """FR-029..FR-032, WF-02: Validate vehicle, capacity, non-overlapping schedule, monotonic calls & distances, then materialize leg_inventory."""
    if trip.status != "draft":
        transition_doc_status(trip, "published")

    if not trip.vehicle_id:
        raise unprocessable("MISSING_VEHICLE", "Cannot publish a departure without an assigned vehicle")

    veh = (
        await db.execute(select(Vehicle).where(Vehicle.id == trip.vehicle_id, Vehicle.tenant_id == tenant_id))
    ).scalar_one_or_none()
    if not veh or not veh.available:
        raise conflict("VEHICLE_UNAVAILABLE", "Assigned vehicle is unavailable")

    layout = (
        await db.execute(select(Layout).where(Layout.id == trip.layout_id, Layout.tenant_id == tenant_id))
    ).scalar_one_or_none()
    if not layout:
        raise unprocessable("MISSING_LAYOUT", "Trip layout not found")

    sellable_seats = (
        await db.execute(
            select(Seat).where(Seat.layout_id == layout.id, Seat.sellable.is_(True))
        )
    ).scalars().all()
    if not sellable_seats:
        raise unprocessable("EMPTY_LAYOUT", "Assigned layout has zero sellable seats")
    # FR-021 / AC-021: Validate vehicle capacity against assigned layout
    if veh.capacity < len(sellable_seats):
        raise conflict(
            "CAPACITY_MISMATCH",
            f"Vehicle capacity ({veh.capacity}) is smaller than layout sellable seats ({len(sellable_seats)})",
        )

    # FR-030 / AC-030: Prevent simultaneous vehicle assignments
    overlapping = (
        await db.execute(
            select(Trip).where(
                Trip.tenant_id == tenant_id,
                Trip.vehicle_id == veh.id,
                Trip.id != trip.id,
                Trip.status.in_(["published", "boarding", "departed"]),
                Trip.scheduled_start < trip.scheduled_end,
                Trip.scheduled_end > trip.scheduled_start,
            )
        )
    ).scalars().first()
    if overlapping:
        raise conflict(
            "VEHICLE_CONFLICT",
            f"Vehicle {veh.fleet_no} is already assigned to overlapping service {overlapping.service_code}",
        )

    # Validate route calls, leg distances (FR-015, FR-016), and trip_calls (FR-031, FR-032)
    calls = await get_ordered_route_calls(db, trip.route_id)
    if len(calls) < 2:
        raise unprocessable("INSUFFICIENT_STOPS", "Route requires at least two ordered stop calls")

    for i in range(len(calls) - 1):
        dist = (
            await db.execute(
                select(Distance).where(
                    Distance.start_call_id == calls[i].id,
                    Distance.end_call_id == calls[i + 1].id,
                )
            )
        ).scalar_one_or_none()
        if dist is None:
            raise unprocessable("MISSING_DISTANCE", "Every consecutive route leg requires a distance (FR-015)")
        if dist.distance_km <= Decimal("0"):
            raise unprocessable("NONPOSITIVE_DISTANCE", "Route leg distance must be strictly positive")

    tcs_by_call = {
        tc.call_id: tc
        for tc in (await db.execute(select(TripCall).where(TripCall.trip_id == trip.id))).scalars().all()
    }
    if len(tcs_by_call) < len(calls):
        raise unprocessable("INCOMPLETE_TIMETABLE", "Every route stop call must have a scheduled trip_call")

    prev_dep: datetime | None = None
    for c in calls:
        tc = tcs_by_call[c.id]
        arr = ensure_utc(tc.arrival_at)
        dep = ensure_utc(tc.departure_at)
        if not arr or not dep or dep < arr:
            raise unprocessable(
                "INVALID_STOP_TIMING",
                "Stop departure cannot be earlier than stop arrival (FR-032)",
            )
        if prev_dep is not None and arr < prev_dep:
            raise unprocessable(
                "NON_MONOTONIC_TIMETABLE",
                "Downstream stop arrival cannot precede upstream stop departure (FR-031)",
            )
        prev_dep = dep

    transition_doc_status(trip, "published")

    # Materialize physical seat-leg inventory once per published trip (WF-02, NFR-32)
    existing_inv = (
        await db.execute(select(LegInventory.id).where(LegInventory.trip_id == trip.id).limit(1))
    ).scalar_one_or_none()
    if not existing_inv:
        num_legs = len(calls) - 1
        for seat in sellable_seats:
            for leg_no in range(1, num_legs + 1):
                db.add(
                    LegInventory(
                        tenant_id=tenant_id,
                        created_by=actor_ref,
                        trip_id=trip.id,
                        seat_id=seat.id,
                        leg_no=leg_no,
                        state_code="free",
                        version=1,
                    )
                )

    # Apply any pre-configured seat restrictions
    restrictions = (
        await db.execute(
            select(Restriction).where(Restriction.trip_id == trip.id, Restriction.state_code == "active")
        )
    ).scalars().all()
    await db.flush()
    for rst in restrictions:
        _, _, r_legs = await resolve_call_ordinals(db, trip.route_id, rst.from_call_id, rst.to_call_id)
        inv_cells = (
            await db.execute(
                select(LegInventory).where(
                    LegInventory.trip_id == trip.id,
                    LegInventory.seat_id == rst.seat_id,
                    LegInventory.leg_no.in_(r_legs),
                )
            )
        ).scalars().all()
        for cell in inv_cells:
            if cell.state_code == "free":
                cell.state_code = "blocked"
                cell.version += 1

    await record_audit_event(
        db,
        tenant_id,
        actor_ref,
        "TRIP_PUBLISHED",
        f"trip:{trip.id}",
        f"Published service {trip.service_code}",
    )
    await db.flush()
    return trip


async def select_effective_fare(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    route_id: uuid.UUID,
    from_call_id: uuid.UUID,
    to_call_id: uuid.UUID,
    seat_class: str,
    service_date: date,
    currency: str,
) -> FareRule:
    """FR-035 & FR-036: Select effective segment/class fare on service_date; reject unresolved equal-priority ambiguity."""
    rules = (
        await db.execute(
            select(FareRule).where(
                FareRule.tenant_id == tenant_id,
                FareRule.route_id == route_id,
                FareRule.start_call_id == from_call_id,
                FareRule.end_call_id == to_call_id,
                FareRule.seat_class == seat_class,
                FareRule.currency == currency,
                FareRule.valid_from <= service_date,
            )
        )
    ).scalars().all()
    if not rules:
        raise not_found("FARE_NOT_FOUND", f"No {seat_class} fare is published for this segment and date")

    # Sort by latest valid_from, then highest priority
    max_date = max(r.valid_from for r in rules)
    latest_rules = [r for r in rules if r.valid_from == max_date]
    max_prio = max(r.priority for r in latest_rules)
    winners = [r for r in latest_rules if r.priority == max_prio]
    if len(winners) > 1:
        raise conflict(
            "AMBIGUOUS_FARE_RULE",
            "Competing equally specific fare rules share identical priority and effective date (FR-036)",
        )
    return winners[0]


def quoted_item_fare(quote: Quote, seat_class: str) -> Decimal:
    """Net fare one traveler pays for a seat class under this quote, before booking fees and tax."""
    fb = quote.fare_breakdown or {}
    by_class = fb.get("net_fare_by_class") or {}
    if seat_class in by_class:
        return Decimal(str(by_class[seat_class])).quantize(Decimal("0.01"))
    fallback = (quote.amount - Decimal(str(fb.get("fees_total", "0")))) / max(int(fb.get("traveler_count", 1)), 1)
    return Decimal(str(fb.get("net_unit_fare", fallback))).quantize(Decimal("0.01"))


def _quoted_seat_classes(quote: Quote, count: int) -> list[str]:
    fb = quote.fare_breakdown or {}
    return sorted(fb.get("seat_classes") or [str(fb.get("seat_class") or "STANDARD")] * count)


async def create_price_quote(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    actor_ref: str,
    trip_id: uuid.UUID,
    from_call_id: uuid.UUID,
    to_call_id: uuid.UUID,
    traveler_count: int = 1,
    seat_class: str = "STANDARD",
    currency: str = "USD",
    promo_code: str | None = None,
    traveler_categories: list[str] | None = None,
    now: datetime | None = None,
    seat_classes: list[str] | None = None,
) -> Quote:
    """FR-035..FR-043: Compute itemized quote bound to itinerary, traveler mix, currency, and expiry."""
    eff_now = now or utc_now()
    if traveler_count <= 0 or traveler_count > 50:
        raise unprocessable("INVALID_TRAVELER_COUNT", "Traveler count must be between 1 and 50")
    # One class per traveler, so a group mixing VIP and standard seats pays each seat's own fare
    classes = [str(c).strip().upper() for c in (seat_classes or [seat_class] * traveler_count)]
    if len(classes) != traveler_count:
        raise unprocessable("SEAT_CLASS_MISMATCH", "seat_classes must name one class per traveler")
    seat_class = classes[0]

    trip = (
        await db.execute(select(Trip).where(Trip.id == trip_id, Trip.tenant_id == tenant_id))
    ).scalar_one_or_none()
    if not trip:
        raise not_found("TRIP_NOT_FOUND", "Trip not found")

    await resolve_call_ordinals(db, trip.route_id, from_call_id, to_call_id)
    op = (await db.execute(select(Operator).where(Operator.id == tenant_id))).scalar_one()

    class_rules = {
        c: await select_effective_fare(
            db, tenant_id, trip.route_id, from_call_id, to_call_id, c, trip.service_date, currency
        )
        for c in sorted(set(classes))
    }
    fare_rule = class_rules[seat_class]
    class_fares = {c: Decimal(str(r.fare)).quantize(Decimal("0.01")) for c, r in class_rules.items()}
    unit_fare = class_fares[seat_class]
    gross_fare = sum((class_fares[c] for c in classes), Decimal("0.00"))

    unit_discount = Decimal("0.00")
    applied_promo: Promotion | None = None
    if promo_code:
        promo = (
            await db.execute(
                select(Promotion).where(
                    Promotion.tenant_id == tenant_id,
                    Promotion.promo_code == promo_code.strip().upper(),
                )
            )
        ).scalar_one_or_none()
        if not promo:
            raise unprocessable("INVALID_PROMO_CODE", f"Promotion '{promo_code}' not found")
        if (ensure_utc(promo.valid_to) or eff_now) <= eff_now:
            raise conflict("PROMO_EXPIRED", "Promotion has expired")
        if promo.redeemed_count + traveler_count > promo.max_uses:
            raise conflict("PROMO_CEILING_EXCEEDED", "Promotion redemption ceiling reached")
        unit_discount = Decimal(str(promo.discount)).quantize(Decimal("0.01"))
        applied_promo = promo

    net_by_class = {c: max(f - unit_discount, Decimal("0.00")) for c, f in class_fares.items()}
    unit_discount = min(unit_discount, unit_fare)
    discount_total = sum((class_fares[c] - net_by_class[c] for c in classes), Decimal("0.00"))
    net_fare = (gross_fare - discount_total).quantize(Decimal("0.01"))
    net_unit_fare = (unit_fare - unit_discount).quantize(Decimal("0.01"))

    # FR-039 & FR-040: Per-booking vs per-passenger fee rules & snapshotted refundability
    fee_rules = (
        await db.execute(
            select(FeeRule).where(
                FeeRule.tenant_id == tenant_id,
                FeeRule.currency == currency,
                FeeRule.active.is_(True),
            )
        )
    ).scalars().all()
    fee_total = Decimal("0.00")
    fee_lines: list[dict[str, Any]] = []
    any_fee_refundable = False
    for fr in fee_rules:
        amt = (
            Decimal(str(fr.fee)).quantize(Decimal("0.01"))
            if fr.fee_basis == "per_booking"
            else (Decimal(str(fr.fee)) * Decimal(traveler_count)).quantize(Decimal("0.01"))
        )
        fee_total += amt
        if fr.refundable:
            any_fee_refundable = True
        fee_lines.append(
            {
                "fee_rule_id": str(fr.id),
                "basis": fr.fee_basis,
                "amount": str(amt),
                "refundable": bool(fr.refundable),
            }
        )

    # SRS Section 10: Resolve effective-dated TaxRule for trip.service_date (fallback to operator.tax_rate_pct)
    tax_rules = (
        await db.execute(
            select(TaxRule)
            .where(
                TaxRule.tenant_id == tenant_id,
                TaxRule.operator_id == op.id,
                TaxRule.active.is_(True),
                TaxRule.effective_from <= trip.service_date,
            )
            .order_by(TaxRule.effective_from.desc())
        )
    ).scalars().all()
    active_tax_rule = next(
        (tr for tr in tax_rules if tr.effective_to is None or tr.effective_to >= trip.service_date),
        None,
    )
    tax_pct = Decimal(str(active_tax_rule.rate_pct)) if active_tax_rule else Decimal(str(op.tax_rate_pct or "0"))
    tax_total = ((net_fare * tax_pct) / Decimal("100")).quantize(Decimal("0.01"))
    payable_total = (net_fare + fee_total + tax_total).quantize(Decimal("0.01"))
    rate_khr = Decimal(str(op.exchange_rate_khr or settings.DEFAULT_EXCHANGE_RATE_KHR))
    khr_equiv = (
        (payable_total * rate_khr).quantize(Decimal("1"))
        if currency == "USD"
        else payable_total.quantize(Decimal("1"))
    )
    expires_at = eff_now + timedelta(seconds=int(op.hold_ttl_seconds or settings.HOLD_TTL_SECONDS))

    cats = traveler_categories or ["ADULT"] * traveler_count
    breakdown = {
        "traveler_count": traveler_count,
        "traveler_categories": cats,
        "seat_class": seat_class,
        "seat_classes": classes,
        "fare_by_class": {c: str(f) for c, f in class_fares.items()},
        "net_fare_by_class": {c: str(f) for c, f in net_by_class.items()},
        "currency": currency,
        "unit_fare": str(unit_fare),
        "unit_discount": str(unit_discount),
        "net_unit_fare": str(net_unit_fare),
        "gross_fare": str(gross_fare),
        "discount_total": str(discount_total),
        "net_fare": str(net_fare),
        "fees_total": str(fee_total),
        "fee_refundable": any_fee_refundable,
        "fee_lines": fee_lines,
        "tax_rate_pct": str(tax_pct.quantize(Decimal("0.01"))),
        "tax_total": str(tax_total),
        "tax_rule_id": str(active_tax_rule.id) if active_tax_rule else None,
        "tax_code": active_tax_rule.tax_code if active_tax_rule else "OPERATOR_DEFAULT",
        "payable_total": str(payable_total),
        "rate_snapshot_khr": str(rate_khr.quantize(Decimal("0.01"))),
        "khr_equivalent": str(khr_equiv),
        "promo_code": applied_promo.promo_code if applied_promo else None,
        "promo_id": str(applied_promo.id) if applied_promo else None,
    }
    snapshot = {
        "trip_id": str(trip.id),
        "service_code": trip.service_code,
        "service_date": trip.service_date.isoformat(),
        "from_call_id": str(from_call_id),
        "to_call_id": str(to_call_id),
        "fare_rule_id": str(fare_rule.id),
        "quoted_at": eff_now.isoformat(),
        "expires_at": expires_at.isoformat(),
    }

    quote = Quote(
        tenant_id=tenant_id,
        created_by=actor_ref,
        trip_id=trip.id,
        from_call_id=from_call_id,
        to_call_id=to_call_id,
        amount=payable_total,
        currency=currency,
        expires_at=expires_at,
        fare_breakdown=breakdown,
        snapshot=snapshot,
    )
    db.add(quote)
    await db.flush()
    return quote


async def acquire_seat_hold(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    actor_ref: str,
    owner_ref: str,
    owner_kind: str,
    trip_id: uuid.UUID,
    quote_id: uuid.UUID,
    selections: list[dict[str, Any]],
    layout_revision: int | None = None,
    operation_key: str | None = None,
    now: datetime | None = None,
) -> Hold:
    """FR-044..FR-051, WF-03, Section 10.4: Atomic multi-seat multi-leg hold acquisition."""
    eff_now = now or utc_now()
    op = (await db.execute(select(Operator).where(Operator.id == tenant_id))).scalar_one()
    # FR-002 / AC-002: Suspend new sales independently of existing travel
    if not op.sales_enabled:
        raise conflict("OPERATOR_SALES_SUSPENDED", "New sales are currently suspended for this operator")

    trip = (
        await db.execute(select(Trip).where(Trip.id == trip_id, Trip.tenant_id == tenant_id))
    ).scalar_one_or_none()
    if not trip or trip.status != "published":
        raise conflict("TRIP_NOT_PUBLISHED", "Trip is not open for public sale")
    # FR-107 / AC-107: Pause affected sales during vehicle swap reconciliation
    if trip.sales_paused:
        raise conflict("SWAP_IN_PROGRESS", "Sales on this departure are paused during vehicle swap reconciliation")

    layout = (await db.execute(select(Layout).where(Layout.id == trip.layout_id))).scalar_one()
    if layout_revision is not None and layout.revision != int(layout_revision):
        raise conflict("STALE_LAYOUT", f"Trip uses layout revision {layout.revision}, requested {layout_revision}")

    quote = (
        await db.execute(select(Quote).where(Quote.id == quote_id, Quote.tenant_id == tenant_id))
    ).scalar_one_or_none()
    if not quote or quote.trip_id != trip.id:
        raise unprocessable("INVALID_QUOTE", "Quote does not match selected departure")
    if (ensure_utc(quote.expires_at) or eff_now) <= eff_now:
        raise conflict("QUOTE_EXPIRED", "Quote has expired; please accept a refreshed quote")

    if not selections:
        raise unprocessable("EMPTY_SELECTION", "At least one seat must be selected")

    expected_pax = int(quote.fare_breakdown.get("traveler_count", len(selections)))
    if expected_pax != len(selections):
        raise conflict(
            "QUOTE_PAX_MISMATCH",
            f"Quote binds {expected_pax} traveler(s), but {len(selections)} seat(s) were requested (FR-041)",
        )

    # Expand ranges into (seat_id, leg_no) and reject overlapping duplicate selections (FR-048, FR-049)
    expanded_claims: list[tuple[uuid.UUID, int]] = []
    seen_claims: set[tuple[uuid.UUID, int]] = set()
    chosen_classes: list[str] = []

    # A departed pickup is never sold, whatever the timetable status says (FR-033)
    boarding = (
        await db.execute(
            select(TripCall).where(TripCall.trip_id == trip.id, TripCall.call_id == quote.from_call_id)
        )
    ).scalar_one_or_none()
    departs_at = ensure_utc((boarding.revised_departure or boarding.departure_at) if boarding else trip.scheduled_start)
    if departs_at and departs_at <= eff_now:
        raise conflict("TRIP_DEPARTED", "This departure has already left the selected boarding stop")
    parsed_items: list[tuple[uuid.UUID, uuid.UUID, uuid.UUID, str]] = []

    for idx, sel in enumerate(selections):
        seat_id = uuid.UUID(str(sel["seat_id"]))
        f_call = uuid.UUID(str(sel.get("from_call_id") or quote.from_call_id))
        t_call = uuid.UUID(str(sel.get("to_call_id") or quote.to_call_id))
        # The quote priced exactly one segment; a different range would be travel nobody paid for (FR-041)
        if f_call != quote.from_call_id or t_call != quote.to_call_id:
            raise conflict("QUOTE_SEGMENT_MISMATCH", "Selected stops differ from the quoted itinerary (FR-041)")
        t_ref = str(sel.get("traveler_ref") or f"T{idx + 1}")

        seat = (
            await db.execute(
                select(Seat).where(Seat.id == seat_id, Seat.layout_id == layout.id, Seat.sellable.is_(True))
            )
        ).scalar_one_or_none()
        if not seat:
            raise unprocessable("INVALID_SEAT", f"Seat {seat_id} is not a sellable seat on layout {layout.layout_code}")

        chosen_classes.append(str(seat.seat_class).upper())

        _, _, legs = await resolve_call_ordinals(db, trip.route_id, f_call, t_call)
        for ln in legs:
            pair = (seat_id, ln)
            if pair in seen_claims:
                raise conflict(
                    "DUPLICATE_SELECTION",
                    "Overlapping duplicate seat-leg selection in hold request (FR-049)",
                )
            seen_claims.add(pair)
            expanded_claims.append(pair)
        parsed_items.append((seat_id, f_call, t_call, t_ref))

    if sorted(chosen_classes) != _quoted_seat_classes(quote, expected_pax):
        raise conflict(
            "QUOTE_CLASS_MISMATCH",
            "Selected seats are not of the quoted class; request a new price for these seats (FR-035)",
        )

    # Stable lock ordering by (str(seat_id), leg_no) to prevent deadlocks (Section 10.4)
    expanded_claims.sort(key=lambda x: (str(x[0]), x[1]))

    locked_cells: list[LegInventory] = []
    unavailable_details: list[dict[str, Any]] = []

    for seat_id, leg_no in expanded_claims:
        cell = (
            await db.execute(
                select(LegInventory)
                .where(
                    LegInventory.trip_id == trip.id,
                    LegInventory.seat_id == seat_id,
                    LegInventory.leg_no == leg_no,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if cell is None:
            cell = LegInventory(
                tenant_id=tenant_id,
                created_by=actor_ref,
                trip_id=trip.id,
                seat_id=seat_id,
                leg_no=leg_no,
                state_code="free",
                version=1,
            )
            db.add(cell)
            await db.flush()

        # Reconcile lazily expired holds strictly owned by that hold (FR-047, FR-051)
        if cell.state_code == "held" and cell.hold_id is not None:
            prior_hold = (
                await db.execute(select(Hold).where(Hold.id == cell.hold_id).with_for_update())
            ).scalar_one_or_none()
            if prior_hold and (
                prior_hold.status in ("expired", "released")
                or (ensure_utc(prior_hold.expires_at) or eff_now) <= eff_now
            ):
                if prior_hold.status == "active":
                    prior_hold.status = "expired"
                    prior_hold.released_at = eff_now
                    prior_hold.row_version += 1
                cell.state_code = "free"
                cell.hold_id = None
                cell.version += 1
                db.add(
                    InventoryEvent(
                        tenant_id=tenant_id,
                        created_by="system:expiry",
                        hold_id=prior_hold.id if prior_hold else None,
                        trip_id=trip.id,
                        seat_id=seat_id,
                        leg_no=leg_no,
                        event_code="EXPIRED_RELEASE",
                        occurred_at=eff_now,
                    )
                )

        if cell.state_code != "free":
            unavailable_details.append({"seat_id": str(seat_id), "leg_no": leg_no, "state": cell.state_code})
        else:
            locked_cells.append(cell)

    if unavailable_details:
        raise conflict(
            "SEAT_UNAVAILABLE",
            "One or more requested seat-legs are unavailable; zero seats were held (FR-046)",
            {"unavailable": unavailable_details},
        )

    hold_doc_no = await next_document_number(db, tenant_id, "HLD", eff_now.year)
    hold_expires = eff_now + timedelta(seconds=int(op.hold_ttl_seconds or settings.HOLD_TTL_SECONDS))
    hold = Hold(
        tenant_id=tenant_id,
        created_by=actor_ref,
        doc_number=hold_doc_no,
        status="active",
        trip_id=trip.id,
        quote_id=quote.id,
        owner_ref=owner_ref,
        owner_kind=owner_kind,
        expires_at=hold_expires,
    )
    db.add(hold)
    await db.flush()

    for seat_id, f_call, t_call, t_ref in parsed_items:
        db.add(
            HoldItem(
                tenant_id=tenant_id,
                created_by=actor_ref,
                hold_id=hold.id,
                seat_id=seat_id,
                from_call_id=f_call,
                to_call_id=t_call,
                traveler_ref=t_ref,
            )
        )

    for cell in locked_cells:
        cell.state_code = "held"
        cell.hold_id = hold.id
        cell.version += 1
        db.add(
            InventoryEvent(
                tenant_id=tenant_id,
                created_by=actor_ref,
                hold_id=hold.id,
                trip_id=trip.id,
                seat_id=cell.seat_id,
                leg_no=cell.leg_no,
                event_code="ALLOCATED",
                occurred_at=eff_now,
            )
        )

    await db.flush()
    return hold


async def release_or_expire_hold(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    actor_ref: str,
    hold: Hold,
    target_status: str,  # "released" | "expired"
    now: datetime | None = None,
) -> Hold:
    """FR-050, FR-051: Release ONLY inventory still owned by this hold."""
    eff_now = now or utc_now()
    if hold.status in ("released", "expired"):
        return hold
    transition_doc_status(hold, target_status)
    hold.released_at = eff_now
    unpaid = (
        await db.execute(
            select(Booking).where(
                or_(Booking.hold_id == hold.id, Booking.return_hold_id == hold.id), Booking.status == "pending"
            )
        )
    ).scalars().all()
    for bkg in unpaid:
        transition_doc_status(bkg, "expired")
        # A round trip is sold whole: losing one leg frees the other
        other_id = bkg.return_hold_id if bkg.hold_id == hold.id else bkg.hold_id
        if other_id:
            await db.flush()  # the session does not flush by itself; the other hold must see this booking as ended
            other = (await db.execute(select(Hold).where(Hold.id == other_id).with_for_update())).scalar_one()
            if other.status == "active":
                await release_or_expire_hold(db, tenant_id, actor_ref, other, target_status, eff_now)

    # FR-051 / AC-051: Strictly match LegInventory.hold_id == hold.id AND state_code == 'held'
    owned_cells = (
        await db.execute(
            select(LegInventory)
            .where(
                LegInventory.trip_id == hold.trip_id,
                LegInventory.hold_id == hold.id,
                LegInventory.state_code == "held",
            )
            .with_for_update()
        )
    ).scalars().all()
    ev_code = "RELEASED" if target_status == "released" else "EXPIRED_RELEASE"
    for cell in owned_cells:
        cell.state_code = "free"
        cell.hold_id = None
        cell.version += 1
        db.add(
            InventoryEvent(
                tenant_id=tenant_id,
                created_by=actor_ref,
                hold_id=hold.id,
                trip_id=hold.trip_id,
                seat_id=cell.seat_id,
                leg_no=cell.leg_no,
                event_code=ev_code,
                occurred_at=eff_now,
            )
        )
    await db.flush()
    return hold


async def issue_ticket_for_item(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    actor_ref: str,
    booking: Booking,
    item: BookingItem,
    revision: int = 1,
    now: datetime | None = None,
) -> Ticket:
    """FR-077..FR-085: Issue 1 active ticket per entitlement with frozen snapshot, opaque QR token, and private PDF artifact."""
    eff_now = now or utc_now()
    existing_active = (
        await db.execute(
            select(Ticket).where(Ticket.item_id == item.id, Ticket.status == "issued")
        )
    ).scalar_one_or_none()
    if existing_active and revision == existing_active.revision:
        return existing_active

    op = (await db.execute(select(Operator).where(Operator.id == tenant_id))).scalar_one()
    trip = (await db.execute(select(Trip).where(Trip.id == item.trip_id))).scalar_one()
    route = (await db.execute(select(Route).where(Route.id == trip.route_id))).scalar_one()
    seat = (await db.execute(select(Seat).where(Seat.id == item.seat_id))).scalar_one()
    traveler = (await db.execute(select(Traveler).where(Traveler.id == item.traveler_id))).scalar_one()
    policy = (await db.execute(select(Policy).where(Policy.id == item.policy_id))).scalar_one()

    from_call = (await db.execute(select(StopCall).where(StopCall.id == item.from_call_id))).scalar_one()
    to_call = (await db.execute(select(StopCall).where(StopCall.id == item.to_call_id))).scalar_one()
    from_st = (await db.execute(select(Station).where(Station.id == from_call.station_id))).scalar_one()
    to_st = (await db.execute(select(Station).where(Station.id == to_call.station_id))).scalar_one()
    tc_from = (
        await db.execute(select(TripCall).where(TripCall.trip_id == trip.id, TripCall.call_id == from_call.id))
    ).scalar_one_or_none()
    tc_to = (
        await db.execute(select(TripCall).where(TripCall.trip_id == trip.id, TripCall.call_id == to_call.id))
    ).scalar_one_or_none()

    tz_from = ZoneInfo(from_st.zone or settings.DEFAULT_TIMEZONE)
    tz_to = ZoneInfo(to_st.zone or settings.DEFAULT_TIMEZONE)
    dep_utc = ensure_utc(tc_from.revised_departure or tc_from.departure_at) if tc_from else ensure_utc(trip.scheduled_start)
    arr_utc = ensure_utc(tc_to.arrival_at) if tc_to else ensure_utc(trip.scheduled_end)
    dep_local_str = dep_utc.astimezone(tz_from).strftime("%Y-%m-%d %H:%M %Z") if dep_utc else ""
    arr_local_str = arr_utc.astimezone(tz_to).strftime("%Y-%m-%d %H:%M %Z") if arr_utc else ""

    tkt_doc_no = await next_document_number(db, tenant_id, "TKT", eff_now.year)
    serial = existing_active.serial if existing_active else f"TK-{booking.pnr}-{seat.seat_label}"
    if not existing_active and booking.return_hold_id:
        # Both legs may use the same seat number; the departure keeps the two printed numbers apart
        serial = f"{serial}-{trip.service_date:%d%m}"

    if existing_active:
        # Supersede old revision & invalidate old tokens (FR-078, FR-080)
        transition_doc_status(existing_active, "superseded")
        old_tokens = (
            await db.execute(select(TicketToken).where(TicketToken.ticket_id == existing_active.id))
        ).scalars().all()
        for ot in old_tokens:
            ot.active = False
            ot.valid_until = eff_now
        # The old revision must leave the one-issued-ticket index before the new one enters it
        await db.flush()

    opaque_cred, token_digest = generate_opaque_ticket_token()
    # Frozen historical snapshot (FR-010, FR-020, FR-055, FR-081, FR-082)
    snapshot = {
        "operator_code": op.operator_code,
        "operator_name": op.display_name,
        "pnr": booking.pnr,
        "serial": serial,
        "revision": revision,
        "traveler_name": traveler.name_display,
        "traveler_category": traveler.category,
        "seat_id": str(seat.id),
        "seat_label": seat.seat_label,  # Preserves leading zeros e.g. 01A, 04A (FR-020)
        "seat_class": seat.seat_class,
        "trip_id": str(trip.id),
        "service_code": trip.service_code,
        "service_date": trip.service_date.isoformat(),
        "pickup_local_date": tc_from.pickup_local_date.isoformat() if tc_from else trip.service_date.isoformat(),
        "route_code": route.route_code,
        "route_revision": route.revision,
        "from_call_id": str(from_call.id),
        "from_station_code": from_st.code,
        "from_station_name": from_st.display_name,
        "from_station_name_km": from_st.display_name_km or from_st.display_name,
        "from_boarding_address": from_st.boarding_address,
        "to_call_id": str(to_call.id),
        "to_station_code": to_st.code,
        "to_station_name": to_st.display_name,
        "to_station_name_km": to_st.display_name_km or to_st.display_name,
        "departure_at": dep_utc.isoformat() if dep_utc else "",
        "departure_local": dep_local_str,
        "arrival_at": arr_utc.isoformat() if arr_utc else "",
        "arrival_local": arr_local_str,
        "currency": booking.currency,
        "fare": str(Decimal(str(item.fare)).quantize(Decimal("0.01"))),
        "rate_snapshot": str(Decimal(str(op.exchange_rate_khr)).quantize(Decimal("0.01"))),
        "policy_version": policy.version,
        "cutoff_minutes": policy.cutoff_minutes,
        "opaque_credential": opaque_cred,
    }

    tkt = Ticket(
        tenant_id=tenant_id,
        created_by=actor_ref,
        doc_number=tkt_doc_no,
        status="issued",
        item_id=item.id,
        serial=serial,
        revision=revision,
        issued_at=eff_now,
        snapshot=snapshot,
    )
    db.add(tkt)
    await db.flush()

    valid_until = (arr_utc or (eff_now + timedelta(days=7))) + timedelta(hours=12)
    db.add(
        TicketToken(
            tenant_id=tenant_id,
            created_by=actor_ref,
            ticket_id=tkt.id,
            token_digest=token_digest,
            valid_until=valid_until,
            active=True,
            opaque_preview=opaque_cred,
        )
    )

    pdf_bytes = render_ticket_pdf(snapshot, locale="en")
    obj_key = f"tenants/{tenant_id}/tickets/{tkt.id}_rev{revision}_en.pdf"
    digest = await put_private_object(obj_key, pdf_bytes, "application/pdf")
    db.add(
        Artifact(
            tenant_id=tenant_id,
            created_by=actor_ref,
            ticket_id=tkt.id,
            locale="en",
            object_key=obj_key,
            content_digest=digest,
            snapshot=snapshot,
        )
    )
    # Delivery is queued here and its real outcome is appended when the outbox dispatches it (FR-083)
    db.add(
        DeliveryAttempt(
            tenant_id=tenant_id,
            created_by=actor_ref,
            ticket_id=tkt.id,
            channel="email",
            outcome="queued",
            provider_ref=f"ticket-{tkt.serial}-r{revision}",
        )
    )
    if existing_active or revision > 1:
        db.add(
            Message(
                tenant_id=tenant_id,
                created_by=actor_ref,
                booking_id=booking.id,
                purpose_code="TICKET_REISSUED",
                channel="email",
                operation_key=f"ticket_msg:{tkt.id}",
                delivery_state="queued",
                body_preview=(
                    f"Booking {booking.pnr}: ticket {serial} was reissued as revision {revision}. "
                    f"Seat {seat.seat_label}, departure {dep_local_str}. Earlier revisions are no longer valid."
                ),
            )
        )
    await db.flush()
    return tkt


async def _return_leg(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    outbound: Hold,
    outbound_quote: Quote,
    outbound_items: list[HoldItem],
    return_hold_id: uuid.UUID,
    now: datetime,
) -> tuple[Quote, Trip, list[HoldItem]]:
    """Check that the second hold can be sold together with the first: same currency and group, and it leaves later."""
    hold = (
        await db.execute(
            select(Hold).where(Hold.id == return_hold_id, Hold.tenant_id == tenant_id).with_for_update()
        )
    ).scalar_one_or_none()
    if not hold or hold.status != "active" or (ensure_utc(hold.expires_at) or now) <= now:
        raise conflict("HOLD_EXPIRED", "The return seats are no longer held")
    used = (
        await db.execute(
            select(Booking.id).where(or_(Booking.hold_id == hold.id, Booking.return_hold_id == hold.id)).limit(1)
        )
    ).scalar_one_or_none()
    if used or hold.id == outbound.id:
        raise conflict("HOLD_IN_USE", "The return seats already belong to another booking")
    quote = (await db.execute(select(Quote).where(Quote.id == hold.quote_id))).scalar_one()
    if quote.currency != outbound_quote.currency:
        raise conflict("CURRENCY_MISMATCH", f"Both legs must be priced in {outbound_quote.currency}")
    items = (
        await db.execute(select(HoldItem).where(HoldItem.hold_id == hold.id).order_by(HoldItem.created_at.asc()))
    ).scalars().all()
    if len(items) != len(outbound_items):
        raise unprocessable("TRAVELER_SEAT_MISMATCH", "Choose the same number of seats for both legs")

    async def call_time(trip_id: uuid.UUID, call_id: uuid.UUID, arriving: bool) -> datetime | None:
        call = (
            await db.execute(select(TripCall).where(TripCall.trip_id == trip_id, TripCall.call_id == call_id))
        ).scalar_one_or_none()
        return ensure_utc(call.arrival_at if arriving else call.departure_at) if call else None

    arrives = await call_time(outbound.trip_id, outbound_quote.to_call_id, True)
    leaves = await call_time(hold.trip_id, quote.from_call_id, False)
    if arrives and leaves and leaves <= arrives:
        raise conflict("RETURN_BEFORE_ARRIVAL", "The return trip must leave after the first trip arrives")
    trip = (await db.execute(select(Trip).where(Trip.id == hold.trip_id))).scalar_one()
    return quote, trip, list(items)


async def create_pending_booking(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    actor_ref: str,
    hold_id: uuid.UUID,
    travelers_input: list[dict[str, Any]],
    contact_input: dict[str, Any] | None,
    channel: str = "web",
    account_id: uuid.UUID | None = None,
    policy_id: uuid.UUID | None = None,
    now: datetime | None = None,
    contact_verified_by: set[str] | None = None,
    return_hold_id: uuid.UUID | None = None,
) -> Booking:
    """Create pending booking + travelers + contact + per-traveler booking_items from active hold."""
    eff_now = now or utc_now()
    hold = (
        await db.execute(select(Hold).where(Hold.id == hold_id, Hold.tenant_id == tenant_id).with_for_update())
    ).scalar_one_or_none()
    if not hold:
        raise not_found("HOLD_NOT_FOUND", "Hold not found")
    if hold.status != "active" or (ensure_utc(hold.expires_at) or eff_now) <= eff_now:
        raise conflict("HOLD_EXPIRED", "Hold is no longer active")

    existing_bkg = (
        await db.execute(select(Booking).where(Booking.hold_id == hold.id, Booking.tenant_id == tenant_id))
    ).scalar_one_or_none()
    if existing_bkg:
        return existing_bkg

    quote = (await db.execute(select(Quote).where(Quote.id == hold.quote_id))).scalar_one()
    trip = (await db.execute(select(Trip).where(Trip.id == hold.trip_id))).scalar_one()
    hold_items = (
        await db.execute(select(HoldItem).where(HoldItem.hold_id == hold.id).order_by(HoldItem.created_at.asc()))
    ).scalars().all()
    legs = [(quote, trip, hold_items)]
    if return_hold_id:
        legs.append(await _return_leg(db, tenant_id, hold, quote, hold_items, return_hold_id, eff_now))

    if not policy_id:
        pol = (
            await db.execute(
                select(Policy)
                .where(Policy.tenant_id == tenant_id)
                .order_by(Policy.version.desc())
            )
        ).scalars().first()
        if not pol:
            pol = Policy(
                tenant_id=tenant_id,
                created_by="system",
                operator_id=tenant_id,
                version=1,
                cutoff_minutes=60,
                penalty=Decimal("2.0000"),
                currency=quote.currency,
            )
            db.add(pol)
            await db.flush()
        policy_id = pol.id

    if not travelers_input:
        travelers_input = [{"name_display": f"Traveler {i + 1}", "category": "ADULT"} for i in range(len(hold_items))]
    if len(travelers_input) != len(hold_items):
        raise unprocessable(
            "TRAVELER_SEAT_MISMATCH",
            f"Expected {len(hold_items)} traveler(s) for held seats, received {len(travelers_input)}",
        )

    if channel in ("web", "mobile") and account_id is None and not (contact_input and contact_input.get("contact_value")):
        raise unprocessable("GUEST_CONTACT_REQUIRED", "Reachable service contact is required for guest bookings")

    pnr = await generate_unique_pnr(db, tenant_id)
    doc_no = await next_document_number(db, tenant_id, "BKG", eff_now.year)
    breakdowns = [q.fare_breakdown or {} for q, _, _ in legs]
    fee_total = sum((Decimal(str(fb.get("fees_total", "0.00"))) for fb in breakdowns), Decimal("0.00"))
    fee_refundable = all(bool(fb.get("fee_refundable", False)) for fb in breakdowns)
    seat_class_by_id = {
        s.id: str(s.seat_class).upper()
        for s in (
            await db.execute(select(Seat).where(Seat.id.in_([h.seat_id for _, _, held in legs for h in held])))
        ).scalars().all()
    }

    booking = Booking(
        tenant_id=tenant_id,
        created_by=actor_ref,
        doc_number=doc_no,
        status="pending",
        origin_service_date=trip.service_date,
        hold_id=hold.id,
        quote_id=quote.id,
        return_hold_id=return_hold_id,
        pnr=pnr,
        currency=quote.currency,
        total=sum((q.amount for q, _, _ in legs), Decimal("0.00")),
        fee_total=fee_total,
        fee_refundable=fee_refundable,
        channel=channel,
        account_id=account_id,
        policy_id=policy_id,
    )
    db.add(booking)
    await db.flush()

    if contact_input and contact_input.get("contact_value"):
        ct = Contact(
            tenant_id=tenant_id,
            created_by=actor_ref,
            booking_id=booking.id,
            contact_value=str(contact_input["contact_value"]).strip(),
            channel=str(contact_input.get("channel") or "email"),
            purpose=str(contact_input.get("purpose") or "service"),
            # FR-052: only a contact the caller has proved is verified; a request cannot claim it
            verified_at=(
                eff_now
                if str(contact_input["contact_value"]).strip().lower() in (contact_verified_by or set())
                else None
            ),
        )
        db.add(ct)
        await db.flush()
        booking.contact_id = ct.id

    for position, t_in in enumerate(travelers_input):
        trv = Traveler(
            tenant_id=tenant_id,
            created_by=actor_ref,
            booking_id=booking.id,
            name_display=str(t_in.get("name_display") or "Passenger").strip(),
            category=str(t_in.get("category") or "ADULT"),
            assistance_code=t_in.get("assistance_code"),
        )
        db.add(trv)
        await db.flush()

        # The same person holds one entitlement per leg, so each leg is cancelled, exchanged and boarded on its own
        for leg_quote, leg_trip, held in legs:
            h_item = held[position]
            db.add(
                BookingItem(
                    tenant_id=tenant_id,
                    created_by=actor_ref,
                    booking_id=booking.id,
                    traveler_id=trv.id,
                    seat_id=h_item.seat_id,
                    from_call_id=h_item.from_call_id,
                    to_call_id=h_item.to_call_id,
                    fare=quoted_item_fare(leg_quote, seat_class_by_id[h_item.seat_id]),
                    trip_id=leg_trip.id,
                    policy_id=policy_id,
                    item_state="active",
                )
            )

    db.add(
        BookingEvent(
            tenant_id=tenant_id,
            created_by=actor_ref,
            booking_id=booking.id,
            event_code="CREATED",
            actor_ref=actor_ref,
            occurred_at=eff_now,
            operation_key=f"create:{booking.id}",
            delivery_state="recorded",
        )
    )
    await db.flush()
    return booking


async def _route_to_reconciliation(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    actor_ref: str,
    settlement: Settlement,
    reason_code: str,
    now: datetime,
) -> ReconciliationCase:
    """FR-073, FR-075: keep captured money that bought no travel as an unapplied receipt with an open case."""
    rc = ReconciliationCase(
        tenant_id=tenant_id,
        created_by=actor_ref,
        doc_number=await next_document_number(db, tenant_id, "REC", now.year),
        status="open",
        settlement_id=settlement.id,
        reason_code=reason_code,
    )
    db.add(rc)
    await post_balanced_journal(
        db,
        tenant_id,
        actor_ref,
        event_ref=f"late_capture:{settlement.id}",
        currency=settlement.currency,
        lines=[
            ("100", settlement.amount, Decimal("0.0000"), f"Cash or PSP clearing ({reason_code})"),
            ("240", Decimal("0.0000"), settlement.amount, "Unapplied receipts liability"),
        ],
        settlement_id=settlement.id,
    )
    await db.flush()
    return rc


async def settle_exchange_difference(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    actor_ref: str,
    exchange_id: uuid.UUID,
    settlement: Settlement,
    now: datetime,
) -> ReconciliationCase | None:
    """FR-091: attach a captured fare difference to its exchange, or route it for refund if the exchange has ended."""
    ex = (await db.execute(select(Exchange).where(Exchange.id == exchange_id).with_for_update())).scalar_one()
    hold = (await db.execute(select(Hold).where(Hold.id == ex.new_hold_id))).scalar_one()
    live = hold.status == "active" and (ensure_utc(hold.expires_at) or now) > now
    if ex.status not in ("proposed", "secured") or ex.settlement_id or not live:
        return await _route_to_reconciliation(db, tenant_id, actor_ref, settlement, "LATE_CAPTURE", now)
    ex.settlement_id = settlement.id
    ex.row_version += 1
    await post_balanced_journal(
        db,
        tenant_id,
        actor_ref,
        event_ref=f"settlement:{settlement.id}",
        currency=settlement.currency,
        lines=[
            ("100", settlement.amount, Decimal("0.0000"), f"Fare difference {ex.doc_number}"),
            ("230", Decimal("0.0000"), settlement.amount, f"Passenger advances {ex.doc_number}"),
        ],
        settlement_id=settlement.id,
    )
    return None


async def finalize_booking_confirmation(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    actor_ref: str,
    booking: Booking,
    settlement: Settlement,
    operation_key: str,
    now: datetime | None = None,
) -> tuple[Booking, list[Ticket], ReconciliationCase | None]:
    """Section 10.4, FR-061, FR-073, WF-01 & WF-04: Confirm valid hold or quarantine late capture."""
    eff_now = now or utc_now()
    if booking.status == "confirmed":
        # A second capture for travel that is already paid: keep the money visible, issue nothing more (FR-075)
        case = await _route_to_reconciliation(
            db, tenant_id, actor_ref, settlement, "DUPLICATE_CAPTURE", eff_now
        )
        return booking, [], case

    # One leg, or two for a round trip: every leg must still be good, or nothing is confirmed
    holds: list[Hold] = []
    owned_cells: list[LegInventory] = []
    redemptions: dict[uuid.UUID, int] = {}
    sales_paused = seats_lost = False
    for hold_id in filter(None, (booking.hold_id, booking.return_hold_id)):
        hold = (await db.execute(select(Hold).where(Hold.id == hold_id).with_for_update())).scalar_one()
        quote = (await db.execute(select(Quote).where(Quote.id == hold.quote_id))).scalar_one()
        trip = (await db.execute(select(Trip).where(Trip.id == hold.trip_id))).scalar_one()
        holds.append(hold)
        sales_paused = sales_paused or trip.sales_paused
        cells = (
            await db.execute(
                select(LegInventory)
                .where(
                    LegInventory.trip_id == hold.trip_id,
                    LegInventory.hold_id == hold.id,
                    LegInventory.state_code == "held",
                )
                .with_for_update()
            )
        ).scalars().all()
        owned_cells.extend(cells)

        hold_items = (await db.execute(select(HoldItem).where(HoldItem.hold_id == hold.id))).scalars().all()
        expected_leg_count = 0
        for hi in hold_items:
            _, _, legs = await resolve_call_ordinals(db, trip.route_id, hi.from_call_id, hi.to_call_id)
            expected_leg_count += len(legs)
        # Check if hold expired or trip frozen by swap (FR-073, FR-107, WF-04)
        hold_expired = hold.status != "active" or (ensure_utc(hold.expires_at) or eff_now) <= eff_now
        seats_lost = seats_lost or hold_expired or len(cells) != expected_leg_count

        promo_id_str = (quote.fare_breakdown or {}).get("promo_id")
        if promo_id_str:
            pax_count = int((quote.fare_breakdown or {}).get("traveler_count", len(hold_items)))
            promo_id = uuid.UUID(promo_id_str)
            redemptions[promo_id] = redemptions.get(promo_id, 0) + pax_count

    # FR-038 / AC-038: Enforce promotion redemption ceiling under row lock at commit
    promos = (
        (
            await db.execute(
                select(Promotion)
                .where(Promotion.id.in_(list(redemptions)))
                .order_by(Promotion.id)
                .with_for_update()
            )
        ).scalars().all()
        if redemptions
        else []
    )

    blocked_reason: str | None = None
    if sales_paused:
        blocked_reason = "SWAP_FROZEN_CAPTURE"
    elif seats_lost:
        blocked_reason = "LATE_CAPTURE"
    elif settlement.currency != booking.currency or settlement.amount < booking.total:
        blocked_reason = "AMOUNT_OR_CURRENCY_MISMATCH"  # FR-061: confirm only against the full price
    elif any(p.redeemed_count + redemptions[p.id] > p.max_uses for p in promos):
        blocked_reason = "PROMO_CEILING_EXCEEDED"

    if blocked_reason:
        # WF-04 / FR-073 / AC-073: Record captured funds, open reconciliation case, issue ZERO tickets!
        for hold in holds:
            if hold.status == "active":
                await release_or_expire_hold(db, tenant_id, "system:late_capture", hold, "expired", eff_now)
        if booking.status == "pending":
            transition_doc_status(booking, "expired")
        rc = await _route_to_reconciliation(db, tenant_id, actor_ref, settlement, blocked_reason, eff_now)
        return booking, [], rc

    for promo in promos:
        promo.redeemed_count += redemptions[promo.id]
        promo.row_version += 1

    # Convert hold -> consumed, booking -> confirmed, leg_inventory -> sold
    for hold in holds:
        transition_doc_status(hold, "consumed")
    transition_doc_status(booking, "confirmed")
    booking.purchased_at = eff_now

    items = (
        await db.execute(
            select(BookingItem).where(BookingItem.booking_id == booking.id).order_by(BookingItem.created_at.asc())
        )
    ).scalars().all()
    # Both coaches may share one layout, so the seat alone does not identify the leg
    item_by_seat = {(it.trip_id, it.seat_id): it for it in items}

    for cell in owned_cells:
        sold_from = cell.hold_id
        cell.state_code = "sold"
        cell.hold_id = None
        matched_item = item_by_seat.get((cell.trip_id, cell.seat_id))
        if matched_item:
            cell.booking_item_id = matched_item.id
        cell.version += 1
        db.add(
            InventoryEvent(
                tenant_id=tenant_id,
                created_by=actor_ref,
                hold_id=sold_from,
                trip_id=cell.trip_id,
                seat_id=cell.seat_id,
                leg_no=cell.leg_no,
                event_code="CONFIRMED",
                occurred_at=eff_now,
            )
        )

    # Appendix F EX-01: Balanced journal DR 100 / CR 230
    await post_balanced_journal(
        db,
        tenant_id,
        actor_ref,
        event_ref=f"settlement:{settlement.id}",
        currency=settlement.currency,
        lines=[
            ("100", settlement.amount, Decimal("0.0000"), f"Confirmed booking {booking.pnr}"),
            ("230", Decimal("0.0000"), settlement.amount, f"Passenger advances {booking.pnr}"),
        ],
        settlement_id=settlement.id,
    )

    # Issue 1 active ticket per booking item
    issued_tickets: list[Ticket] = []
    for it in items:
        tkt = await issue_ticket_for_item(db, tenant_id, actor_ref, booking, it, revision=1, now=eff_now)
        issued_tickets.append(tkt)

    # Durable booking_events & messages outbox (FR-067, FR-068, FR-124, FR-125)
    existing_ev = (
        await db.execute(
            select(BookingEvent).where(
                BookingEvent.booking_id == booking.id,
                BookingEvent.operation_key == operation_key,
            )
        )
    ).scalar_one_or_none()
    if not existing_ev:
        db.add(
            BookingEvent(
                tenant_id=tenant_id,
                created_by=actor_ref,
                booking_id=booking.id,
                event_code="CONFIRMED",
                actor_ref=actor_ref,
                occurred_at=eff_now,
                operation_key=operation_key,
                delivery_state="queued",
            )
        )

    msg_key = f"confirm_msg:{booking.id}"
    existing_msg = (
        await db.execute(
            select(Message).where(Message.tenant_id == tenant_id, Message.operation_key == msg_key)
        )
    ).scalar_one_or_none()
    if not existing_msg:
        db.add(
            Message(
                tenant_id=tenant_id,
                created_by=actor_ref,
                booking_id=booking.id,
                purpose_code="BOOKING_CONFIRMATION",
                channel="email",
                operation_key=msg_key,
                delivery_state="queued",
                body_preview=f"Booking {booking.pnr} confirmed ({len(issued_tickets)} ticket(s))",
            )
        )

    await db.flush()
    return booking, issued_tickets, None
