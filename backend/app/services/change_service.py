"""Item cancellation, seat transfer and disruption cases shared by passenger changes, reaccommodation and trip cancellation."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import conflict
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
    Quote,
    Reaccommodation,
    Restriction,
    Seat,
    Ticket,
    TicketToken,
    Trip,
)
from app.services.common import next_document_number, transition_doc_status
from app.services.domain_service import issue_ticket_for_item, quoted_item_fare, resolve_call_ordinals


@dataclass
class ExchangeTerms:
    new_fare: Decimal
    delta: Decimal
    currency: str
    hold_item: HoldItem


async def exchange_terms(db: AsyncSession, item: BookingItem, hold: Hold) -> ExchangeTerms:
    """Server-side fare difference between a sold item and its replacement hold (FR-091)."""
    bkg = (await db.execute(select(Booking).where(Booking.id == item.booking_id))).scalar_one()
    quote = (await db.execute(select(Quote).where(Quote.id == hold.quote_id))).scalar_one()
    hold_items = (await db.execute(select(HoldItem).where(HoldItem.hold_id == hold.id))).scalars().all()
    if len(hold_items) != 1:
        raise conflict("INVALID_HOLD", "A replacement hold must contain exactly one seat for the traveler")
    if quote.currency != bkg.currency:
        raise conflict("CURRENCY_MISMATCH", f"The replacement must be priced in {bkg.currency}")
    used = (await db.execute(select(Booking.id).where(Booking.hold_id == hold.id))).scalar_one_or_none()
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
    terms = await exchange_terms(db, item, hold)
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
    return incident, await open_reaccommodation_cases(db, tenant_id, actor_ref, list(items), incident)
