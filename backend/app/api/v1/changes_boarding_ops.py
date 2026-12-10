"""M11 Cancellations/Exchanges/Refunds, M12 Boarding/Scans, and M13 Disruptions/Vehicle Swaps Endpoints."""

from datetime import timedelta
from decimal import Decimal
from typing import Any
import uuid

from fastapi import APIRouter, Body, Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import PrincipalContext, require_permission
from app.core.exceptions import conflict, forbidden, not_found, unprocessable
from app.core.security import ensure_utc, sha256_hex, utc_now
from app.models import (
    Account,
    BoardingEvent,
    Booking,
    BookingItem,
    Cancellation,
    Contact,
    DeviceAssignment,
    Exchange,
    Hold,
    HoldItem,
    Incident,
    InventoryEvent,
    LegInventory,
    Manifest,
    Message,
    Notice,
    PaymentIntent,
    Policy,
    Preference,
    Quote,
    Reaccommodation,
    Refund,
    Scan,
    Seat,
    Settlement,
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
from app.services.domain_service import issue_ticket_for_item, resolve_call_ordinals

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

    paid_fare = Decimal(str(item.fare)).quantize(Decimal("0.01"))
    penalty = Decimal(str(policy.penalty)).quantize(Decimal("0.01")) if within_cutoff else paid_fare
    penalty = min(penalty, paid_fare)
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
        "eligible": within_cutoff and item.item_state == "active",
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
    cached = await check_idempotency(db, ctx.tenant_id, f"cancel_commit:{id}", op_key, payload)
    if cached:
        return cached

    eff_now = getattr(request.state, "effective_now", None) or utc_now()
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

    bkg = (await db.execute(select(Booking).where(Booking.id == item.booking_id).with_for_update())).scalar_one()
    if ctx.principal_type == "passenger" and (not ctx.passenger or bkg.account_id != ctx.passenger.id):
        raise forbidden("OWNERSHIP_REQUIRED", "Passenger does not own this booking")
    if ctx.principal_type == "guest" and ctx.guest_booking_id != bkg.id:
        raise forbidden("OWNERSHIP_REQUIRED", "Guest session not scoped to this booking")

    # FR-089 / AC-089: Serialize cancellation against boarding under row lock!
    tkts = (
        await db.execute(select(Ticket).where(Ticket.item_id == item.id).with_for_update())
    ).scalars().all()
    if any(t.status == "boarded" for t in tkts):
        raise conflict("ALREADY_BOARDED", "Cannot voluntarily cancel a boarded entitlement (FR-089)")
    if item.item_state == "cancelled":
        raise conflict("INVALID_STATE", "Booking item is already cancelled")

    calc = await _compute_cancellation_quote(db, item, eff_now)
    if not calc["eligible"] and not payload.get("supervisor_override"):
        raise conflict("CUTOFF_PASSED", "Cancellation cutoff at boarding stop has passed (FR-087)")

    cn.penalty = Decimal(calc["penalty"])
    cn.state_code = "committed"
    cn.row_version += 1
    item.item_state = "cancelled"
    item.row_version += 1

    # Void only this traveler's active ticket & invalidate its token (FR-088)
    for t in tkts:
        if t.status == "issued":
            transition_doc_status(t, "void")
            toks = (await db.execute(select(TicketToken).where(TicketToken.ticket_id == t.id))).scalars().all()
            for tk in toks:
                tk.active = False

    # Release ONLY this item's seat-legs
    sold_cells = (
        await db.execute(
            select(LegInventory)
            .where(LegInventory.trip_id == item.trip_id, LegInventory.booking_item_id == item.id)
            .with_for_update()
        )
    ).scalars().all()
    for cell in sold_cells:
        cell.state_code = "free"
        cell.booking_item_id = None
        cell.version += 1
        db.add(
            InventoryEvent(
                tenant_id=ctx.tenant_id,
                created_by=ctx.actor_ref,
                trip_id=item.trip_id,
                seat_id=cell.seat_id,
                leg_no=cell.leg_no,
                event_code="CANCELLED_RELEASE",
                occurred_at=eff_now,
            )
        )

    # Check if ALL items on the booking are now cancelled; if at least 1 remains active, keep booking confirmed!
    all_items = (await db.execute(select(BookingItem).where(BookingItem.booking_id == bkg.id))).scalars().all()
    if all(it.item_state == "cancelled" for it in all_items) and bkg.status == "confirmed":
        transition_doc_status(bkg, "cancelled")

    res = {
        **serialize_model(cn),
        "refundable_amount": calc["refundable_amount"],
        "retained_fee": calc["retained_fee"],
        "booking_status": bkg.status,
    }
    await save_idempotency(db, ctx.tenant_id, ctx.actor_ref, f"cancel_commit:{id}", op_key, payload, 200, res)
    await db.commit()
    return res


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
    old_item = (await db.execute(select(BookingItem).where(BookingItem.id == ex.old_item_id))).scalar_one()
    new_hold = (await db.execute(select(Hold).where(Hold.id == ex.new_hold_id))).scalar_one()
    new_quote = (await db.execute(select(Quote).where(Quote.id == new_hold.quote_id))).scalar_one()
    traveler = (await db.execute(select(Traveler).where(Traveler.id == old_item.traveler_id))).scalar_one()
    pol = (await db.execute(select(Policy).where(Policy.id == old_item.policy_id))).scalar_one()
    new_unit = Decimal(str((new_quote.fare_breakdown or {}).get("net_unit_fare", new_quote.amount)))
    delta = (new_unit - old_item.fare).quantize(Decimal("0.01"))
    return {
        "exchange_id": str(ex.id),
        "status": ex.status,
        "traveler_name": traveler.name_display,
        "old_item_id": str(old_item.id),
        "old_fare": str(old_item.fare.quantize(Decimal("0.01"))),
        "new_hold_id": str(new_hold.id),
        "new_fare": str(new_unit),
        "fare_delta": str(delta),
        "additional_payment_required": delta > Decimal("0"),
        "policy_version": pol.version,
    }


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
    cached = await check_idempotency(db, ctx.tenant_id, f"exchange_commit:{id}", op_key, payload)
    if cached:
        return cached

    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    ex = (
        await db.execute(
            select(Exchange).where(Exchange.id == id, Exchange.tenant_id == ctx.tenant_id).with_for_update()
        )
    ).scalar_one_or_none()
    if not ex:
        raise not_found("EXCHANGE_NOT_FOUND", "Exchange not found")
    assert_row_version(ex, payload.get("row_version"))

    old_item = (
        await db.execute(select(BookingItem).where(BookingItem.id == ex.old_item_id).with_for_update())
    ).scalar_one()
    bkg = (await db.execute(select(Booking).where(Booking.id == old_item.booking_id))).scalar_one()
    old_tkts = (
        await db.execute(select(Ticket).where(Ticket.item_id == old_item.id).with_for_update())
    ).scalars().all()
    if any(t.status == "boarded" for t in old_tkts):
        raise conflict("ALREADY_BOARDED", "Cannot exchange an already-boarded ticket")

    # FR-090 / AC-090: Verify replacement hold is active & unexpired BEFORE touching old ticket!
    new_hold = (
        await db.execute(select(Hold).where(Hold.id == ex.new_hold_id).with_for_update())
    ).scalar_one_or_none()
    if not new_hold or new_hold.status != "active" or (ensure_utc(new_hold.expires_at) or eff_now) <= eff_now:
        raise conflict(
            "REPLACEMENT_HOLD_INVALID",
            "Replacement seat hold expired or unavailable; original ticket preserved (FR-090)",
        )

    new_quote = (await db.execute(select(Quote).where(Quote.id == new_hold.quote_id))).scalar_one()
    new_unit = Decimal(str((new_quote.fare_breakdown or {}).get("net_unit_fare", new_quote.amount))).quantize(
        Decimal("0.01")
    )
    delta = (new_unit - old_item.fare).quantize(Decimal("0.01"))
    ex.fare_delta = delta

    # FR-091 / AC-091: Positive fare difference requires verified additional settlement before commit!
    if delta > Decimal("0.00"):
        stl_id = payload.get("settlement_id") or ex.settlement_id
        stl = (
            (
                await db.execute(
                    select(Settlement).where(
                        Settlement.id == uuid.UUID(str(stl_id)),
                        Settlement.tenant_id == ctx.tenant_id,
                    )
                )
            ).scalar_one_or_none()
            if stl_id
            else None
        )
        if not stl or stl.amount < delta:
            raise conflict(
                "FARE_DIFFERENCE_UNPAID",
                f"Positive fare difference of {bkg.currency} {delta} must be settled before exchange commits (FR-091)",
            )
        ex.settlement_id = stl.id

    if ex.status == "proposed":
        transition_doc_status(ex, "secured")

    # Atomically consume new hold, release old legs, supersede old ticket, and issue rev+1 on updated item
    h_item = (await db.execute(select(HoldItem).where(HoldItem.hold_id == new_hold.id))).scalars().first()
    if not h_item:
        raise conflict("INVALID_HOLD", "Replacement hold contains no seat items")

    old_cells = (
        await db.execute(
            select(LegInventory)
            .where(LegInventory.trip_id == old_item.trip_id, LegInventory.booking_item_id == old_item.id)
            .with_for_update()
        )
    ).scalars().all()
    new_cells = (
        await db.execute(
            select(LegInventory)
            .where(
                LegInventory.trip_id == new_hold.trip_id,
                LegInventory.hold_id == new_hold.id,
                LegInventory.state_code == "held",
            )
            .with_for_update()
        )
    ).scalars().all()
    if not new_cells:
        raise conflict("REPLACEMENT_HOLD_LOST", "Replacement legs are no longer held; original ticket retained")

    for oc in old_cells:
        oc.state_code = "free"
        oc.booking_item_id = None
        oc.version += 1

    old_item.trip_id = new_hold.trip_id
    old_item.seat_id = h_item.seat_id
    old_item.from_call_id = h_item.from_call_id
    old_item.to_call_id = h_item.to_call_id
    old_item.fare = new_unit
    old_item.row_version += 1

    transition_doc_status(new_hold, "consumed")
    for nc in new_cells:
        nc.state_code = "sold"
        nc.hold_id = None
        nc.booking_item_id = old_item.id
        nc.version += 1

    max_rev = max((t.revision for t in old_tkts), default=1)
    new_tkt = await issue_ticket_for_item(
        db, ctx.tenant_id, ctx.actor_ref, bkg, old_item, revision=max_rev + 1, now=eff_now
    )
    ex.new_item_id = old_item.id
    transition_doc_status(ex, "committed")

    res = {**serialize_model(ex), "new_ticket": serialize_model(new_tkt)}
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
    cached = await check_idempotency(db, ctx.tenant_id, "refunds_request", op_key, payload)
    if cached:
        return cached

    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    settlement_id = uuid.UUID(str(payload["settlement_id"]))
    stl = (
        await db.execute(
            select(Settlement).where(Settlement.id == settlement_id, Settlement.tenant_id == ctx.tenant_id).with_for_update()
        )
    ).scalar_one_or_none()
    if not stl:
        raise not_found("SETTLEMENT_NOT_FOUND", "Source settlement not found")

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
        ).scalar_one_or_none()
        if dup_cn_rf:
            raise conflict("DUPLICATE_ITEM_REFUND", "An active refund already exists for this cancelled item (AC-093)")
        item = (await db.execute(select(BookingItem).where(BookingItem.id == cn.item_id))).scalar_one()
        computed_amt = max(item.fare - cn.penalty, Decimal("0.00")).quantize(Decimal("0.01"))
        req_amt = Decimal(str(payload.get("amount") or computed_amt)).quantize(Decimal("0.01"))
        if req_amt > computed_amt:
            raise conflict("REFUND_EXCEEDS_ELIGIBLE", f"Requested refund {req_amt} exceeds policy eligible {computed_amt}")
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
        raise conflict("REFUND_CEILING_EXCEEDED", "Cumulative refunds exceed captured settlement (FR-093)")

    rf.approved_by = ctx.staff.id if ctx.staff else None
    transition_doc_status(rf, "approved")
    await record_audit_event(db, ctx.tenant_id, ctx.actor_ref, "REFUND_APPROVED", f"refund:{rf.id}")
    await db.commit()
    return serialize_model(rf)


@router.post("/refunds/{id}/submit")
async def submit_refund(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: PrincipalContext = Depends(require_permission("chg.refunds:M")),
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
    if rf.status != "approved":
        raise conflict("INVALID_STATE", "Refund must be approved before submission (SEC-14)")

    transition_doc_status(rf, "submitted")
    rf.provider_ref = f"PSP-RFD-{rf.doc_number}"
    if payload.get("mark_paid", True):
        transition_doc_status(rf, "paid")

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
                        DeviceAssignment.staff_id == ctx.staff.id if ctx.staff else None,
                    )
                )
            ).scalars().first()
        if not dev or dev.revoked or (ensure_utc(dev.expires_at) or eff_now) <= eff_now:
            raise forbidden("DEVICE_REVOKED_OR_EXPIRED", "Scanner device access is revoked or expired (FR-098)")
        if dev.trip_id != trip_id:
            raise forbidden("WRONG_TRIP_SCOPE", "Device is restricted to its assigned departure (FR-097)")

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
        raise forbidden("DEVICE_REVOKED_OR_EXPIRED", "Scanner device is revoked or shift expired (FR-097, FR-098)")
    if dev.trip_id != trip_id:
        raise forbidden("DEVICE_TRIP_MISMATCH", "Scanner device is not assigned to this departure (FR-097)")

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

    # FR-100 / AC-100: Explicit WRONG_TRIP and WRONG_STOP rejections
    if item.trip_id != trip_id:
        sc_den = _record_denial("WRONG_TRIP")
        await db.commit()
        return {**serialize_model(sc_den), "accepted": False, "reason": "WRONG_TRIP"}

    if item.from_call_id != call_id:
        sc_den = _record_denial("WRONG_STOP")
        await db.commit()
        return {**serialize_model(sc_den), "accepted": False, "reason": "WRONG_STOP"}

    # FR-099 / AC-099: Accept current ticket strictly ONCE
    if tkt.status == "boarded":
        _record_denial("ALREADY_BOARDED")
        await db.commit()
        raise conflict("ALREADY_BOARDED", "Ticket has already been boarded (FR-099)")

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
    res = {
        **serialize_model(sc_ok),
        "accepted": True,
        "seat_label": (tkt.snapshot or {}).get("seat_label"),
        "traveler_name": (tkt.snapshot or {}).get("traveler_name"),
    }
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
        raise forbidden("SUPERVISOR_REQUIRED", "Manual boarding corrections require a Station Supervisor (FR-101)")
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
        raise forbidden("SUPERVISOR_REQUIRED", "Offline outage reconciliation requires a Station Supervisor (FR-103)")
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
        if tkt.status == "issued":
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
    if inc.incident_type.upper() == "CANCELLATION" and tr.status == "published":
        transition_doc_status(tr, "cancelled")
        tr.sales_paused = True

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

    # Step 1: Freeze sales during swap reconciliation (FR-107)
    tr.sales_paused = True
    if sw.status == "draft":
        transition_doc_status(sw, "frozen")

    new_seats = (
        await db.execute(select(Seat).where(Seat.layout_id == new_veh.layout_id, Seat.sellable.is_(True)))
    ).scalars().all()
    new_by_label = {s.seat_label: s for s in new_seats}

    sold_items = (
        await db.execute(
            select(BookingItem).where(BookingItem.trip_id == tr.id, BookingItem.item_state == "active")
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
        if not cand or not old_acc.issubset(new_acc):
            unmatched_items.append(it)
        else:
            matched_pairs.append((it, cand))

    if unmatched_items:
        # Open incident & reaccommodation cases for manual review; block silent remapping! (WF-09, AC-106)
        inc_doc = await next_document_number(db, ctx.tenant_id, "INC", eff_now.year)
        inc = Incident(
            tenant_id=ctx.tenant_id,
            created_by=ctx.actor_ref,
            doc_number=inc_doc,
            status="open",
            trip_id=tr.id,
            incident_type="VEHICLE_SWAP",
            opened_at=eff_now,
            note=f"Swap {sw.doc_number} requires manual resolution for {len(unmatched_items)} traveler(s)",
        )
        db.add(inc)
        await db.flush()
        created_cases = []
        for uit in unmatched_items:
            existing_rc = (
                await db.execute(
                    select(Reaccommodation).where(
                        Reaccommodation.item_id == uit.id,
                        Reaccommodation.outcome_code == "PENDING_REVIEW",
                    )
                )
            ).scalar_one_or_none()
            if not existing_rc:
                existing_rc = Reaccommodation(
                    tenant_id=ctx.tenant_id,
                    created_by=ctx.actor_ref,
                    item_id=uit.id,
                    incident_id=inc.id,
                    outcome_code="PENDING_REVIEW",
                )
                db.add(existing_rc)
                await db.flush()
            created_cases.append(serialize_model(existing_rc))

        if not payload.get("force_after_reaccommodation"):
            await db.commit()
            return {
                **serialize_model(sw),
                "sales_paused": True,
                "unmatched_count": len(unmatched_items),
                "reaccommodations": created_cases,
            }

    # All sold entitlements are compatible -> remap seats, rebuild free inventory, reissue tickets & resume selling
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

    transition_doc_status(sw, "committed")
    tr.sales_paused = False
    await db.commit()
    return {**serialize_model(sw), "sales_paused": False, "unmatched_count": 0}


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

    decision = str(payload.get("decision") or "accept").lower()
    item = (await db.execute(select(BookingItem).where(BookingItem.id == rc.item_id).with_for_update())).scalar_one()
    bkg = (await db.execute(select(Booking).where(Booking.id == item.booking_id))).scalar_one()

    if decision == "decline":
        # FR-109 / AC-109: Retain auditable decline and 0-penalty full eligible refund path
        rc.outcome_code = "DECLINED_REFUND_ELIGIBLE"
        rc.row_version += 1
        await record_audit_event(
            db, ctx.tenant_id, ctx.actor_ref, "REACCOMMODATION_DECLINED", f"reaccommodation:{rc.id}", "Customer declined alternative; refund eligible"
        )
        await db.commit()
        return {**serialize_model(rc), "refund_eligible": True, "eligible_refund_amount": str(item.fare.quantize(Decimal("0.01")))}

    # FR-108 / AC-108: Replacement cannot confirm until its seat hold is secured!
    hold_id_raw = payload.get("new_hold_id")
    if not hold_id_raw:
        raise conflict("HOLD_REQUIRED", "Proposed replacement cannot confirm until replacement seats are held (FR-108)")
    new_hold = (
        await db.execute(
            select(Hold).where(Hold.id == uuid.UUID(str(hold_id_raw)), Hold.tenant_id == ctx.tenant_id).with_for_update()
        )
    ).scalar_one_or_none()
    if not new_hold or new_hold.status != "active" or (ensure_utc(new_hold.expires_at) or eff_now) <= eff_now:
        raise conflict("HOLD_NOT_SECURED", "Replacement seat hold is not active (FR-108)")

    hi = (await db.execute(select(HoldItem).where(HoldItem.hold_id == new_hold.id))).scalars().first()
    if not hi:
        raise conflict("EMPTY_HOLD", "Replacement hold has no seat items")

    old_cells = (
        await db.execute(
            select(LegInventory).where(LegInventory.trip_id == item.trip_id, LegInventory.booking_item_id == item.id).with_for_update()
        )
    ).scalars().all()
    for oc in old_cells:
        oc.state_code = "free"
        oc.booking_item_id = None

    new_cells = (
        await db.execute(
            select(LegInventory).where(LegInventory.trip_id == new_hold.trip_id, LegInventory.hold_id == new_hold.id).with_for_update()
        )
    ).scalars().all()
    transition_doc_status(new_hold, "consumed")
    item.trip_id = new_hold.trip_id
    item.seat_id = hi.seat_id
    item.from_call_id = hi.from_call_id
    item.to_call_id = hi.to_call_id
    for nc in new_cells:
        nc.state_code = "sold"
        nc.hold_id = None
        nc.booking_item_id = item.id

    tkts = (await db.execute(select(Ticket).where(Ticket.item_id == item.id))).scalars().all()
    max_r = max((t.revision for t in tkts), default=1)
    await issue_ticket_for_item(db, ctx.tenant_id, ctx.actor_ref, bkg, item, revision=max_r + 1, now=eff_now)

    rc.alternate_trip_id = new_hold.trip_id
    rc.replacement_item_id = item.id
    rc.outcome_code = "ACCEPTED_CONFIRMED"
    rc.row_version += 1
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
            select(BookingItem).where(BookingItem.trip_id == inc.trip_id, BookingItem.item_state == "active")
        )
    ).scalars().all()
    booking_ids = sorted({it.booking_id for it in active_items}, key=str)

    queued = 0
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
        ct = (await db.execute(select(Contact).where(Contact.booking_id == bid))).scalars().first()
        db.add(
            Message(
                tenant_id=ctx.tenant_id,
                created_by=ctx.actor_ref,
                booking_id=bid,
                purpose_code="DISRUPTION_NOTICE",
                channel=ct.channel if ct else "email",
                operation_key=op_key,
                delivery_state="sent",
                recipient=ct.contact_value if ct else None,
                locale=nt.locale,
                body_preview=nt.message_text[:240],
            )
        )
        queued += 1

    await db.commit()
    return {
        **serialize_model(nt),
        "dispatched_count": queued,
        "suppressed_duplicates": suppressed_dups,
    }
