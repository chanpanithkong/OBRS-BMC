"""Item cancellation, seat transfer and disruption cases shared by passenger changes, reaccommodation and trip cancellation."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ApiException, conflict
from app.core.security import ensure_utc
from app.models import (
    Booking,
    BookingItem,
    Cancellation,
    Hold,
    HoldItem,
    Incident,
    InventoryEvent,
    LegInventory,
    PaymentIntent,
    Quote,
    Reaccommodation,
    ReconciliationCase,
    Refund,
    Restriction,
    Route,
    Seat,
    Settlement,
    Station,
    StopCall,
    Ticket,
    TicketToken,
    Trip,
    TripCall,
)
from app.services.common import canonical_digest, next_document_number, record_audit_event, transition_doc_status
from app.services.domain_service import (
    issue_ticket_for_item,
    quoted_item_fare,
    resolve_call_ordinals,
    select_effective_fare,
)
from app.services.messaging_service import notify_roles, queue_booking_message

REFUND_REVIEWERS = ("SUP", "FIN")


@dataclass
class ExchangeTerms:
    new_fare: Decimal
    delta: Decimal
    currency: str
    hold_item: HoldItem


async def _stations(db: AsyncSession, from_call_id: uuid.UUID, to_call_id: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
    rows = await db.execute(
        select(StopCall.id, StopCall.station_id).where(StopCall.id.in_([from_call_id, to_call_id]))
    )
    by_call = {call_id: station_id for call_id, station_id in rows.all()}
    return by_call[from_call_id], by_call[to_call_id]


async def exchange_terms(
    db: AsyncSession, item: BookingItem, hold: Hold, same_journey: bool = True
) -> ExchangeTerms:
    """Server-side fare difference between a sold item and its replacement hold (FR-091).

    An exchange moves the traveler to another departure or seat of the journey they bought. Only staff placing a
    displaced traveler (FR-108) may choose another pair of stops.
    """
    bkg = (await db.execute(select(Booking).where(Booking.id == item.booking_id))).scalar_one()
    quote = (await db.execute(select(Quote).where(Quote.id == hold.quote_id))).scalar_one()
    hold_items = (await db.execute(select(HoldItem).where(HoldItem.hold_id == hold.id))).scalars().all()
    if len(hold_items) != 1:
        raise conflict("INVALID_HOLD", "A replacement hold must contain exactly one seat for the traveler")
    if quote.currency != bkg.currency:
        raise conflict("CURRENCY_MISMATCH", f"The replacement must be priced in {bkg.currency}")
    if same_journey and await _stations(db, item.from_call_id, item.to_call_id) != await _stations(
        db, hold_items[0].from_call_id, hold_items[0].to_call_id
    ):
        raise conflict("DIFFERENT_JOURNEY", "Choose a departure between the same two stops as the original ticket")
    used = (
        await db.execute(
            select(Booking.id).where(or_(Booking.hold_id == hold.id, Booking.return_hold_id == hold.id)).limit(1)
        )
    ).scalar_one_or_none()
    if used:
        raise conflict("INVALID_HOLD", "This hold already belongs to another booking")
    seat = (await db.execute(select(Seat).where(Seat.id == hold_items[0].seat_id))).scalar_one()
    new_fare = quoted_item_fare(quote, seat.seat_class)
    return ExchangeTerms(new_fare, (new_fare - item.fare).quantize(Decimal("0.01")), bkg.currency, hold_items[0])


def _event(tenant_id, actor_ref, cell: LegInventory, code: str, now: datetime, hold_id=None) -> InventoryEvent:
    return InventoryEvent(
        tenant_id=tenant_id,
        created_by=actor_ref,
        hold_id=hold_id,
        trip_id=cell.trip_id,
        seat_id=cell.seat_id,
        leg_no=cell.leg_no,
        event_code=code,
        occurred_at=now,
    )


async def _release_item_seat(
    db: AsyncSession, tenant_id: uuid.UUID, actor_ref: str, item: BookingItem, code: str, now: datetime
) -> None:
    cells = (
        await db.execute(
            select(LegInventory)
            .where(LegInventory.trip_id == item.trip_id, LegInventory.booking_item_id == item.id)
            .with_for_update()
        )
    ).scalars().all()
    for cell in cells:
        cell.state_code = "free"
        cell.booking_item_id = None
        cell.version += 1
        db.add(_event(tenant_id, actor_ref, cell, code, now))
    await db.flush()
    await _apply_waiting_blocks(db, item.trip_id, item.seat_id)


async def _apply_waiting_blocks(db: AsyncSession, trip_id: uuid.UUID, seat_id: uuid.UUID) -> None:
    """FR-024: a block on a sold seat takes effect once its last traveler has been resolved."""
    waiting = (
        await db.execute(
            select(Restriction).where(
                Restriction.trip_id == trip_id,
                Restriction.seat_id == seat_id,
                Restriction.state_code == "pending_resolution",
            )
        )
    ).scalars().all()
    if not waiting:
        return
    trip = (await db.execute(select(Trip).where(Trip.id == trip_id))).scalar_one()
    for rst in waiting:
        _, _, legs = await resolve_call_ordinals(db, trip.route_id, rst.from_call_id, rst.to_call_id)
        cells = (
            await db.execute(
                select(LegInventory).where(
                    LegInventory.trip_id == trip_id, LegInventory.seat_id == seat_id, LegInventory.leg_no.in_(legs)
                )
            )
        ).scalars().all()
        for cell in cells:
            if cell.state_code == "free":
                cell.state_code = "blocked"
                cell.version += 1
        if not any(c.state_code == "sold" for c in cells):
            rst.state_code = "active"
    await db.flush()


async def move_item_to_hold(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    actor_ref: str,
    item: BookingItem,
    hold: Hold,
    now: datetime,
    event_code: str,
) -> Ticket:
    """FR-090, FR-108: claim the held replacement, then release the original seat and reissue the ticket."""
    if hold.status != "active" or (ensure_utc(hold.expires_at) or now) <= now:
        raise conflict("REPLACEMENT_HOLD_INVALID", "Replacement seat hold expired; the original ticket is unchanged")
    terms = await exchange_terms(db, item, hold, same_journey=event_code != "REACCOMMODATION")
    hold_item = terms.hold_item
    trip = (await db.execute(select(Trip).where(Trip.id == hold.trip_id))).scalar_one()
    if trip.status != "published" or trip.sales_paused:
        raise conflict("TRIP_NOT_PUBLISHED", "The replacement departure is not open for sale")
    _, _, legs = await resolve_call_ordinals(db, trip.route_id, hold_item.from_call_id, hold_item.to_call_id)
    new_cells = (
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
    if len(new_cells) != len(legs):
        raise conflict("REPLACEMENT_HOLD_LOST", "Replacement seat is no longer held; the original ticket is unchanged")

    await _release_item_seat(db, tenant_id, actor_ref, item, f"{event_code}_RELEASE", now)
    transition_doc_status(hold, "consumed")
    for cell in new_cells:
        cell.state_code = "sold"
        cell.hold_id = None
        cell.booking_item_id = item.id
        cell.version += 1
        db.add(_event(tenant_id, actor_ref, cell, f"{event_code}_CONFIRMED", now, hold.id))
    item.trip_id = hold.trip_id
    item.seat_id = hold_item.seat_id
    item.from_call_id = hold_item.from_call_id
    item.to_call_id = hold_item.to_call_id
    item.row_version += 1

    bkg = (await db.execute(select(Booking).where(Booking.id == item.booking_id))).scalar_one()
    tickets = (await db.execute(select(Ticket).where(Ticket.item_id == item.id))).scalars().all()
    return await issue_ticket_for_item(
        db, tenant_id, actor_ref, bkg, item, revision=max((t.revision for t in tickets), default=0) + 1, now=now
    )


async def cancel_item(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    actor_ref: str,
    item: BookingItem,
    cancellation: Cancellation,
    penalty: Decimal,
    now: datetime,
    operator_caused: bool = False,
) -> Booking:
    """FR-088, FR-089: void one entitlement and its seat, leaving the rest of the booking untouched.

    Boarding blocks a voluntary cancellation only. When the operator withdrew the departure (FR-109), a traveler
    who had already boarded still gives up the trip; that ticket stays "boarded" as the record of what happened.
    """
    bkg = (await db.execute(select(Booking).where(Booking.id == item.booking_id).with_for_update())).scalar_one()
    tickets = (
        await db.execute(select(Ticket).where(Ticket.item_id == item.id).with_for_update())
    ).scalars().all()
    if not operator_caused and any(t.status == "boarded" for t in tickets):
        raise conflict("ALREADY_BOARDED", "Cannot voluntarily cancel a boarded entitlement")
    if item.item_state != "active" or bkg.status != "confirmed":
        raise conflict("INVALID_STATE", "Only an active item on a confirmed booking can be cancelled")

    cancellation.penalty = penalty
    cancellation.state_code = "committed"
    cancellation.row_version += 1
    item.item_state = "cancelled"
    item.row_version += 1
    for tkt in tickets:
        if tkt.status == "issued":
            transition_doc_status(tkt, "void")
            for tok in (
                await db.execute(select(TicketToken).where(TicketToken.ticket_id == tkt.id))
            ).scalars().all():
                tok.active = False
    await _release_item_seat(db, tenant_id, actor_ref, item, "CANCELLED_RELEASE", now)

    items = (await db.execute(select(BookingItem).where(BookingItem.booking_id == bkg.id))).scalars().all()
    if all(it.item_state == "cancelled" for it in items):
        transition_doc_status(bkg, "cancelled")
    return bkg


async def open_refund_requests(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    actor_ref: str,
    booking: Booking,
    amount: Decimal,
    now: datetime,
    operation_key: str,
    cancel_id: uuid.UUID | None = None,
    requested_by: uuid.UUID | None = None,
) -> list[Refund]:
    """FR-092, FR-093: ask for money the policy says is due, so nobody has to remember to.

    It stays a request: a second person still approves it (SEC-05). The amount is taken from the payments that bought
    this booking, never above what each one captured; money held in a reconciliation case is settled there instead.
    """
    remaining = amount.quantize(Decimal("0.01"))
    if remaining <= 0:
        return []
    settlements = (
        await db.execute(
            select(Settlement)
            .join(PaymentIntent, PaymentIntent.id == Settlement.intent_id)
            .where(
                PaymentIntent.booking_id == booking.id,
                PaymentIntent.tenant_id == tenant_id,
                Settlement.currency == booking.currency,
                Settlement.id.not_in(
                    select(ReconciliationCase.settlement_id).where(ReconciliationCase.settlement_id.is_not(None))
                ),
            )
            .order_by(Settlement.amount.desc(), Settlement.captured_at.desc())
            .with_for_update(of=Settlement)
        )
    ).scalars().all()
    refunds: list[Refund] = []
    for stl in settlements:
        if remaining <= 0:
            break
        taken = sum(
            (
                await db.execute(
                    select(Refund.amount).where(Refund.settlement_id == stl.id, Refund.status != "rejected")
                )
            ).scalars().all(),
            Decimal("0.00"),
        )
        part = min(remaining, stl.amount - taken).quantize(Decimal("0.01"))
        if part <= 0:
            continue
        rf = Refund(
            tenant_id=tenant_id,
            created_by=actor_ref,
            doc_number=await next_document_number(db, tenant_id, "RFD", now.year),
            status="requested",
            idempotency_digest=canonical_digest({"operation": operation_key, "amount": str(part)}),
            cancel_id=cancel_id,
            settlement_id=stl.id,
            amount=part,
            operation_key=f"{operation_key}:{len(refunds) + 1}",
            requested_by=requested_by,
            currency=stl.currency,
        )
        db.add(rf)
        await db.flush()
        await record_audit_event(
            db, tenant_id, actor_ref, "REFUND_REQUESTED", f"refund:{rf.id}", None, {"amount": str(part)}
        )
        refunds.append(rf)
        remaining -= part
    if refunds:
        total = sum((r.amount for r in refunds), Decimal("0.00"))
        await queue_booking_message(
            db, tenant_id, actor_ref, booking.id, "REFUND_REQUESTED", f"refund_msg:{operation_key}",
            f"Booking {booking.pnr}: your refund of {booking.currency} {total} is being reviewed. "
            "We will write to you again when it is paid.",
        )
        await notify_roles(
            db, tenant_id, REFUND_REVIEWERS,
            "Refund waiting for approval", "ការសងប្រាក់កំពុងរង់ចាំការអនុម័ត",
            f"Booking {booking.pnr}: {booking.currency} {total}", "/ops/refunds",
        )
    return refunds


async def close_open_cases(
    db: AsyncSession, item_id: uuid.UUID, outcome_code: str, alternate_trip_id: uuid.UUID | None = None
) -> None:
    """A traveler who cancels or changes by themselves has answered the question their open case was asking."""
    cases = (
        await db.execute(
            select(Reaccommodation).where(
                Reaccommodation.item_id == item_id, Reaccommodation.outcome_code == "PENDING_REVIEW"
            )
        )
    ).scalars().all()
    for case in cases:
        case.outcome_code = outcome_code
        if alternate_trip_id:
            case.alternate_trip_id = alternate_trip_id
            case.replacement_item_id = item_id
        case.row_version += 1


async def journey_departures(
    db: AsyncSession, tenant_id: uuid.UUID, item: BookingItem, now: datetime, limit: int = 20
) -> list[dict[str, Any]]:
    """Departures on sale between the same two stops, with every free seat and what changing to it would cost."""
    booking = (await db.execute(select(Booking).where(Booking.id == item.booking_id))).scalar_one()
    origin_id, dest_id = await _stations(db, item.from_call_id, item.to_call_id)
    stations = {
        s.id: s for s in (await db.execute(select(Station).where(Station.id.in_([origin_id, dest_id])))).scalars().all()
    }
    calls = (
        await db.execute(
            select(StopCall)
            .where(StopCall.tenant_id == tenant_id, StopCall.station_id.in_([origin_id, dest_id]))
            .order_by(StopCall.ordinal.asc())
        )
    ).scalars().all()
    pairs: dict[uuid.UUID, tuple[StopCall, StopCall]] = {}
    for board in calls:
        if board.station_id != origin_id or not board.pickup or board.route_id in pairs:
            continue
        for leave in calls:
            if (
                leave.route_id == board.route_id
                and leave.station_id == dest_id
                and leave.dropoff
                and leave.ordinal > board.ordinal
            ):
                pairs[board.route_id] = (board, leave)
                break
    if not pairs:
        return []

    rows = (
        await db.execute(
            select(Trip, TripCall)
            .join(TripCall, TripCall.trip_id == Trip.id)
            .where(
                Trip.tenant_id == tenant_id,
                Trip.status == "published",
                Trip.sales_paused.is_(False),
                Trip.vehicle_id.is_not(None),
                TripCall.call_id.in_([board.id for board, _ in pairs.values()]),
                # A delayed departure may still be boarding after its planned time
                or_(TripCall.departure_at > now, TripCall.revised_departure > now),
            )
            .order_by(TripCall.departure_at.asc())
            .limit(limit)
        )
    ).all()
    routes = {
        r.id: r for r in (await db.execute(select(Route).where(Route.id.in_(list(pairs))))).scalars().all()
    }
    zone_from = ZoneInfo(stations[origin_id].zone or settings.DEFAULT_TIMEZONE)
    zone_to = ZoneInfo(stations[dest_id].zone or settings.DEFAULT_TIMEZONE)

    out: list[dict[str, Any]] = []
    for trip, boarding in rows:
        board, leave = pairs[trip.route_id]
        leaves_at = ensure_utc(boarding.revised_departure or boarding.departure_at)
        if leaves_at is None or leaves_at <= now:
            continue
        arrival = ensure_utc(
            (
                await db.execute(
                    select(TripCall.arrival_at).where(TripCall.trip_id == trip.id, TripCall.call_id == leave.id)
                )
            ).scalar_one_or_none()
        )
        _, _, legs = await resolve_call_ordinals(db, trip.route_id, board.id, leave.id)
        live_holds = select(Hold.id).where(Hold.trip_id == trip.id, Hold.status == "active", Hold.expires_at > now)
        taken = set(
            (
                await db.execute(
                    select(LegInventory.seat_id).where(
                        LegInventory.trip_id == trip.id,
                        LegInventory.leg_no.in_(legs),
                        LegInventory.state_code != "free",
                        or_(LegInventory.state_code != "held", LegInventory.hold_id.in_(live_holds)),
                    )
                )
            ).scalars().all()
        )
        seats = (
            await db.execute(
                select(Seat)
                .where(Seat.layout_id == trip.layout_id, Seat.sellable.is_(True))
                .order_by(Seat.deck.asc(), Seat.row_no.asc(), Seat.col_no.asc())
            )
        ).scalars().all()
        fares: dict[str, Decimal] = {}
        for seat_class in {str(s.seat_class).upper() for s in seats}:
            try:
                rule = await select_effective_fare(
                    db, tenant_id, trip.route_id, board.id, leave.id, seat_class, trip.service_date, booking.currency
                )
            except ApiException:
                continue  # a class without one clear fare cannot be sold
            fares[seat_class] = Decimal(str(rule.fare)).quantize(Decimal("0.01"))
        free = [
            {
                "seat_id": str(s.id),
                "seat_label": s.seat_label,
                "seat_class": s.seat_class,
                "fare": str(fares[str(s.seat_class).upper()]),
                "fare_delta": str((fares[str(s.seat_class).upper()] - item.fare).quantize(Decimal("0.01"))),
            }
            for s in seats
            if s.id not in taken and str(s.seat_class).upper() in fares
        ]
        if not free:
            continue
        out.append(
            {
                "trip_id": str(trip.id),
                "service_code": trip.service_code,
                "route_name": routes[trip.route_id].display_name or routes[trip.route_id].route_code,
                "from_call_id": str(board.id),
                "to_call_id": str(leave.id),
                "from_station": stations[origin_id].display_name,
                "from_station_km": stations[origin_id].display_name_km,
                "to_station": stations[dest_id].display_name,
                "to_station_km": stations[dest_id].display_name_km,
                "departure_at": leaves_at.isoformat(),
                "departure_date": leaves_at.astimezone(zone_from).date().isoformat(),
                "departure_time": leaves_at.astimezone(zone_from).strftime("%H:%M"),
                "arrival_time": arrival.astimezone(zone_to).strftime("%H:%M") if arrival else None,
                "is_current": trip.id == item.trip_id,
                "currency": booking.currency,
                "seats": free,
            }
        )
    return out


async def notify_affected_bookings(
    db: AsyncSession, tenant_id: uuid.UUID, actor_ref: str, trip: Trip, purpose_code: str, operation_key: str, text: str
) -> int:
    """FR-110: tell everyone still travelling on this departure, once per event. `text` follows the booking locator."""
    rows = (
        await db.execute(
            select(Booking.id, Booking.pnr)
            .join(BookingItem, BookingItem.booking_id == Booking.id)
            .where(
                BookingItem.trip_id == trip.id, BookingItem.item_state == "active", Booking.status == "confirmed"
            )
            .distinct()
        )
    ).all()
    queued = 0
    for booking_id, pnr in rows:
        queued += await queue_booking_message(
            db, tenant_id, actor_ref, booking_id, purpose_code, f"{operation_key}:{booking_id}", f"Booking {pnr}: {text}"
        )
    return queued


async def open_reaccommodation_cases(
    db: AsyncSession, tenant_id: uuid.UUID, actor_ref: str, items: list[BookingItem], incident: Incident
) -> list[Reaccommodation]:
    """One pending case per displaced traveler; repeating the action reuses the open case."""
    cases: list[Reaccommodation] = []
    for item in items:
        case = (
            await db.execute(
                select(Reaccommodation).where(
                    Reaccommodation.item_id == item.id, Reaccommodation.outcome_code == "PENDING_REVIEW"
                )
            )
        ).scalars().first()
        if case is None:
            case = Reaccommodation(
                tenant_id=tenant_id,
                created_by=actor_ref,
                item_id=item.id,
                incident_id=incident.id,
                outcome_code="PENDING_REVIEW",
            )
            db.add(case)
        cases.append(case)
    await db.flush()
    return cases


async def cancel_departure(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    actor_ref: str,
    trip: Trip,
    now: datetime,
    note: str,
    incident: Incident | None = None,
) -> tuple[Incident | None, list[Reaccommodation]]:
    """FR-104, FR-108, FR-109: stop sales and give every sold traveler a case with a refund path."""
    transition_doc_status(trip, "cancelled")
    trip.sales_paused = True
    items = (
        await db.execute(
            select(BookingItem)
            .join(Booking, Booking.id == BookingItem.booking_id)
            .where(
                BookingItem.trip_id == trip.id,
                BookingItem.item_state == "active",
                Booking.status == "confirmed",
            )
        )
    ).scalars().all()
    if not items:
        return incident, []
    if incident is None:
        incident = Incident(
            tenant_id=tenant_id,
            created_by=actor_ref,
            doc_number=await next_document_number(db, tenant_id, "INC", now.year),
            status="open",
            trip_id=trip.id,
            incident_type="CANCELLATION",
            opened_at=now,
            note=note,
        )
        db.add(incident)
        await db.flush()
    cases = await open_reaccommodation_cases(db, tenant_id, actor_ref, list(items), incident)
    await notify_affected_bookings(
        db, tenant_id, actor_ref, trip, "TRIP_CANCELLED", f"trip_cancelled:{trip.id}",
        f"departure {trip.service_code} on {trip.service_date.isoformat()} was cancelled ({note}). "
        "Open My Trips to choose another departure or take a full refund of your fare.",
    )
    await notify_roles(
        db, tenant_id, ("SUP",),
        "Passengers need another trip", "អ្នកដំណើរត្រូវការដំណើរផ្សេង",
        f"{trip.service_code} on {trip.service_date.isoformat()}: {len(cases)} passenger(s)",
        "/ops/reaccommodations", "danger",
    )
    return incident, cases
