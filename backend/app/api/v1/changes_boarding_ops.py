"""M11 Cancellations/Exchanges/Refunds, M12 Boarding/Scans, and M13 Disruptions/Vehicle Swaps Endpoints."""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
import uuid

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Request
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import PrincipalContext, assert_mfa, has_flag, require_permission, verify_station_scope
from app.core.exceptions import conflict, forbidden, not_found, unprocessable
from app.core.ownership import assert_booking_access, assert_hold_access, assert_item_access, is_staff
from app.core.security import ensure_utc, sha256_hex, utc_now
from app.models import (
    Contact,
    BoardingEvent,
    Booking,
    BookingItem,
    Cancellation,
    CashMovement,
    CounterSale,
    DeviceAssignment,
    Exchange,
    Hold,
    Incident,
    LegInventory,
    Manifest,
    Message,
    Notice,
    Operator,
    PaymentIntent,
    Policy,
    Reaccommodation,
    Refund,
    Scan,
    Seat,
    Settlement,
    Shift,
    Station,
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
    assert_row_version,
    canonical_digest,
    check_idempotency,
    next_document_number,
    post_balanced_journal,
    record_audit_event,
    save_idempotency,
    serialize_model,
    transition_doc_status,
)
from app.services.change_service import (
    cancel_departure,
    cancel_item,
    close_open_cases,
    exchange_terms,
    journey_departures,
    move_item_to_hold,
    notify_affected_bookings,
    open_reaccommodation_cases,
    open_refund_requests,
)
from app.services.domain_service import (
    acquire_seat_hold,
    create_price_quote,
    issue_ticket_for_item,
    release_or_expire_hold,
)
from app.services.messaging_service import (
    DISPATCHED_STATES,
    booking_contact,
    dispatch_message,
    queue_booking_message,
)

router = APIRouter()


async def _compute_cancellation_quote(
    db: AsyncSession, item: BookingItem, now
) -> dict[str, Any]:
    """FR-086, FR-087, FR-092, FR-094: Evaluate policy bound at sale against boarding stop departure."""
    policy = (await db.execute(select(Policy).where(Policy.id == item.policy_id))).scalar_one()
    bkg = (await db.execute(select(Booking).where(Booking.id == item.booking_id))).scalar_one()
    traveler = (await db.execute(select(Traveler).where(Traveler.id == item.traveler_id))).scalar_one()
    tc_board = (
        await db.execute(
            select(TripCall).where(TripCall.trip_id == item.trip_id, TripCall.call_id == item.from_call_id)
        )
    ).scalar_one_or_none()
    dep_at = ensure_utc(tc_board.revised_departure or tc_board.departure_at) if tc_board else None
    cutoff_instant = dep_at - timedelta(minutes=policy.cutoff_minutes) if dep_at else None
    within_cutoff = cutoff_instant is None or now <= cutoff_instant
    trip_status = (await db.execute(select(Trip.status).where(Trip.id == item.trip_id))).scalar_one()
    operator_cancelled = trip_status == "cancelled"

    paid_fare = Decimal(str(item.fare)).quantize(Decimal("0.01"))
    penalty = Decimal(str(policy.penalty)).quantize(Decimal("0.01")) if within_cutoff else paid_fare
    # FR-109: the passenger pays nothing when the operator withdrew the departure
    penalty = Decimal("0.00") if operator_cancelled else min(penalty, paid_fare)
    # FR-040 & FR-092: Nonrefundable booking fee retained
    refundable_amount = max(paid_fare - penalty, Decimal("0.00")).quantize(Decimal("0.01"))
    return {
        "item_id": str(item.id),
        "booking_id": str(bkg.id),
        "pnr": bkg.pnr,
        "traveler_name": traveler.name_display,
        "currency": bkg.currency,
        "item_fare": str(paid_fare),
        "retained_fee": str(Decimal(str(bkg.fee_total)).quantize(Decimal("0.01"))),
        "penalty": str(penalty),
        "refundable_amount": str(refundable_amount),
        "policy_id": str(policy.id),
        "policy_version": policy.version,
        "cutoff_minutes": policy.cutoff_minutes,
        "boarding_departure_at": dep_at.isoformat() if dep_at else None,
        "cutoff_instant": cutoff_instant.isoformat() if cutoff_instant else None,
        "eligible": (within_cutoff or operator_cancelled) and item.item_state == "active",
    }


@router.get("/cancellations/{id}/preview")
async def preview_cancellation(
    id: uuid.UUID,
    request: Request,
    ctx: PrincipalContext = Depends(require_permission("chg.cancellations:V")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-CHG-012 (FR-094, AC-094): Pure read-only preview of traveler, policy version, penalty, retained fee, and refund."""
    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    cn = (
        await db.execute(select(Cancellation).where(Cancellation.id == id, Cancellation.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if cn:
        item = (await db.execute(select(BookingItem).where(BookingItem.id == cn.item_id))).scalar_one()
    else:
        # Also allow previewing directly by booking_item_id before a Cancellation row exists!
        item = (
            await db.execute(select(BookingItem).where(BookingItem.id == id, BookingItem.tenant_id == ctx.tenant_id))
        ).scalar_one_or_none()
        if not item:
            raise not_found("CANCELLATION_NOT_FOUND", "Cancellation or booking item not found")
    await assert_item_access(db, ctx, item.id)
    return await _compute_cancellation_quote(db, item, eff_now)


@router.post("/cancellations/{id}/cancel")
async def commit_item_cancellation(
    id: uuid.UUID,
    request: Request,
    payload: dict[str, Any] = Body(default={}),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: PrincipalContext = Depends(require_permission("chg.cancellations:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-CHG-010 (FR-088, FR-089, WF-06): Cancel single item without voiding group; serialize against boarding."""
    op_key = idempotency_key or payload.get("operation_key")
    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    item_id = (
        await db.execute(
            select(Cancellation.item_id).where(Cancellation.id == id, Cancellation.tenant_id == ctx.tenant_id)
        )
    ).scalar_one_or_none() or id
    await assert_item_access(db, ctx, item_id)
    cached = await check_idempotency(db, ctx.tenant_id, f"cancel_commit:{id}", op_key, payload)
    if cached:
        return cached

    cn = (
        await db.execute(
            select(Cancellation)
            .where(Cancellation.id == id, Cancellation.tenant_id == ctx.tenant_id)
            .with_for_update()
        )
    ).scalar_one_or_none()

    if cn is None:
        # Convenience: allow passing booking_item_id directly as {id}
        item = (
            await db.execute(
                select(BookingItem)
                .where(BookingItem.id == id, BookingItem.tenant_id == ctx.tenant_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if not item:
            raise not_found("CANCELLATION_NOT_FOUND", "Cancellation not found")
        calc = await _compute_cancellation_quote(db, item, eff_now)
        cn = Cancellation(
            tenant_id=ctx.tenant_id,
            created_by=ctx.actor_ref,
            item_id=item.id,
            policy_id=item.policy_id,
            reason_code=str(payload.get("reason") or payload.get("reason_code") or "VOLUNTARY"),
            requested_at=eff_now,
            penalty=Decimal(calc["penalty"]),
            state_code="preview",
        )
        db.add(cn)
        await db.flush()
    else:
        assert_row_version(cn, payload.get("row_version"))
        item = (
            await db.execute(select(BookingItem).where(BookingItem.id == cn.item_id).with_for_update())
        ).scalar_one()

    calc = await _compute_cancellation_quote(db, item, eff_now)
    override = bool(payload.get("supervisor_override"))
    reason = str(payload.get("reason") or payload.get("reason_code") or "").strip()
    if override:
        # BR-AUD-01: waiving the cutoff is a privileged decision with a recorded reason
        assert_mfa(ctx)
        if ctx.role_code not in ("SUP", "SYS"):
            raise forbidden("SUPERVISOR_REQUIRED", "Only a Station Supervisor can cancel after the cutoff")
        if not reason:
            raise unprocessable("REASON_REQUIRED", "A reason is mandatory for a cutoff override")
    if not calc["eligible"] and not override and item.item_state == "active":
        boarded = (
            await db.execute(select(Ticket.id).where(Ticket.item_id == item.id, Ticket.status == "boarded").limit(1))
        ).scalar_one_or_none()
        if not boarded:
            raise conflict("CUTOFF_PASSED", "Cancellation cutoff at boarding stop has passed")

    bkg = await cancel_item(
        db, ctx.tenant_id, ctx.actor_ref, item, cn, Decimal(calc["penalty"]), eff_now
    )
    await record_audit_event(
        db,
        ctx.tenant_id,
        ctx.actor_ref,
        "ITEM_CANCELLED_OVERRIDE" if override else "ITEM_CANCELLED",
        f"booking:{bkg.id}",
        reason or cn.reason_code,
        {"item_id": str(item.id), "penalty": calc["penalty"]},
    )
    await close_open_cases(db, item.id, "DECLINED_REFUND_ELIGIBLE")
    refunds = await open_refund_requests(
        db, ctx.tenant_id, ctx.actor_ref, bkg, Decimal(calc["refundable_amount"]), eff_now, f"cancel:{cn.id}",
        cancel_id=cn.id, requested_by=ctx.staff.id if ctx.staff else None,
    )

    res = {
        **serialize_model(cn),
        "refunds": [serialize_model(r) for r in refunds],
        "refundable_amount": calc["refundable_amount"],
        "retained_fee": calc["retained_fee"],
        "booking_status": bkg.status,
    }
    await save_idempotency(db, ctx.tenant_id, ctx.actor_ref, f"cancel_commit:{id}", op_key, payload, 200, res)
    await db.commit()
    return res


@router.get("/booking-items/{id}/departures")
async def list_replacement_departures(
    id: uuid.UUID,
    request: Request,
    ctx: PrincipalContext = Depends(require_permission("chg.exchanges:V")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """FR-090, FR-108: departures this traveler can move to: the same two stops, free seats and the price difference."""
    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    await assert_item_access(db, ctx, id)
    item = (
        await db.execute(select(BookingItem).where(BookingItem.id == id, BookingItem.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not item:
        raise not_found("BOOKING_ITEM_NOT_FOUND", "Traveler booking not found")
    return {"items": await journey_departures(db, ctx.tenant_id, item, eff_now)}


@router.get("/exchanges/{id}/preview")
async def preview_exchange(
    id: uuid.UUID,
    ctx: PrincipalContext = Depends(require_permission("chg.exchanges:V")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-CHG-019 (FR-094): Preview original entitlement, replacement hold quote, and signed fare_delta."""
    ex = (
        await db.execute(select(Exchange).where(Exchange.id == id, Exchange.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not ex:
        raise not_found("EXCHANGE_NOT_FOUND", "Exchange not found")
    await assert_item_access(db, ctx, ex.old_item_id)
    old_item = (await db.execute(select(BookingItem).where(BookingItem.id == ex.old_item_id))).scalar_one()
    new_hold = (await db.execute(select(Hold).where(Hold.id == ex.new_hold_id))).scalar_one()
    traveler = (await db.execute(select(Traveler).where(Traveler.id == old_item.traveler_id))).scalar_one()
    pol = (await db.execute(select(Policy).where(Policy.id == old_item.policy_id))).scalar_one()
    if ex.status in ("proposed", "secured"):
        terms = await exchange_terms(db, old_item, new_hold)
        new_fare, delta = terms.new_fare, terms.delta
    else:
        new_fare, delta = old_item.fare, ex.fare_delta
    return {
        "exchange_id": str(ex.id),
        "status": ex.status,
        "traveler_name": traveler.name_display,
        "old_item_id": str(old_item.id),
        "old_fare": str(old_item.fare.quantize(Decimal("0.01"))),
        "new_hold_id": str(new_hold.id),
        "new_fare": str(new_fare.quantize(Decimal("0.01"))),
        "fare_delta": str(delta.quantize(Decimal("0.01"))),
        "additional_payment_required": delta > Decimal("0") and ex.settlement_id is None,
        "counter_cash_eligible": delta > Decimal("0") and ex.settlement_id is None,
        "credit_due": str((-delta).quantize(Decimal("0.01"))) if delta < Decimal("0") else "0.00",
        "policy_version": pol.version,
    }


@router.post("/exchanges/{id}/settle-cash")
async def settle_exchange_cash(
    id: uuid.UUID,
    request: Request,
    payload: dict[str, Any] = Body(default={}),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: PrincipalContext = Depends(require_permission("fin.shifts:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """FR-091 / FR-112: Settle positive exchange fare difference in cash against an open counter shift."""
    if not is_staff(ctx) or not ctx.staff:
        raise forbidden("STAFF_REQUIRED", "Only station counter staff can settle exchange differences in cash")
    op_key = str(idempotency_key or payload.get("operation_key") or f"ex-cash:{id}")
    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    cached = await check_idempotency(db, ctx.tenant_id, f"exchange_cash:{id}", op_key, payload)
    if cached:
        return cached

    ex = (
        await db.execute(
            select(Exchange).where(Exchange.id == id, Exchange.tenant_id == ctx.tenant_id).with_for_update()
        )
    ).scalar_one_or_none()
    if not ex:
        raise not_found("EXCHANGE_NOT_FOUND", "Exchange not found")
    if ex.status not in ("proposed", "secured"):
        raise conflict("INVALID_STATE", f"Cannot settle cash for an exchange in status {ex.status}")
    if ex.settlement_id is not None:
        raise conflict("ALREADY_SETTLED", "This exchange fare difference is already settled")

    old_item = (
        await db.execute(select(BookingItem).where(BookingItem.id == ex.old_item_id).with_for_update())
    ).scalar_one()
    bkg = (await db.execute(select(Booking).where(Booking.id == old_item.booking_id))).scalar_one()
    new_hold = (
        await db.execute(select(Hold).where(Hold.id == ex.new_hold_id).with_for_update())
    ).scalar_one_or_none()
    if not new_hold or new_hold.status != "active" or (ensure_utc(new_hold.expires_at) or eff_now) <= eff_now:
        raise conflict("REPLACEMENT_HOLD_INVALID", "Replacement seat hold expired or unavailable")

    terms = await exchange_terms(db, old_item, new_hold)
    ex.fare_delta = terms.delta
    if terms.delta <= Decimal("0.00"):
        raise conflict("NO_POSITIVE_DELTA", "No positive fare difference is due on this exchange")

    shift_id_raw = payload.get("shift_id")
    if shift_id_raw:
        shift = (
            await db.execute(
                select(Shift)
                .where(Shift.id == uuid.UUID(str(shift_id_raw)), Shift.tenant_id == ctx.tenant_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
    else:
        shift = (
            await db.execute(
                select(Shift)
                .where(
                    Shift.tenant_id == ctx.tenant_id,
                    Shift.cashier_id == ctx.staff.id,
                    Shift.status == "open",
                    Shift.currency == terms.currency,
                )
                .with_for_update()
            )
        ).scalars().first()
    if not shift or shift.status != "open":
        raise conflict("OPEN_SHIFT_REQUIRED", "An open counter cash shift in the booking currency is required")
    verify_station_scope(ctx, shift.station_id)
    if shift.currency != terms.currency:
        raise conflict("CURRENCY_MISMATCH", f"Open shift currency {shift.currency} does not match {terms.currency}")

    op_row = (await db.execute(select(Operator).where(Operator.id == ctx.tenant_id))).scalar_one()
    rate_snap = Decimal(str(op_row.exchange_rate_khr or settings.DEFAULT_EXCHANGE_RATE_KHR))
    pi_doc = await next_document_number(db, ctx.tenant_id, "PAY", eff_now.year)
    pi = PaymentIntent(
        tenant_id=ctx.tenant_id,
        created_by=ctx.actor_ref,
        doc_number=pi_doc,
        status="captured",
        booking_id=bkg.id,
        exchange_id=ex.id,
        amount=terms.delta,
        currency=terms.currency,
        provider_ref=f"CASH-EX-{shift.doc_number}-{pi_doc}",
        operation_key=f"ex-cash:{ex.id}:{op_key}",
        tender_code="CASH",
    )
    db.add(pi)
    await db.flush()

    stl = Settlement(
        tenant_id=ctx.tenant_id,
        created_by=ctx.actor_ref,
        intent_id=pi.id,
        amount=terms.delta,
        currency=terms.currency,
        captured_at=eff_now,
        tender_currency=shift.currency,
        tender_amount=terms.delta,
        rate_snapshot=rate_snap,
    )
    db.add(stl)
    await db.flush()

    db.add(
        CounterSale(
            tenant_id=ctx.tenant_id,
            created_by=ctx.actor_ref,
            booking_id=bkg.id,
            shift_id=shift.id,
            agent_id=ctx.staff.id,
            tender_type="CASH",
        )
    )
    db.add(
        CashMovement(
            tenant_id=ctx.tenant_id,
            created_by=ctx.actor_ref,
            shift_id=shift.id,
            booking_id=bkg.id,
            amount=terms.delta,
            movement_type="RECEIPT",
        )
    )
    await post_balanced_journal(
        db,
        ctx.tenant_id,
        ctx.actor_ref,
        event_ref=f"EXCHANGE-CASH-{ex.doc_number}",
        currency=terms.currency,
        lines=[
            ("100", terms.delta, Decimal("0.00"), f"Counter cash exchange difference for {bkg.pnr}"),
            ("230", Decimal("0.00"), terms.delta, f"Deferred exchange fare delta for {bkg.pnr}"),
        ],
        settlement_id=stl.id,
    )

    ex.settlement_id = stl.id
    if ex.status == "proposed":
        transition_doc_status(ex, "secured")
    ex.row_version += 1
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "EXCHANGE_CASH_SETTLED", f"exchange:{ex.id}", None,
        {"shift_id": str(shift.id), "amount": str(terms.delta), "currency": terms.currency},
    )
    res = {**serialize_model(ex), "settlement": serialize_model(stl), "payment_intent": serialize_model(pi)}
    await save_idempotency(db, ctx.tenant_id, ctx.actor_ref, f"exchange_cash:{id}", op_key, payload, 200, res)
    await db.commit()
    if payload.get("finish"):
        # The passenger chose the seat and has now paid for it: hand over the new ticket in the same visit.
        # The cash is recorded either way, so a refusal here is reported instead of hiding the receipt.
        try:
            res["committed"] = await commit_exchange(id, request, {}, None, ctx, db)
        except HTTPException as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {}
            res["commit_error"] = detail.get("message") or str(exc.detail)
    return res


@router.post("/exchanges/{id}/exchange")
async def commit_exchange(
    id: uuid.UUID,
    request: Request,
    payload: dict[str, Any] = Body(default={}),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: PrincipalContext = Depends(require_permission("chg.exchanges:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-CHG-017 (FR-078, FR-090, FR-091, WF-07): Secure replacement & positive delta before relinquishing original."""
    op_key = idempotency_key or payload.get("operation_key")
    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    ex = (
        await db.execute(
            select(Exchange).where(Exchange.id == id, Exchange.tenant_id == ctx.tenant_id).with_for_update()
        )
    ).scalar_one_or_none()
    if not ex:
        raise not_found("EXCHANGE_NOT_FOUND", "Exchange not found")
    await assert_item_access(db, ctx, ex.old_item_id)
    cached = await check_idempotency(db, ctx.tenant_id, f"exchange_commit:{id}", op_key, payload)
    if cached:
        return cached
    assert_row_version(ex, payload.get("row_version"))
    if ex.status not in ("proposed", "secured"):
        raise conflict("INVALID_STATE", f"This exchange is already {ex.status}")

    old_item = (
        await db.execute(select(BookingItem).where(BookingItem.id == ex.old_item_id).with_for_update())
    ).scalar_one()
    bkg = (await db.execute(select(Booking).where(Booking.id == old_item.booking_id))).scalar_one()
    old_tkts = (
        await db.execute(select(Ticket).where(Ticket.item_id == old_item.id).with_for_update())
    ).scalars().all()
    if any(t.status == "boarded" for t in old_tkts):
        raise conflict("ALREADY_BOARDED", "Cannot exchange an already-boarded ticket")
    if old_item.item_state != "active" or bkg.status != "confirmed":
        raise conflict("INVALID_STATE", "Only an active item on a confirmed booking can be exchanged")
    if not (await _compute_cancellation_quote(db, old_item, eff_now))["eligible"]:
        raise conflict("CUTOFF_PASSED", "The change cutoff at the boarding stop has passed (FR-087)")

    # FR-090 / AC-090: Verify replacement hold is active & unexpired BEFORE touching old ticket!
    new_hold = (
        await db.execute(select(Hold).where(Hold.id == ex.new_hold_id).with_for_update())
    ).scalar_one_or_none()
    if not new_hold or new_hold.status != "active" or (ensure_utc(new_hold.expires_at) or eff_now) <= eff_now:
        raise conflict(
            "REPLACEMENT_HOLD_INVALID",
            "Replacement seat hold expired or unavailable; original ticket preserved (FR-090)",
        )
    assert_hold_access(ctx, new_hold)

    terms = await exchange_terms(db, old_item, new_hold)
    ex.fare_delta = terms.delta

    # FR-091 / AC-091: only money captured for this very exchange covers its fare difference
    if terms.delta > Decimal("0.00"):
        paid = (
            (
                await db.execute(
                    select(Settlement)
                    .join(PaymentIntent, PaymentIntent.id == Settlement.intent_id)
                    .where(Settlement.id == ex.settlement_id, PaymentIntent.exchange_id == ex.id)
                )
            ).scalar_one_or_none()
            if ex.settlement_id
            else None
        )
        if not paid or paid.currency != terms.currency or paid.amount < terms.delta:
            raise conflict(
                "FARE_DIFFERENCE_UNPAID",
                f"Positive fare difference of {terms.currency} {terms.delta} must be settled before exchange commits (FR-091)",
            )

    if ex.status == "proposed":
        transition_doc_status(ex, "secured")
    new_tkt = await move_item_to_hold(
        db, ctx.tenant_id, ctx.actor_ref, old_item, new_hold, eff_now, "EXCHANGE"
    )
    old_item.fare = terms.new_fare
    ex.new_item_id = old_item.id
    transition_doc_status(ex, "committed")

    # FR-091: When exchanging to a cheaper seat (negative delta), open a Refund request for the credit
    # unless the caller explicitly chooses to forfeit the difference.
    credit_refund_obj: Refund | None = None
    forfeit_diff = bool(payload.get("forfeit_difference", False))
    if terms.delta < Decimal("0.00") and not forfeit_diff:
        credits = await open_refund_requests(
            db, ctx.tenant_id, ctx.actor_ref, bkg, -terms.delta, eff_now, f"ex-credit:{ex.id}",
            requested_by=ctx.staff.id if ctx.staff else None,
        )
        credit_refund_obj = credits[0] if credits else None
    await close_open_cases(db, old_item.id, "ACCEPTED_CONFIRMED", old_item.trip_id)

    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "EXCHANGE_COMMITTED", f"booking:{bkg.id}", None,
        {
            "exchange_id": str(ex.id),
            "fare_delta": str(terms.delta),
            "credit_refund_id": str(credit_refund_obj.id) if credit_refund_obj else None,
            "forfeit_difference": forfeit_diff,
        },
    )

    res = {
        **serialize_model(ex),
        "new_ticket": serialize_model(new_tkt),
        "credit_refund": serialize_model(credit_refund_obj) if credit_refund_obj else None,
    }
    await save_idempotency(db, ctx.tenant_id, ctx.actor_ref, f"exchange_commit:{id}", op_key, payload, 200, res)
    await db.commit()
    return res


@router.post("/refunds/request")
async def request_refund(
    request: Request,
    payload: dict[str, Any] = Body(...),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: PrincipalContext = Depends(require_permission("chg.refunds:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-CHG-024 (FR-092, FR-093, SEC-14): Compute/validate refund & cap cumulative refunds at captured amount."""
    op_key = str(idempotency_key or payload.get("operation_key") or "")
    if not op_key:
        raise unprocessable("OPERATION_KEY_REQUIRED", "operation_key or Idempotency-Key is required")
    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    settlement_id = uuid.UUID(str(payload["settlement_id"]))
    stl = (
        await db.execute(
            select(Settlement).where(Settlement.id == settlement_id, Settlement.tenant_id == ctx.tenant_id).with_for_update()
        )
    ).scalar_one_or_none()
    if not stl:
        raise not_found("SETTLEMENT_NOT_FOUND", "Source settlement not found")
    paid_for = (
        await db.execute(
            select(Booking)
            .join(PaymentIntent, PaymentIntent.booking_id == Booking.id)
            .where(PaymentIntent.id == stl.intent_id)
        )
    ).scalar_one()
    assert_booking_access(ctx, paid_for)
    cached = await check_idempotency(db, ctx.tenant_id, "refunds_request", op_key, payload)
    if cached:
        return cached

    cancel_id = uuid.UUID(str(payload["cancel_id"])) if payload.get("cancel_id") else None
    if cancel_id:
        cn = (
            await db.execute(
                select(Cancellation).where(Cancellation.id == cancel_id, Cancellation.tenant_id == ctx.tenant_id)
            )
        ).scalar_one_or_none()
        if not cn:
            raise not_found("CANCELLATION_NOT_FOUND", "Cancellation not found")
        # Reject duplicate refund for same cancel_id (AC-093)
        dup_cn_rf = (
            await db.execute(
                select(Refund).where(
                    Refund.tenant_id == ctx.tenant_id,
                    Refund.cancel_id == cn.id,
                    Refund.status != "rejected",
                )
            )
        ).scalars().first()
        if dup_cn_rf:
            raise conflict("DUPLICATE_ITEM_REFUND", "An active refund already exists for this cancelled item")
        item = (await db.execute(select(BookingItem).where(BookingItem.id == cn.item_id))).scalar_one()
        computed_amt = max(item.fare - cn.penalty, Decimal("0.00")).quantize(Decimal("0.01"))
        req_amt = Decimal(str(payload.get("amount") or computed_amt)).quantize(Decimal("0.01"))
        if req_amt > computed_amt:
            raise conflict("REFUND_EXCEEDS_ELIGIBLE", f"Requested refund {req_amt} exceeds policy eligible {computed_amt}")
        if cn.state_code != "committed" or item.booking_id != paid_for.id:
            raise conflict("INVALID_STATE", "The cancellation is not committed or belongs to another booking")
    elif not is_staff(ctx):
        raise unprocessable("CANCELLATION_REQUIRED", "cancel_id is required to request a refund")
    else:
        req_amt = Decimal(str(payload["amount"])).quantize(Decimal("0.01"))

    if req_amt <= Decimal("0.00"):
        raise unprocessable("NONPOSITIVE_REFUND", "Refund amount must be positive")

    # FR-093 / AC-093 / SEC-14: Cap cumulative refunds against captured settlement amount
    prior_refunds = (
        await db.execute(
            select(Refund).where(
                Refund.settlement_id == stl.id,
                Refund.status != "rejected",
            )
        )
    ).scalars().all()
    prior_sum = sum((r.amount for r in prior_refunds), Decimal("0.00"))
    if prior_sum + req_amt > stl.amount:
        raise conflict(
            "REFUND_CEILING_EXCEEDED",
            f"Cumulative refunds ({prior_sum + req_amt}) exceed captured settlement ({stl.amount}) (FR-093)",
        )

    doc_no = await next_document_number(db, ctx.tenant_id, "RFD", eff_now.year)
    rf = Refund(
        tenant_id=ctx.tenant_id,
        created_by=ctx.actor_ref,
        doc_number=doc_no,
        status="requested",
        idempotency_digest=canonical_digest(payload),
        cancel_id=cancel_id,
        settlement_id=stl.id,
        amount=req_amt,
        operation_key=op_key,
        requested_by=ctx.staff.id if ctx.staff else None,
        currency=stl.currency,
    )
    db.add(rf)
    await db.flush()
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "REFUND_REQUESTED", f"refund:{rf.id}", None, {"amount": str(req_amt)}
    )
    res = serialize_model(rf)
    await save_idempotency(db, ctx.tenant_id, ctx.actor_ref, "refunds_request", op_key, payload, 200, res)
    await db.commit()
    return res


@router.post("/refunds/{id}/approve")
async def approve_refund(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("chg.refunds:M", require_mfa=True)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-CHG-022 (FR-004, AC-004, SEC-05, SEC-07): Require MFA + Separation of Duties (approver != requester)."""
    # FR-004: approving needs the approve right itself; holding manage on the module is not enough
    if not has_flag(ctx, "CHG", "approve"):
        raise forbidden("PERMISSION_DENIED", "Your role cannot approve refunds")
    rf = (
        await db.execute(select(Refund).where(Refund.id == id, Refund.tenant_id == ctx.tenant_id).with_for_update())
    ).scalar_one_or_none()
    if not rf:
        raise not_found("REFUND_NOT_FOUND", "Refund not found")
    assert_row_version(rf, payload.get("row_version"))

    # SEC-05: Separation of duties — reject self-approval!
    if ctx.staff and rf.requested_by and rf.requested_by == ctx.staff.id:
        raise forbidden(
            "SEPARATION_OF_DUTIES_VIOLATION",
            "Approver cannot be the same staff principal who requested the refund (SEC-05)",
        )

    stl = (await db.execute(select(Settlement).where(Settlement.id == rf.settlement_id))).scalar_one()
    other_approved = (
        await db.execute(
            select(Refund).where(
                Refund.settlement_id == stl.id,
                Refund.id != rf.id,
                Refund.status.in_(["approved", "submitted", "paid"]),
            )
        )
    ).scalars().all()
    if sum((r.amount for r in other_approved), Decimal("0")) + rf.amount > stl.amount:
        raise conflict("REFUND_CEILING_EXCEEDED", "Cumulative refunds exceed captured settlement")

    rf.approved_by = ctx.staff.id if ctx.staff else None
    transition_doc_status(rf, "approved")
    await record_audit_event(db, ctx.tenant_id, ctx.actor_ref, "REFUND_APPROVED", f"refund:{rf.id}")
    await db.commit()
    return serialize_model(rf)


async def _tell_passenger_refund_paid(db: AsyncSession, ctx: PrincipalContext, rf: Refund) -> None:
    booking_id, pnr = (
        await db.execute(
            select(Booking.id, Booking.pnr)
            .join(PaymentIntent, PaymentIntent.booking_id == Booking.id)
            .join(Settlement, Settlement.intent_id == PaymentIntent.id)
            .where(Settlement.id == rf.settlement_id)
        )
    ).one()
    await queue_booking_message(
        db, ctx.tenant_id, ctx.actor_ref, booking_id, "REFUND_PAID", f"refund_paid:{rf.id}",
        f"Booking {pnr}: your refund of {rf.currency} {rf.amount.quantize(Decimal('0.01'))} has been paid.",
    )


async def _refund_drawer(
    db: AsyncSession, ctx: PrincipalContext, rf: Refund, intent: PaymentIntent, shift_id: Any
) -> Shift:
    """The drawer that pays a cash refund: the one named, else the caller's own, else the one that took the sale."""
    open_in_currency = select(Shift).where(
        Shift.tenant_id == ctx.tenant_id, Shift.status == "open", Shift.currency == rf.currency
    )
    candidates = (
        [open_in_currency.where(Shift.id == uuid.UUID(str(shift_id)))]
        if shift_id
        else [
            open_in_currency.where(Shift.cashier_id == (ctx.staff.id if ctx.staff else None)),
            open_in_currency.join(CounterSale, CounterSale.shift_id == Shift.id).where(
                CounterSale.booking_id == intent.booking_id
            ),
        ]
    )
    for stmt in candidates:
        shift = (await db.execute(stmt.with_for_update())).scalars().first()
        if shift:
            verify_station_scope(ctx, shift.station_id)
            return shift
    raise conflict("OPEN_SHIFT_REQUIRED", f"A cash refund is paid from a drawer; open a {rf.currency} cash shift first")


@router.post("/refunds/{id}/submit")
async def submit_refund(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: PrincipalContext = Depends(require_permission("chg.refunds:M", require_mfa=True)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-CHG-023 (Appendix F EX-02): Submit approved refund to PSP/cash and post balanced journal DR 230 / CR 100."""
    op_key = idempotency_key or payload.get("operation_key")
    cached = await check_idempotency(db, ctx.tenant_id, f"refund_submit:{id}", op_key, payload)
    if cached:
        return cached

    rf = (
        await db.execute(select(Refund).where(Refund.id == id, Refund.tenant_id == ctx.tenant_id).with_for_update())
    ).scalar_one_or_none()
    if not rf:
        raise not_found("REFUND_NOT_FOUND", "Refund not found")
    assert_row_version(rf, payload.get("row_version"))
    if rf.status == "submitted":
        # The provider has confirmed a refund that was submitted earlier
        evidence = str(payload.get("provider_ref") or "").strip()
        if not evidence:
            raise unprocessable("EVIDENCE_REQUIRED", "The provider's refund reference is required to mark it paid")
        rf.provider_ref = evidence
        transition_doc_status(rf, "paid")
        await record_audit_event(db, ctx.tenant_id, ctx.actor_ref, "REFUND_PAID", f"refund:{rf.id}", evidence)
        await _tell_passenger_refund_paid(db, ctx, rf)
        res = serialize_model(rf)
        await save_idempotency(db, ctx.tenant_id, ctx.actor_ref, f"refund_submit:{id}", op_key, payload, 200, res)
        await db.commit()
        return res
    if rf.status != "approved":
        raise conflict("INVALID_STATE", "Refund must be approved before submission")

    transition_doc_status(rf, "submitted")
    intent = (
        await db.execute(
            select(PaymentIntent)
            .join(Settlement, Settlement.intent_id == PaymentIntent.id)
            .where(Settlement.id == rf.settlement_id)
        )
    ).scalar_one()
    if intent.tender_code == "CASH":
        # FR-114 / AC-116: cash leaves a named open drawer, so it lowers that shift's expected cash
        shift = await _refund_drawer(db, ctx, rf, intent, payload.get("shift_id"))
        db.add(
            CashMovement(
                tenant_id=ctx.tenant_id,
                created_by=ctx.actor_ref,
                shift_id=shift.id,
                booking_id=intent.booking_id,
                amount=rf.amount,
                movement_type="PAYOUT",
            )
        )
        rf.provider_ref = f"CASH-{shift.doc_number}"
        transition_doc_status(rf, "paid")
    else:
        rf.provider_ref = f"PSP-RFD-{rf.doc_number}"
        # With a live gateway the refund stays "submitted" until the provider's reference is recorded
        if not settings.PSP_GATEWAY_URL.strip():
            transition_doc_status(rf, "paid")
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "REFUND_SUBMITTED", f"refund:{rf.id}", rf.provider_ref
    )
    if rf.status == "paid":
        await _tell_passenger_refund_paid(db, ctx, rf)

    # Appendix F EX-02: DR 230 Passenger advances / CR 100 Cash or PSP clearing
    await post_balanced_journal(
        db,
        ctx.tenant_id,
        ctx.actor_ref,
        event_ref=f"refund:{rf.id}",
        currency=rf.currency,
        lines=[
            ("230", rf.amount, Decimal("0.0000"), f"Refund unearned fare {rf.doc_number}"),
            ("100", Decimal("0.0000"), rf.amount, f"Cash/PSP payout {rf.doc_number}"),
        ],
        settlement_id=rf.settlement_id,
    )
    res = serialize_model(rf)
    await save_idempotency(db, ctx.tenant_id, ctx.actor_ref, f"refund_submit:{id}", op_key, payload, 200, res)
    await db.commit()
    return res


# --- M12: Boarding and Manifests ---
def _assert_device_holder(ctx: PrincipalContext, dev: DeviceAssignment) -> None:
    """FR-097: a scanner is used by the crew member it was assigned to; supervisors may take one over."""
    if ctx.role_code == "CREW" and (not ctx.staff or dev.staff_id != ctx.staff.id):
        raise forbidden("DEVICE_NOT_ASSIGNED", "This scanner is assigned to another crew member")


@router.post("/manifests/generate")
async def generate_stop_manifest(
    request: Request,
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(require_permission("brd.manifests:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-BRD-005 (FR-095..FR-098, FR-103, NFR-34): Stop-specific manifest stamped with revision & generation time."""
    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    trip_id = uuid.UUID(str(payload["trip_id"]))
    call_id = uuid.UUID(str(payload["call_id"]))

    # FR-097, FR-098, SEC-03: If device_assignment_id supplied (or CREW role), enforce assigned trip & non-revoked device!
    dev_id = payload.get("device_assignment_id")
    if dev_id or ctx.role_code == "CREW":
        if dev_id:
            dev = (
                await db.execute(
                    select(DeviceAssignment).where(
                        DeviceAssignment.id == uuid.UUID(str(dev_id)),
                        DeviceAssignment.tenant_id == ctx.tenant_id,
                    )
                )
            ).scalar_one_or_none()
        else:
            dev = (
                await db.execute(
                    select(DeviceAssignment).where(
                        DeviceAssignment.tenant_id == ctx.tenant_id,
                        DeviceAssignment.staff_id == ctx.staff.id,
                        DeviceAssignment.trip_id == trip_id,
                        DeviceAssignment.revoked.is_(False),
                    )
                    .order_by(DeviceAssignment.expires_at.desc())
                )
            ).scalars().first()
            if dev is None:
                raise forbidden("WRONG_TRIP_SCOPE", "You have no active device assigned to this departure")
        if not dev or dev.revoked or (ensure_utc(dev.expires_at) or eff_now) <= eff_now:
            raise forbidden("DEVICE_REVOKED_OR_EXPIRED", "Scanner device access is revoked or expired")
        if dev.trip_id != trip_id:
            raise forbidden("WRONG_TRIP_SCOPE", "Device is restricted to its assigned departure")
        _assert_device_holder(ctx, dev)

    call = (
        await db.execute(select(StopCall).where(StopCall.id == call_id, StopCall.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not call:
        raise not_found("STOP_CALL_NOT_FOUND", "Stop call not found")
    station = (await db.execute(select(Station).where(Station.id == call.station_id))).scalar_one()

    # FR-095 / AC-095: Filter strictly by (trip_id, from_call_id == call_id) so downstream riders do NOT appear!
    items = (
        await db.execute(
            select(BookingItem).where(
                BookingItem.tenant_id == ctx.tenant_id,
                BookingItem.trip_id == trip_id,
                BookingItem.from_call_id == call_id,
                BookingItem.item_state == "active",
            )
        )
    ).scalars().all()

    entries: list[dict[str, Any]] = []
    for it in items:
        tkt = (
            await db.execute(
                select(Ticket).where(Ticket.item_id == it.id, Ticket.status.in_(["issued", "boarded"]))
            )
        ).scalars().first()
        if not tkt:
            continue
        seat = (await db.execute(select(Seat).where(Seat.id == it.seat_id))).scalar_one()
        trv = (await db.execute(select(Traveler).where(Traveler.id == it.traveler_id))).scalar_one()
        bkg = (await db.execute(select(Booking).where(Booking.id == it.booking_id))).scalar_one()
        # NFR-34: Minimal manifest — ZERO payment credentials and ZERO passenger phone/email!
        entries.append(
            {
                "ticket_id": str(tkt.id),
                "serial": tkt.serial,
                "revision": tkt.revision,
                "pnr": bkg.pnr,
                "seat_label": seat.seat_label,
                "traveler_name": trv.name_display,
                "category": trv.category,
                "assistance_code": trv.assistance_code,
                "pickup_station_code": station.code,
                "status": tkt.status,
            }
        )
    entries.sort(key=lambda e: e["seat_label"])

    prior_revs = (
        await db.execute(
            select(Manifest.revision).where(Manifest.trip_id == trip_id, Manifest.call_id == call_id)
        )
    ).scalars().all()
    next_rev = (max(prior_revs) + 1) if prior_revs else 1

    mf = Manifest(
        tenant_id=ctx.tenant_id,
        created_by=ctx.actor_ref,
        trip_id=trip_id,
        call_id=call_id,
        revision=next_rev,
        generated_at=eff_now,
        entries=entries,
        offline_mode=bool(payload.get("offline_mode", False)),
    )
    db.add(mf)
    await db.commit()
    return serialize_model(mf)


@router.post("/scans/board")
async def board_ticket_scan(
    request: Request,
    payload: dict[str, Any] = Body(...),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: PrincipalContext = Depends(require_permission("brd.scans:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-BRD-014 (FR-097..FR-100, SEC-21, WF-08): Verify device assignment, current token, trip & pickup under boarding lock."""
    op_key = idempotency_key or payload.get("operation_key")
    cached = await check_idempotency(db, ctx.tenant_id, "scans_board", op_key, payload)
    if cached:
        return cached

    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    dev_id = uuid.UUID(str(payload["device_assignment_id"]))
    trip_id = uuid.UUID(str(payload["trip_id"]))
    call_id = uuid.UUID(str(payload["call_id"]))

    dev = (
        await db.execute(
            select(DeviceAssignment).where(
                DeviceAssignment.id == dev_id, DeviceAssignment.tenant_id == ctx.tenant_id
            )
        )
    ).scalar_one_or_none()
    if not dev or dev.revoked or (ensure_utc(dev.expires_at) or eff_now) <= eff_now:
        raise forbidden("DEVICE_REVOKED_OR_EXPIRED", "Scanner device is revoked or shift expired")
    if dev.trip_id != trip_id:
        raise forbidden("DEVICE_TRIP_MISMATCH", "Scanner device is not assigned to this departure")
    _assert_device_holder(ctx, dev)
    trip_status = (await db.execute(select(Trip.status).where(Trip.id == trip_id))).scalar_one()
    # "departed" means it left the first stop: travelers still board at the later ones
    if trip_status not in ("published", "boarding", "departed"):
        raise conflict("TRIP_NOT_BOARDING", f"This departure is {trip_status} and cannot board travelers")

    # Resolve ticket via opaque credential OR ticket_id
    opaque_token = payload.get("opaque_credential") or payload.get("token")
    tok_row: TicketToken | None = None
    tkt: Ticket | None = None
    if opaque_token:
        digest = sha256_hex(str(opaque_token).strip())
        tok_row = (
            await db.execute(
                select(TicketToken).where(
                    TicketToken.tenant_id == ctx.tenant_id, TicketToken.token_digest == digest
                )
            )
        ).scalar_one_or_none()
        if not tok_row:
            raise unprocessable("INVALID_CREDENTIAL", "Unrecognized boarding credential")
        tkt = (
            await db.execute(select(Ticket).where(Ticket.id == tok_row.ticket_id).with_for_update())
        ).scalar_one_or_none()
    elif payload.get("ticket_id"):
        tkt = (
            await db.execute(
                select(Ticket)
                .where(Ticket.id == uuid.UUID(str(payload["ticket_id"])), Ticket.tenant_id == ctx.tenant_id)
                .with_for_update()
            )
        ).scalar_one_or_none()

    if not tkt:
        raise not_found("TICKET_NOT_FOUND", "Ticket not found")

    item = (await db.execute(select(BookingItem).where(BookingItem.id == tkt.item_id).with_for_update())).scalar_one()

    def _record_denial(outcome: str) -> Scan:
        sc_den = Scan(
            tenant_id=ctx.tenant_id,
            created_by=ctx.actor_ref,
            device_assignment_id=dev.id,
            ticket_id=tkt.id,
            trip_id=trip_id,
            call_id=call_id,
            scanned_at=eff_now,
            outcome_code=outcome,
        )
        db.add(sc_den)
        return sc_den

    # FR-080 / SEC-21: Superseded or inactive token
    if (tok_row and not tok_row.active) or tkt.status == "superseded":
        _record_denial("SUPERSEDED")
        await db.commit()
        raise conflict("SUPERSEDED", "Presented ticket revision has been superseded")

    if tkt.status == "void" or item.item_state == "cancelled":
        _record_denial("VOID_TICKET")
        await db.commit()
        raise conflict("INVALID_STATE", "Ticket has been cancelled/voided")

    snap = tkt.snapshot or {}
    shown = {k: snap.get(k) for k in ("traveler_name", "seat_label", "service_code", "service_date", "from_station_name")}

    # FR-100 / AC-100: Explicit WRONG_TRIP and WRONG_STOP rejections
    if item.trip_id != trip_id:
        sc_den = _record_denial("WRONG_TRIP")
        await db.commit()
        return {**serialize_model(sc_den), **shown, "accepted": False, "reason": "WRONG_TRIP"}

    if item.from_call_id != call_id:
        sc_den = _record_denial("WRONG_STOP")
        await db.commit()
        return {**serialize_model(sc_den), **shown, "accepted": False, "reason": "WRONG_STOP"}

    # FR-099 / AC-099: Accept current ticket strictly ONCE
    if tkt.status == "boarded":
        _record_denial("ALREADY_BOARDED")
        await db.commit()
        raise conflict("ALREADY_BOARDED", "Ticket has already been boarded")

    transition_doc_status(tkt, "boarded")
    sc_ok = Scan(
        tenant_id=ctx.tenant_id,
        created_by=ctx.actor_ref,
        device_assignment_id=dev.id,
        ticket_id=tkt.id,
        trip_id=trip_id,
        call_id=call_id,
        scanned_at=eff_now,
        outcome_code="ACCEPTED",
    )
    db.add(sc_ok)
    db.add(
        BoardingEvent(
            tenant_id=ctx.tenant_id,
            created_by=ctx.actor_ref,
            ticket_id=tkt.id,
            event_code="BOARDED",
            actor_id=ctx.staff.id if ctx.staff else dev.staff_id,
            reason_code="CONNECTED_SCAN",
        )
    )
    await db.flush()
    res = {**serialize_model(sc_ok), **shown, "accepted": True}
    await save_idempotency(db, ctx.tenant_id, ctx.actor_ref, "scans_board", op_key, payload, 200, res)
    await db.commit()
    return res


@router.post("/boarding-events/{id}/correct")
async def manual_boarding_correction(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(require_permission("brd.boarding_events:M", require_mfa=True)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-BRD-018 (FR-101, FR-102, FR-103): Record supervisor manual correction preserving initial scan."""
    if ctx.role_code not in ("SUP", "SYS"):
        raise forbidden("SUPERVISOR_REQUIRED", "Manual boarding corrections require a Station Supervisor")
    reason = str(payload.get("reason") or payload.get("reason_code") or "").strip()
    if not reason:
        raise unprocessable("REASON_REQUIRED", "Supervisor reason is mandatory for manual boarding corrections")

    prev = (
        await db.execute(
            select(BoardingEvent).where(BoardingEvent.id == id, BoardingEvent.tenant_id == ctx.tenant_id)
        )
    ).scalar_one_or_none()
    if not prev:
        raise not_found("BOARDING_EVENT_NOT_FOUND", "Boarding event not found")

    tkt = (await db.execute(select(Ticket).where(Ticket.id == prev.ticket_id).with_for_update())).scalar_one()
    new_code = str(payload.get("event_code") or "MANUAL_CORRECTION")
    if new_code == "MANUAL_ADMIT" and tkt.status == "issued":
        transition_doc_status(tkt, "boarded")

    corr = BoardingEvent(
        tenant_id=ctx.tenant_id,
        created_by=ctx.actor_ref,
        ticket_id=tkt.id,
        event_code=new_code,
        actor_id=ctx.staff.id if ctx.staff else prev.actor_id,
        reason_code=reason,
    )
    db.add(corr)
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "BOARDING_MANUAL_CORRECTION", f"ticket:{tkt.id}", reason
    )
    await db.commit()
    return serialize_model(corr)


@router.post("/manifests/{id}/reconcile-outage")
async def reconcile_offline_manifest(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(require_permission("brd.boarding_events:M", require_mfa=True)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """FR-103 / AC-103: Reconcile offline supervised manual admissions; flag duplicate entries as review exceptions."""
    if ctx.role_code not in ("SUP", "SYS"):
        raise forbidden("SUPERVISOR_REQUIRED", "Offline outage reconciliation requires a Station Supervisor")
    mf = (
        await db.execute(select(Manifest).where(Manifest.id == id, Manifest.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not mf:
        raise not_found("MANIFEST_NOT_FOUND", "Manifest not found")

    entries = list(payload.get("manual_entries") or [])
    boarded_count = 0
    exception_count = 0
    for ent in entries:
        tkt_id = uuid.UUID(str(ent["ticket_id"]))
        reason = str(ent.get("reason") or "OUTAGE_MANUAL_ADMIT")
        tkt = (
            await db.execute(
                select(Ticket).where(Ticket.id == tkt_id, Ticket.tenant_id == ctx.tenant_id).with_for_update()
            )
        ).scalar_one_or_none()
        if not tkt:
            continue
        item = (await db.execute(select(BookingItem).where(BookingItem.id == tkt.item_id))).scalar_one()
        if item.trip_id != mf.trip_id or item.from_call_id != mf.call_id:
            # FR-100: the paper entry names a traveler of another trip or stop, so it boards nobody
            exception_count += 1
            ev_code = "OUTAGE_SCOPE_EXCEPTION"
        elif tkt.status == "issued":
            transition_doc_status(tkt, "boarded")
            boarded_count += 1
            ev_code = "OUTAGE_MANUAL_ADMIT"
        else:
            exception_count += 1
            ev_code = "OUTAGE_DUPLICATE_EXCEPTION"
        db.add(
            BoardingEvent(
                tenant_id=ctx.tenant_id,
                created_by=ctx.actor_ref,
                ticket_id=tkt.id,
                event_code=ev_code,
                actor_id=ctx.staff.id if ctx.staff else uuid.uuid4(),
                reason_code=reason,
            )
        )
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "OUTAGE_RECONCILED", f"manifest:{mf.id}", None,
        {"boarded": boarded_count, "review_exceptions": exception_count},
    )
    await db.commit()
    return {"manifest_id": str(mf.id), "boarded": boarded_count, "review_exceptions": exception_count}


# --- M13: Disruptions and Vehicle Changes ---
@router.post("/incidents/{id}/announce")
async def announce_incident(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("ops.incidents:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-OPS-005 (FR-104, FR-105): Record delay or cancellation on affected trip preserving original departure_at."""
    inc = (
        await db.execute(select(Incident).where(Incident.id == id, Incident.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not inc:
        raise not_found("INCIDENT_NOT_FOUND", "Incident not found")
    assert_row_version(inc, payload.get("row_version"))

    tr = (await db.execute(select(Trip).where(Trip.id == inc.trip_id))).scalar_one()
    delay_mins = int(payload.get("delay_minutes") or inc.delay_minutes or 0)
    inc.delay_minutes = delay_mins

    tcs = (await db.execute(select(TripCall).where(TripCall.trip_id == tr.id))).scalars().all()
    if delay_mins > 0:
        for tc in tcs:
            # FR-105: Keep original departure_at untouched; store revised_departure alongside!
            base_dep = ensure_utc(tc.departure_at)
            if base_dep:
                tc.revised_departure = base_dep + timedelta(minutes=delay_mins)
        if inc.incident_type.upper() != "CANCELLATION":
            await notify_affected_bookings(
                db, ctx.tenant_id, ctx.actor_ref, tr, "TRIP_DELAYED", f"trip_delayed:{inc.id}:{delay_mins}",
                f"departure {tr.service_code} on {tr.service_date.isoformat()} is running about {delay_mins} minutes "
                "late. Your ticket and seat are unchanged.",
            )
    cases: list[Reaccommodation] = []
    if inc.incident_type.upper() == "CANCELLATION" and tr.status == "published":
        _, cases = await cancel_departure(db, ctx.tenant_id, ctx.actor_ref, tr, utc_now(), inc.note, inc)

    if payload.get("resolve"):
        transition_doc_status(inc, "resolved")
    else:
        inc.row_version += 1

    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "INCIDENT_ANNOUNCED", f"incident:{inc.id}", inc.note
    )
    await db.commit()
    return {
        **serialize_model(inc),
        "trip_calls": [serialize_model(tc) for tc in tcs],
        "reaccommodations": [serialize_model(c) for c in cases],
    }


@router.post("/swaps/{id}/apply")
async def apply_vehicle_swap(
    id: uuid.UUID,
    request: Request,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("ops.swaps:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-OPS-011 (FR-106, FR-107, WF-09): Freeze sales, revalidate seat & accessibility attributes, remap or route displaced travelers."""
    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    sw = (
        await db.execute(select(Swap).where(Swap.id == id, Swap.tenant_id == ctx.tenant_id).with_for_update())
    ).scalar_one_or_none()
    if not sw:
        raise not_found("SWAP_NOT_FOUND", "Vehicle swap not found")
    assert_row_version(sw, payload.get("row_version"))

    tr = (await db.execute(select(Trip).where(Trip.id == sw.trip_id).with_for_update())).scalar_one()
    new_veh = (await db.execute(select(Vehicle).where(Vehicle.id == sw.new_vehicle_id))).scalar_one_or_none()
    if not new_veh or not new_veh.available:
        raise conflict("VEHICLE_UNAVAILABLE", "Replacement vehicle is unavailable")
    if tr.status != "published":
        raise conflict("INVALID_STATE", f"A {tr.status} departure cannot change vehicle")
    busy = (
        await db.execute(
            select(Trip.service_code).where(
                Trip.tenant_id == ctx.tenant_id,
                Trip.vehicle_id == new_veh.id,
                Trip.id != tr.id,
                Trip.status.in_(["published", "boarding", "departed"]),
                Trip.scheduled_start < tr.scheduled_end,
                Trip.scheduled_end > tr.scheduled_start,
            )
        )
    ).scalars().first()
    if busy:
        raise conflict("VEHICLE_CONFLICT", f"Vehicle {new_veh.fleet_no} already runs overlapping service {busy} (FR-030)")

    boarded = (
        await db.execute(
            select(Ticket.id)
            .join(BookingItem, BookingItem.id == Ticket.item_id)
            .where(BookingItem.trip_id == tr.id, BookingItem.item_state == "active", Ticket.status == "boarded")
            .limit(1)
        )
    ).scalar_one_or_none()
    if boarded:
        # Remapping would hand a traveler who is already on board a second usable ticket
        raise conflict("BOARDING_STARTED", "Travelers have boarded this coach; record an incident instead of a swap")

    # Step 1: Freeze sales during swap reconciliation (FR-107)
    tr.sales_paused = True
    if sw.status == "draft":
        transition_doc_status(sw, "frozen")

    new_seats = (
        await db.execute(select(Seat).where(Seat.layout_id == new_veh.layout_id, Seat.sellable.is_(True)))
    ).scalars().all()
    if not new_seats or new_veh.capacity < len(new_seats):
        raise conflict("CAPACITY_MISMATCH", "Replacement vehicle capacity does not match its seating layout (FR-021)")
    new_by_label = {s.seat_label: s for s in new_seats}

    sold_items = (
        await db.execute(
            select(BookingItem)
            .join(Booking, Booking.id == BookingItem.booking_id)
            .where(BookingItem.trip_id == tr.id, BookingItem.item_state == "active", Booking.status == "confirmed")
        )
    ).scalars().all()

    unmatched_items: list[BookingItem] = []
    matched_pairs: list[tuple[BookingItem, Seat]] = []
    for it in sold_items:
        old_seat = (await db.execute(select(Seat).where(Seat.id == it.seat_id))).scalar_one()
        cand = new_by_label.get(old_seat.seat_label)
        old_acc = set(old_seat.accessibility_features if isinstance(old_seat.accessibility_features, list) else [])
        new_acc = set(cand.accessibility_features if (cand and isinstance(cand.accessibility_features, list)) else [])
        # FR-106 / AC-106: Revalidate seat label, class, AND accessibility attributes!
        if not cand or cand.seat_class != old_seat.seat_class or not old_acc.issubset(new_acc):
            unmatched_items.append(it)
        else:
            matched_pairs.append((it, cand))

    if unmatched_items:
        # Open incident & reaccommodation cases for manual review; block silent remapping! (WF-09, AC-106)
        inc = (
            await db.execute(
                select(Incident).where(
                    Incident.trip_id == tr.id, Incident.incident_type == "VEHICLE_SWAP", Incident.status == "open"
                )
            )
        ).scalars().first()
        if inc is None:
            inc = Incident(
                tenant_id=ctx.tenant_id,
                created_by=ctx.actor_ref,
                doc_number=await next_document_number(db, ctx.tenant_id, "INC", eff_now.year),
                status="open",
                trip_id=tr.id,
                incident_type="VEHICLE_SWAP",
                opened_at=eff_now,
                note=f"Swap {sw.doc_number} requires manual resolution for {len(unmatched_items)} traveler(s)",
            )
            db.add(inc)
            await db.flush()
        cases = await open_reaccommodation_cases(db, ctx.tenant_id, ctx.actor_ref, unmatched_items, inc)
        await record_audit_event(
            db, ctx.tenant_id, ctx.actor_ref, "SWAP_FROZEN", f"swap:{sw.id}", inc.note
        )
        # Resolved travelers leave the trip or cancel, so applying again once no case is open commits the swap
        await db.commit()
        return {
            **serialize_model(sw),
            "sales_paused": True,
            "unmatched_count": len(unmatched_items),
            "reaccommodations": [serialize_model(c) for c in cases],
        }

    # All sold entitlements are compatible -> remap seats, rebuild free inventory, reissue tickets & resume selling
    # Unpaid holds were made on the old seat plan; release them rather than sell a seat that may not exist
    for hold in (
        await db.execute(select(Hold).where(Hold.trip_id == tr.id, Hold.status == "active").with_for_update())
    ).scalars().all():
        await release_or_expire_hold(db, ctx.tenant_id, ctx.actor_ref, hold, "released", eff_now)
    tr.vehicle_id = new_veh.id
    tr.layout_id = new_veh.layout_id

    calls = (
        await db.execute(select(StopCall).where(StopCall.route_id == tr.route_id).order_by(StopCall.ordinal.asc()))
    ).scalars().all()
    num_legs = max(len(calls) - 1, 1)

    for s in new_seats:
        for ln in range(1, num_legs + 1):
            exists = (
                await db.execute(
                    select(LegInventory).where(
                        LegInventory.trip_id == tr.id,
                        LegInventory.seat_id == s.id,
                        LegInventory.leg_no == ln,
                    )
                )
            ).scalar_one_or_none()
            if not exists:
                db.add(
                    LegInventory(
                        tenant_id=ctx.tenant_id,
                        created_by=ctx.actor_ref,
                        trip_id=tr.id,
                        seat_id=s.id,
                        leg_no=ln,
                        state_code="free",
                        version=1,
                    )
                )
    await db.flush()

    for it, new_seat in matched_pairs:
        if it.seat_id != new_seat.id:
            old_seat_id = it.seat_id
            old_cells = (
                await db.execute(
                    select(LegInventory).where(
                        LegInventory.trip_id == tr.id, LegInventory.booking_item_id == it.id
                    )
                )
            ).scalars().all()
            sold_legs = [c.leg_no for c in old_cells]
            for oc in old_cells:
                oc.state_code = "free"
                oc.booking_item_id = None
            it.seat_id = new_seat.id
            new_cells = (
                await db.execute(
                    select(LegInventory).where(
                        LegInventory.trip_id == tr.id,
                        LegInventory.seat_id == new_seat.id,
                        LegInventory.leg_no.in_(sold_legs),
                    )
                )
            ).scalars().all()
            for nc in new_cells:
                nc.state_code = "sold"
                nc.booking_item_id = it.id
                nc.version += 1
            bkg = (await db.execute(select(Booking).where(Booking.id == it.booking_id))).scalar_one()
            tkts = (await db.execute(select(Ticket).where(Ticket.item_id == it.id))).scalars().all()
            max_r = max((t.revision for t in tkts), default=1)
            await issue_ticket_for_item(db, ctx.tenant_id, ctx.actor_ref, bkg, it, revision=max_r + 1, now=eff_now)
            await record_audit_event(
                db,
                ctx.tenant_id,
                ctx.actor_ref,
                "SWAP_SEAT_REMAPPED",
                f"item:{it.id}",
                f"Remapped {old_seat_id} -> {new_seat.id}",
                {"old_seat_id": str(old_seat_id), "new_seat_id": str(new_seat.id)},
            )

    # Seats of the replaced layout are no longer part of this departure
    await db.flush()
    await db.execute(
        delete(LegInventory).where(
            LegInventory.trip_id == tr.id,
            LegInventory.seat_id.not_in([s.id for s in new_seats]),
            LegInventory.booking_item_id.is_(None),
        )
    )
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "SWAP_COMMITTED", f"swap:{sw.id}", None,
        {"old_vehicle_id": str(sw.old_vehicle_id), "new_vehicle_id": str(new_veh.id)},
    )

    transition_doc_status(sw, "committed")
    tr.sales_paused = False
    await db.commit()
    return {**serialize_model(sw), "sales_paused": False, "unmatched_count": 0}


async def _hold_offered_seat(
    db: AsyncSession, ctx: PrincipalContext, item: BookingItem, trip_id: uuid.UUID, seat_id: uuid.UUID, now: datetime
) -> uuid.UUID:
    offers = await journey_departures(db, ctx.tenant_id, item, now, limit=200)
    offer = next((d for d in offers if d["trip_id"] == str(trip_id)), None)
    seat = next((s for s in offer["seats"] if s["seat_id"] == str(seat_id)), None) if offer else None
    if not offer or not seat:
        raise conflict("SEAT_NOT_AVAILABLE", "This seat is no longer free; choose another one")
    quote = await create_price_quote(
        db, ctx.tenant_id, ctx.actor_ref, trip_id=trip_id,
        from_call_id=uuid.UUID(offer["from_call_id"]), to_call_id=uuid.UUID(offer["to_call_id"]),
        traveler_count=1, seat_class=seat["seat_class"], currency=offer["currency"], now=now,
    )
    hold = await acquire_seat_hold(
        db, ctx.tenant_id, ctx.actor_ref, owner_ref=ctx.actor_ref, owner_kind="counter", trip_id=trip_id,
        quote_id=quote.id, selections=[{"seat_id": str(seat_id)}], now=now,
    )
    return hold.id


@router.get("/reaccommodations/{id}/departures")
async def list_reaccommodation_departures(
    id: uuid.UUID,
    request: Request,
    ctx: PrincipalContext = Depends(require_permission("ops.reaccommodations:V")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """FR-108: who lost their seat, and every departure that can still take them."""
    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    row = (
        await db.execute(
            select(BookingItem, Booking, Traveler, Trip)
            .join(Reaccommodation, Reaccommodation.item_id == BookingItem.id)
            .join(Booking, Booking.id == BookingItem.booking_id)
            .join(Traveler, Traveler.id == BookingItem.traveler_id)
            .join(Trip, Trip.id == BookingItem.trip_id)
            .where(Reaccommodation.id == id, Reaccommodation.tenant_id == ctx.tenant_id)
        )
    ).first()
    if not row:
        raise not_found("REACCOMMODATION_NOT_FOUND", "Reaccommodation case not found")
    item, bkg, traveler, trip = row
    contact = (
        await db.execute(select(Contact.contact_value).where(Contact.booking_id == bkg.id).limit(1))
    ).scalar_one_or_none()
    return {
        "pnr": bkg.pnr,
        "traveler_name": traveler.name_display,
        "contact": contact,
        "service_code": trip.service_code,
        "service_date": trip.service_date.isoformat(),
        "fare": str(item.fare.quantize(Decimal("0.01"))),
        "currency": bkg.currency,
        "items": await journey_departures(db, ctx.tenant_id, item, eff_now),
    }


@router.post("/reaccommodations/{id}/accept")
async def accept_or_decline_reaccommodation(
    id: uuid.UUID,
    request: Request,
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(require_permission("ops.reaccommodations:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-OPS-017 (FR-108, FR-109, AC-108, AC-109): Confirm replacement only when seats secured, or record decline & full refund path."""
    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    rc = (
        await db.execute(
            select(Reaccommodation).where(
                Reaccommodation.id == id, Reaccommodation.tenant_id == ctx.tenant_id
            ).with_for_update()
        )
    ).scalar_one_or_none()
    if not rc:
        raise not_found("REACCOMMODATION_NOT_FOUND", "Reaccommodation case not found")
    assert_row_version(rc, payload.get("row_version"))

    if rc.outcome_code != "PENDING_REVIEW":
        raise conflict("INVALID_STATE", f"This case is already closed as {rc.outcome_code}")
    decision = str(payload.get("decision") or "accept").lower()
    if decision not in ("accept", "decline"):
        raise unprocessable("INVALID_DECISION", "decision must be accept or decline")
    item = (await db.execute(select(BookingItem).where(BookingItem.id == rc.item_id).with_for_update())).scalar_one()

    if decision == "decline":
        # FR-109 / AC-109: the seat is given up without penalty and the cancellation backs the refund request
        cn = Cancellation(
            tenant_id=ctx.tenant_id,
            created_by=ctx.actor_ref,
            item_id=item.id,
            policy_id=item.policy_id,
            reason_code="OPERATOR_DISRUPTION",
            requested_at=eff_now,
            penalty=Decimal("0.0000"),
            state_code="preview",
        )
        db.add(cn)
        await db.flush()
        bkg = await cancel_item(
            db, ctx.tenant_id, ctx.actor_ref, item, cn, Decimal("0.0000"), eff_now, operator_caused=True
        )
        rc.outcome_code = "DECLINED_REFUND_ELIGIBLE"
        rc.row_version += 1
        await record_audit_event(
            db, ctx.tenant_id, ctx.actor_ref, "REACCOMMODATION_DECLINED", f"reaccommodation:{rc.id}", "Customer declined alternative; refund eligible"
        )
        refunds = await open_refund_requests(
            db, ctx.tenant_id, ctx.actor_ref, bkg, item.fare, eff_now, f"cancel:{cn.id}",
            cancel_id=cn.id, requested_by=ctx.staff.id if ctx.staff else None,
        )
        await db.commit()
        return {**serialize_model(rc), "refunds": [serialize_model(r) for r in refunds], "refund_eligible": True, "cancellation_id": str(cn.id), "eligible_refund_amount": str(item.fare.quantize(Decimal("0.01")))}

    # FR-108 / AC-108: Replacement cannot confirm until its seat hold is secured!
    hold_id_raw = payload.get("new_hold_id")
    if not hold_id_raw and payload.get("trip_id") and payload.get("seat_id"):
        # The reviewer picked a seat from the offered departures: secure it in this same transaction, so either the
        # traveler is moved or nothing changes
        hold_id_raw = await _hold_offered_seat(
            db, ctx, item, uuid.UUID(str(payload["trip_id"])), uuid.UUID(str(payload["seat_id"])), eff_now
        )
    if not hold_id_raw:
        raise conflict("HOLD_REQUIRED", "Proposed replacement cannot confirm until replacement seats are held")
    new_hold = (
        await db.execute(
            select(Hold).where(Hold.id == uuid.UUID(str(hold_id_raw)), Hold.tenant_id == ctx.tenant_id).with_for_update()
        )
    ).scalar_one_or_none()
    if not new_hold or new_hold.status != "active" or (ensure_utc(new_hold.expires_at) or eff_now) <= eff_now:
        raise conflict("HOLD_NOT_SECURED", "Replacement seat hold is not active")

    # The operator absorbs any fare difference: the traveler did not ask for this change
    await move_item_to_hold(db, ctx.tenant_id, ctx.actor_ref, item, new_hold, eff_now, "REACCOMMODATION")

    rc.alternate_trip_id = new_hold.trip_id
    rc.replacement_item_id = item.id
    rc.outcome_code = "ACCEPTED_CONFIRMED"
    rc.row_version += 1
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "REACCOMMODATION_ACCEPTED", f"reaccommodation:{rc.id}", None,
        {"item_id": str(item.id), "trip_id": str(new_hold.trip_id)},
    )
    await db.commit()
    return serialize_model(rc)


@router.post("/notices/{id}/dispatch")
async def dispatch_disruption_notice(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("ops.notices:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-OPS-023 (FR-110, FR-111, AC-110, AC-111): Notify affected active travelers at most once per notice revision."""
    nt = (
        await db.execute(select(Notice).where(Notice.id == id, Notice.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not nt:
        raise not_found("NOTICE_NOT_FOUND", "Notice not found")
    inc = (await db.execute(select(Incident).where(Incident.id == nt.incident_id))).scalar_one()

    active_items = (
        await db.execute(
            select(BookingItem)
            .join(Booking, Booking.id == BookingItem.booking_id)
            .where(BookingItem.trip_id == inc.trip_id, BookingItem.item_state == "active", Booking.status == "confirmed")
        )
    ).scalars().all()
    booking_ids = sorted({it.booking_id for it in active_items}, key=str)

    queued = 0
    failed = 0
    suppressed_dups = 0
    for bid in booking_ids:
        op_key = f"notice:{nt.id}:rev{nt.revision}:bkg:{bid}"
        exists = (
            await db.execute(
                select(Message).where(Message.tenant_id == ctx.tenant_id, Message.operation_key == op_key)
            )
        ).scalar_one_or_none()
        if exists:
            suppressed_dups += 1
            continue
        recipient, channel = await booking_contact(db, bid)
        msg = Message(
            tenant_id=ctx.tenant_id,
            created_by=ctx.actor_ref,
            booking_id=bid,
            purpose_code="DISRUPTION_NOTICE",
            channel=channel,
            operation_key=op_key,
            delivery_state="queued",
            recipient=recipient,
            locale=nt.locale,
            body_preview=nt.message_text[:240],
        )
        db.add(msg)
        await db.flush()
        if await dispatch_message(db, msg) in DISPATCHED_STATES:
            queued += 1
        else:
            failed += 1

    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "NOTICE_DISPATCHED", f"notice:{nt.id}", None,
        {"dispatched": queued, "failed": failed},
    )
    await db.commit()
    return {
        **serialize_model(nt),
        "dispatched_count": queued,
        "failed_count": failed,
        "suppressed_duplicates": suppressed_dups,
    }
