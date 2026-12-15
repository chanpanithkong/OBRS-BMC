"""Record ownership for passengers and verified guests (SRS 16.1 "Own reservations only", SEC-04, FR-052, FR-060)."""

from typing import Any
import uuid

from sqlalchemy import false, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import PrincipalContext
from app.core.exceptions import not_found
from app.models import Booking, BookingItem, Hold, PaymentIntent, Settlement, Ticket

_BOOKING_CHILDREN = {"booking-items", "travelers", "contacts", "booking-events", "payment-intents"}
_TICKET_CHILDREN = {"ticket-tokens", "artifacts", "delivery-attempts"}


def is_staff(ctx: PrincipalContext) -> bool:
    return ctx.principal_type == "staff"


def owned_booking_ids(ctx: PrincipalContext):
    """Subquery of the caller's bookings. An unverified account owns nothing yet (AC-052)."""
    stmt = select(Booking.id).where(Booking.tenant_id == ctx.tenant_id)
    if ctx.principal_type == "passenger" and ctx.passenger and ctx.passenger.verified_at:
        return stmt.where(Booking.account_id == ctx.passenger.id)
    if ctx.principal_type == "guest" and ctx.guest_booking_id:
        return stmt.where(Booking.id == ctx.guest_booking_id)
    return stmt.where(false())


def hold_owner_refs(ctx: PrincipalContext) -> list[str]:
    return [r for r in (ctx.actor_ref, str(ctx.checkout_ref) if ctx.checkout_ref else None) if r]


def _owned_holds(ctx: PrincipalContext):
    refs = hold_owner_refs(ctx)
    return (Hold.owner_ref.in_(refs)) | (Hold.created_by == ctx.actor_ref)


def owner_clause(ctx: PrincipalContext, slug: str, model: Any):
    """Row filter for a generic resource, or None for staff. Unknown resources resolve to no rows."""
    if is_staff(ctx):
        return None
    bookings = owned_booking_ids(ctx)
    items = select(BookingItem.id).where(BookingItem.booking_id.in_(bookings))
    if slug == "bookings":
        return model.id.in_(bookings)
    if slug in _BOOKING_CHILDREN:
        return model.booking_id.in_(bookings)
    if slug == "settlements":
        return model.intent_id.in_(select(PaymentIntent.id).where(PaymentIntent.booking_id.in_(bookings)))
    if slug == "refunds":
        return model.settlement_id.in_(
            select(Settlement.id)
            .join(PaymentIntent, PaymentIntent.id == Settlement.intent_id)
            .where(PaymentIntent.booking_id.in_(bookings))
        )
    if slug == "tickets" or slug == "cancellations":
        return model.item_id.in_(items)
    if slug in _TICKET_CHILDREN:
        return model.ticket_id.in_(select(Ticket.id).where(Ticket.item_id.in_(items)))
    if slug == "exchanges":
        return model.old_item_id.in_(items)
    if slug == "accounts":
        return model.id == ctx.passenger.id if ctx.passenger else false()
    if slug == "preferences":
        return model.account_id == ctx.passenger.id if ctx.passenger else false()
    if slug == "holds":
        return _owned_holds(ctx)
    if slug == "hold-items":
        return model.hold_id.in_(select(Hold.id).where(Hold.tenant_id == ctx.tenant_id, _owned_holds(ctx)))
    if slug == "quotes":
        return model.created_by == ctx.actor_ref
    if slug == "trips":
        return model.status != "draft"
    if slug in ("trip-calls", "policies"):
        return true()
    return false()


def owns_booking(ctx: PrincipalContext, bkg: Booking) -> bool:
    if is_staff(ctx):
        return True
    if ctx.principal_type == "passenger":
        return ctx.passenger is not None and bkg.account_id == ctx.passenger.id
    return ctx.guest_booking_id is not None and ctx.guest_booking_id == bkg.id


def assert_booking_access(ctx: PrincipalContext, bkg: Booking | None) -> None:
    """Deny with the same response as a missing record, so ownership checks never confirm that a record exists."""
    if bkg is None or bkg.tenant_id != ctx.tenant_id or not owns_booking(ctx, bkg):
        raise not_found("BOOKING_NOT_FOUND", "Booking not found or access not verified")


async def assert_item_access(db: AsyncSession, ctx: PrincipalContext, item_id: uuid.UUID) -> None:
    if is_staff(ctx):
        return
    bkg = (
        await db.execute(
            select(Booking).join(BookingItem, BookingItem.booking_id == Booking.id).where(BookingItem.id == item_id)
        )
    ).scalar_one_or_none()
    assert_booking_access(ctx, bkg)


def assert_hold_access(ctx: PrincipalContext, hold: Hold | None) -> None:
    if hold is None or hold.tenant_id != ctx.tenant_id or not (
        is_staff(ctx) or hold.owner_ref in hold_owner_refs(ctx) or hold.created_by == ctx.actor_ref
    ):
        raise not_found("HOLD_NOT_FOUND", "Hold not found")
