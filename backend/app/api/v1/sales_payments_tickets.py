"""M08 Bookings/Counter Sales, M09 Payments/Reconciliation, and M10 Tickets/Artifacts Action Endpoints."""

from decimal import Decimal
import json
from typing import Any
import uuid

from fastapi import APIRouter, Body, Depends, Header, Request
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import (
    PrincipalContext,
    get_optional_principal,
    require_permission,
    resolve_public_tenant_id,
    verify_station_scope,
)
from app.core.exceptions import conflict, forbidden, not_found, unauthorized, unprocessable
from app.core.security import ensure_utc, sha256_hex, utc_now, verify_webhook_signature
from app.services.gateway_service import initiate_hosted_psp_session
from app.models import (
    Artifact,
    Booking,
    BookingItem,
    CashMovement,
    Contact,
    CounterSale,
    DeliveryAttempt,
    Hold,
    Operator,
    PaymentIntent,
    ProviderEvent,
    Quote,
    ReconciliationCase,
    Settlement,
    Shift,
    Ticket,
    TicketToken,
    Traveler,
)
from app.services.common import (
    assert_row_version,
    check_idempotency,
    next_document_number,
    post_balanced_journal,
    record_audit_event,
    save_idempotency,
    serialize_model,
    transition_doc_status,
)
from app.services.domain_service import (
    acquire_seat_hold,
    create_pending_booking,
    create_price_quote,
    finalize_booking_confirmation,
    issue_ticket_for_item,
)
from app.services.pdf_service import render_ticket_pdf
from app.services.storage_service import generate_presigned_s3_url, get_private_object, put_private_object

router = APIRouter()


async def _enrich_booking_detail(db: AsyncSession, bkg: Booking) -> dict[str, Any]:
    items = (await db.execute(select(BookingItem).where(BookingItem.booking_id == bkg.id))).scalars().all()
    travelers = {
        t.id: serialize_model(t)
        for t in (await db.execute(select(Traveler).where(Traveler.booking_id == bkg.id))).scalars().all()
    }
    contacts = (await db.execute(select(Contact).where(Contact.booking_id == bkg.id))).scalars().all()
    tickets: list[dict[str, Any]] = []
    for it in items:
        for tkt in (await db.execute(select(Ticket).where(Ticket.item_id == it.id))).scalars().all():
            arts = (await db.execute(select(Artifact).where(Artifact.ticket_id == tkt.id))).scalars().all()
            tickets.append(
                {
                    **serialize_model(tkt),
                    "artifacts": [serialize_model(a) for a in arts],
                }
            )
    return {
        **serialize_model(bkg),
        "items": [
            {**serialize_model(it), "traveler": travelers.get(it.traveler_id)}
            for it in items
        ],
        "contacts": [serialize_model(c) for c in contacts],
        "tickets": tickets,
    }


@router.post("/bookings/retrieve")
async def retrieve_booking(
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(require_permission("bkg.bookings:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-BKG-006 (FR-060, FR-062, AC-060, AC-062, SEC-04): Never disclose records on PNR alone."""
    pnr = str(payload.get("pnr") or "").strip().upper()
    if not pnr:
        raise unprocessable("PNR_REQUIRED", "pnr is required")

    bkg = (
        await db.execute(select(Booking).where(Booking.tenant_id == ctx.tenant_id, Booking.pnr == pnr))
    ).scalar_one_or_none()
    if not bkg:
        raise not_found("BOOKING_NOT_FOUND", "Booking not found or access not verified")

    if ctx.principal_type == "passenger":
        # FR-052 / AC-052: Verified account ownership required
        if not ctx.passenger or not ctx.passenger.verified_at or bkg.account_id != ctx.passenger.id:
            raise not_found("BOOKING_NOT_FOUND", "Booking not found or access not verified")
    elif ctx.principal_type == "guest":
        # FR-060 / AC-060: Guest session must be bound strictly to this booking ID
        if ctx.guest_booking_id != bkg.id:
            raise not_found("BOOKING_NOT_FOUND", "Booking not found or access not verified")

    return await _enrich_booking_detail(db, bkg)


@router.post("/bookings/{id}/confirm")
async def confirm_booking_endpoint(
    id: uuid.UUID,
    request: Request,
    payload: dict[str, Any] = Body(default={}),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: PrincipalContext = Depends(require_permission("bkg.bookings:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-BKG-005 (FR-061, FR-068): Confirm valid hold with accepted matching settlement."""
    op_key = idempotency_key or str(payload.get("operation_key") or f"confirm:{id}")
    cached = await check_idempotency(db, ctx.tenant_id, f"booking_confirm:{id}", op_key, payload)
    if cached:
        return cached

    bkg = (
        await db.execute(
            select(Booking).where(Booking.id == id, Booking.tenant_id == ctx.tenant_id).with_for_update()
        )
    ).scalar_one_or_none()
    if not bkg:
        raise not_found("BOOKING_NOT_FOUND", "Booking not found")

    if bkg.status == "confirmed":
        res = await _enrich_booking_detail(db, bkg)
        await save_idempotency(db, ctx.tenant_id, ctx.actor_ref, f"booking_confirm:{id}", op_key, payload, 200, res)
        await db.commit()
        return res

    # Verify matching captured settlement exists (FR-061, FR-069)
    intents = (
        await db.execute(select(PaymentIntent).where(PaymentIntent.booking_id == bkg.id))
    ).scalars().all()
    intent_ids = [pi.id for pi in intents]
    settlement = None
    if intent_ids:
        stls = (
            await db.execute(
                select(Settlement).where(
                    Settlement.intent_id.in_(intent_ids),
                    Settlement.currency == bkg.currency,
                )
            )
        ).scalars().all()
        total_captured = sum((s.amount for s in stls), Decimal("0.0000"))
        if total_captured >= bkg.total and stls:
            settlement = stls[-1]

    if settlement is None:
        raise conflict("SETTLEMENT_REQUIRED", "Cannot confirm booking without a verified matching settlement")

    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    bkg, _tkts, rec_case = await finalize_booking_confirmation(
        db, ctx.tenant_id, ctx.actor_ref, bkg, settlement, op_key, now=eff_now
    )
    if rec_case is not None:
        await db.commit()
        raise conflict(
            "HOLD_EXPIRED",
            "Hold expired prior to confirmation; captured funds routed to reconciliation queue",
            {"reconciliation_case_id": str(rec_case.id)},
        )

    res = await _enrich_booking_detail(db, bkg)
    await save_idempotency(db, ctx.tenant_id, ctx.actor_ref, f"booking_confirm:{id}", op_key, payload, 200, res)
    await db.commit()
    return res


@router.post("/counter-sales/sell")
async def execute_counter_sale(
    request: Request,
    payload: dict[str, Any] = Body(...),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: PrincipalContext = Depends(require_permission("bkg.counter_sales:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-BKG-012 (FR-065, FR-066, WF-05, NFR-14): Atomic station counter cash sale using shared inventory."""
    op_key = idempotency_key or payload.get("operation_key")
    cached = await check_idempotency(db, ctx.tenant_id, "counter_sales_sell", op_key, payload)
    if cached:
        return cached

    if not ctx.staff:
        raise forbidden("STAFF_REQUIRED", "Assisted counter sales require a signed-in counter agent")

    shift_id = uuid.UUID(str(payload["shift_id"]))
    shift = (
        await db.execute(select(Shift).where(Shift.id == shift_id, Shift.tenant_id == ctx.tenant_id).with_for_update())
    ).scalar_one_or_none()
    if not shift:
        raise not_found("SHIFT_NOT_FOUND", "Cash shift not found")
    # FR-005 & FR-006: Enforce active station assignment
    verify_station_scope(ctx, shift.station_id)
    # FR-066 / AC-066 / WF-05: Shift must be open and match tender currency
    if shift.status != "open":
        raise conflict("INVALID_STATE", "Cannot record cash sale against a closed or counted shift")

    tender_currency = str(payload.get("currency") or shift.currency)
    if tender_currency != shift.currency:
        raise conflict(
            "SHIFT_CURRENCY_MISMATCH",
            f"Shift drawer currency is {shift.currency}, cannot post {tender_currency} tender (FR-113)",
        )

    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    op = (await db.execute(select(Operator).where(Operator.id == ctx.tenant_id))).scalar_one()

    # Accept existing hold_id OR atomically price + acquire hold in the same transaction
    if payload.get("hold_id"):
        hold_id = uuid.UUID(str(payload["hold_id"]))
        hold = (
            await db.execute(select(Hold).where(Hold.id == hold_id, Hold.tenant_id == ctx.tenant_id))
        ).scalar_one_or_none()
        if not hold:
            raise not_found("HOLD_NOT_FOUND", "Hold not found")
    else:
        selections = list(payload.get("selections") or [])
        quote_id_raw = payload.get("quote_id")
        if quote_id_raw:
            quote_id = uuid.UUID(str(quote_id_raw))
        else:
            q = await create_price_quote(
                db,
                ctx.tenant_id,
                ctx.actor_ref,
                trip_id=uuid.UUID(str(payload["trip_id"])),
                from_call_id=uuid.UUID(str(payload["from_call_id"])),
                to_call_id=uuid.UUID(str(payload["to_call_id"])),
                traveler_count=max(len(selections), 1),
                seat_class=str(payload.get("seat_class") or "STANDARD"),
                currency=tender_currency,
                promo_code=payload.get("promo_code"),
                now=eff_now,
            )
            quote_id = q.id
        hold = await acquire_seat_hold(
            db,
            ctx.tenant_id,
            ctx.actor_ref,
            owner_ref=f"staff:{ctx.staff.id}",
            owner_kind="counter",
            trip_id=uuid.UUID(str(payload["trip_id"])),
            quote_id=quote_id,
            selections=selections,
            now=eff_now,
        )

    bkg = await create_pending_booking(
        db,
        ctx.tenant_id,
        ctx.actor_ref,
        hold_id=hold.id,
        travelers_input=list(payload.get("travelers") or []),
        contact_input=payload.get("contact"),
        channel="counter",
        now=eff_now,
    )

    pi_doc = await next_document_number(db, ctx.tenant_id, "PAY", eff_now.year)
    pi = PaymentIntent(
        tenant_id=ctx.tenant_id,
        created_by=ctx.actor_ref,
        doc_number=pi_doc,
        status="captured",
        booking_id=bkg.id,
        amount=bkg.total,
        currency=bkg.currency,
        provider_ref=f"CASH-{shift.doc_number}-{bkg.pnr}",
        operation_key=f"cash_pi:{bkg.id}",
        tender_code=str(payload.get("tender_type") or "CASH"),
    )
    db.add(pi)
    await db.flush()

    rate_snap = Decimal(str(op.exchange_rate_khr or settings.DEFAULT_EXCHANGE_RATE_KHR))
    stl = Settlement(
        tenant_id=ctx.tenant_id,
        created_by=ctx.actor_ref,
        intent_id=pi.id,
        amount=bkg.total,
        currency=bkg.currency,
        captured_at=eff_now,
        tender_currency=tender_currency,
        tender_amount=bkg.total,
        rate_snapshot=rate_snap,
    )
    db.add(stl)
    await db.flush()

    cs = CounterSale(
        tenant_id=ctx.tenant_id,
        created_by=ctx.actor_ref,
        booking_id=bkg.id,
        shift_id=shift.id,
        agent_id=ctx.staff.id,
        tender_type=str(payload.get("tender_type") or "CASH"),
    )
    db.add(cs)
    db.add(
        CashMovement(
            tenant_id=ctx.tenant_id,
            created_by=ctx.actor_ref,
            shift_id=shift.id,
            booking_id=bkg.id,
            amount=bkg.total,
            movement_type="RECEIPT",
        )
    )
    await db.flush()

    await finalize_booking_confirmation(
        db, ctx.tenant_id, ctx.actor_ref, bkg, stl, op_key or f"cs:{cs.id}", now=eff_now
    )
    bkg_detail = await _enrich_booking_detail(db, bkg)
    res = {**serialize_model(cs), "booking": bkg_detail}
    await save_idempotency(db, ctx.tenant_id, ctx.actor_ref, "counter_sales_sell", op_key, payload, 200, res)
    await db.commit()
    return res


@router.post("/payment-intents/initiate", status_code=201)
async def initiate_payment_intent(
    request: Request,
    payload: dict[str, Any] = Body(...),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: PrincipalContext = Depends(require_permission("pay.payment_intents:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-PAY-003 (FR-069, FR-070, SEC-11, SEC-13): Bind payment attempt to expected amount, currency & operation_key."""
    op_key = str(idempotency_key or payload.get("operation_key") or "")
    if not op_key:
        raise unprocessable("OPERATION_KEY_REQUIRED", "operation_key or Idempotency-Key is required")

    cached = await check_idempotency(db, ctx.tenant_id, "payment_intents_initiate", op_key, payload)
    if cached:
        return cached

    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    booking_id = uuid.UUID(str(payload["booking_id"]))
    bkg = (
        await db.execute(select(Booking).where(Booking.id == booking_id, Booking.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not bkg:
        raise not_found("BOOKING_NOT_FOUND", "Booking not found")

    hold = (await db.execute(select(Hold).where(Hold.id == bkg.hold_id))).scalar_one()
    if hold.status != "active" or (ensure_utc(hold.expires_at) or eff_now) <= eff_now:
        raise conflict("HOLD_EXPIRED", "Cannot initiate payment on an expired hold")

    # Bind strictly to booking's expected total and currency unless explicit exchange delta is supplied
    expected_amount = Decimal(str(payload.get("amount") or bkg.total)).quantize(Decimal("0.01"))
    expected_curr = str(payload.get("currency") or bkg.currency)
    if not payload.get("is_exchange_delta") and (expected_amount != bkg.total.quantize(Decimal("0.01")) or expected_curr != bkg.currency):
        raise conflict("AMOUNT_MISMATCH", "Payment intent must match reservation total and currency")

    doc_no = await next_document_number(db, ctx.tenant_id, "PAY", eff_now.year)
    provider_ref = f"PSP-{doc_no}-{uuid.uuid4().hex[:6].upper()}"
    pi = PaymentIntent(
        tenant_id=ctx.tenant_id,
        created_by=ctx.actor_ref,
        doc_number=doc_no,
        status="pending",
        booking_id=bkg.id,
        amount=expected_amount,
        currency=expected_curr,
        provider_ref=provider_ref,
        operation_key=op_key,
        tender_code=str(payload.get("tender_code") or "HOSTED_CARD"),
    )
    db.add(pi)
    await db.flush()

    psp_session = await initiate_hosted_psp_session(
        intent_id=str(pi.id),
        booking_id=str(bkg.id),
        amount=str(expected_amount),
        currency=expected_curr,
    )
    checkout_url = (
        psp_session["checkout_url"]
        if psp_session.get("mode") == "external_psp"
        else f"/checkout/pay?intent_id={pi.id}&provider_ref={pi.provider_ref}"
    )
    res = {
        **serialize_model(pi),
        "hosted_checkout_url": checkout_url,
        "psp_mode": psp_session.get("mode", "hosted_sandbox"),
        "merchant": settings.PSP_MERCHANT,
    }
    await save_idempotency(db, ctx.tenant_id, ctx.actor_ref, "payment_intents_initiate", op_key, payload, 201, res)
    await db.commit()
    return res


@router.post("/provider-events/ingest")
async def ingest_provider_webhook(
    request: Request,
    payload: dict[str, Any] = Body(...),
    x_webhook_signature: str | None = Header(default=None, alias="X-Webhook-Signature"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: PrincipalContext | None = Depends(get_optional_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-PAY-007 (FR-071..FR-075, SEC-12): Authenticate, deduplicate, and reconcile PSP callback."""
    raw_bytes = await request.body()
    # Authenticate either via HMAC X-Webhook-Signature header OR authorized staff/service worker with pay.provider_events:M
    sig_ok = verify_webhook_signature(raw_bytes, x_webhook_signature)
    staff_ok = ctx is not None and (
        ctx.role_code == "SYS" or bool(ctx.permissions.get("PAY", {}).get("manage"))
    )
    if not sig_ok and not staff_ok:
        raise unauthorized("INVALID_PROVIDER_SIGNATURE", "Provider callback signature verification failed")

    tid = await resolve_public_tenant_id(db, ctx, payload.get("operator_code"))
    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    actor = ctx.actor_ref if ctx else "worker:psp_webhook"

    event_ref = str(payload.get("provider_event_ref") or idempotency_key or "")
    if not event_ref:
        raise unprocessable("EVENT_REF_REQUIRED", "provider_event_ref is required")

    payload_digest = sha256_hex(json.dumps(payload, sort_keys=True, default=str))

    # FR-071 / AC-071 / NFR-12: Deduplicate identical provider notifications
    existing_ev = (
        await db.execute(
            select(ProviderEvent).where(
                ProviderEvent.tenant_id == tid,
                ProviderEvent.provider_event_ref == event_ref,
            )
        )
    ).scalar_one_or_none()
    if existing_ev:
        if existing_ev.payload_digest != payload_digest:
            raise conflict("KEY_MISMATCH", "provider_event_ref replayed with altered payload")
        return {
            "acknowledged": True,
            "deduplicated": True,
            "provider_event_id": str(existing_ev.id),
        }

    provider_ref = str(payload.get("provider_ref") or "")
    captured_amount = Decimal(str(payload.get("amount") or "0")).quantize(Decimal("0.01"))
    captured_currency = str(payload.get("currency") or "USD")
    tender_currency = str(payload.get("tender_currency") or captured_currency)
    op = (await db.execute(select(Operator).where(Operator.id == tid))).scalar_one()
    rate_snap = Decimal(str(payload.get("rate_snapshot") or op.exchange_rate_khr or settings.DEFAULT_EXCHANGE_RATE_KHR))
    tender_amount = (
        Decimal(str(payload["tender_amount"]))
        if payload.get("tender_amount") is not None
        else (
            (captured_amount * rate_snap).quantize(Decimal("1"))
            if captured_currency == "USD" and tender_currency == "KHR"
            else captured_amount
        )
    )

    pi = (
        await db.execute(
            select(PaymentIntent)
            .where(PaymentIntent.tenant_id == tid, PaymentIntent.provider_ref == provider_ref)
            .with_for_update()
        )
    ).scalar_one_or_none()

    pev = ProviderEvent(
        tenant_id=tid,
        created_by=actor,
        intent_id=pi.id if pi else None,
        provider_event_ref=event_ref,
        payload_digest=payload_digest,
        received_at=eff_now,
    )
    db.add(pev)
    await db.flush()

    # FR-072 / AC-072: Quarantine unmatched provider events for reconciliation
    if pi is None:
        rec_doc = await next_document_number(db, tid, "REC", eff_now.year)
        rc = ReconciliationCase(
            tenant_id=tid,
            created_by=actor,
            doc_number=rec_doc,
            status="open",
            provider_event_id=pev.id,
            reason_code="UNMATCHED_PROVIDER_REF",
        )
        db.add(rc)
        await db.commit()
        return {
            "acknowledged": True,
            "outcome": "quarantined_unmatched",
            "provider_event_id": str(pev.id),
            "reconciliation_case_id": str(rc.id),
        }

    # FR-069 / AC-069: Check expected amount, currency & merchant
    merchant = str(payload.get("merchant") or settings.PSP_MERCHANT)
    if (
        captured_amount != pi.amount.quantize(Decimal("0.01"))
        or captured_currency != pi.currency
        or merchant != settings.PSP_MERCHANT
    ):
        rec_doc = await next_document_number(db, tid, "REC", eff_now.year)
        rc = ReconciliationCase(
            tenant_id=tid,
            created_by=actor,
            doc_number=rec_doc,
            status="open",
            provider_event_id=pev.id,
            reason_code="AMOUNT_OR_CURRENCY_MISMATCH",
        )
        db.add(rc)
        await db.commit()
        return {
            "acknowledged": True,
            "outcome": "quarantined_mismatch",
            "provider_event_id": str(pev.id),
            "reconciliation_case_id": str(rc.id),
        }

    # Record captured settlement
    if pi.status == "pending":
        transition_doc_status(pi, "captured")

    stl = Settlement(
        tenant_id=tid,
        created_by=actor,
        intent_id=pi.id,
        amount=captured_amount,
        currency=captured_currency,
        captured_at=eff_now,
        tender_currency=tender_currency,
        tender_amount=tender_amount,
        rate_snapshot=rate_snap,
    )
    db.add(stl)
    await db.flush()

    bkg = (await db.execute(select(Booking).where(Booking.id == pi.booking_id).with_for_update())).scalar_one()
    bkg, tkts, late_case = await finalize_booking_confirmation(
        db, tid, actor, bkg, stl, f"webhook:{event_ref}", now=eff_now
    )
    if late_case is not None:
        late_case.provider_event_id = pev.id
        await db.commit()
        return {
            "acknowledged": True,
            "outcome": "late_capture_reconciliation",
            "settlement_id": str(stl.id),
            "reconciliation_case_id": str(late_case.id),
            "tickets_issued": 0,
        }

    await db.commit()
    return {
        "acknowledged": True,
        "outcome": "confirmed",
        "booking_id": str(bkg.id),
        "pnr": bkg.pnr,
        "settlement_id": str(stl.id),
        "tickets_issued": len(tkts),
    }


@router.post("/settlements/{id}/reconcile")
async def reconcile_settlement_currency(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("pay.settlements:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-PAY-010 (FR-074, AC-074): Reconcile settlement currency using stored exchange-rate snapshot."""
    stl = (
        await db.execute(select(Settlement).where(Settlement.id == id, Settlement.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not stl:
        raise not_found("SETTLEMENT_NOT_FOUND", "Settlement not found")
    khr_reconciled = (
        (stl.amount * stl.rate_snapshot).quantize(Decimal("0.01"))
        if stl.currency == "USD"
        else stl.amount.quantize(Decimal("0.01"))
    )
    await post_balanced_journal(
        db,
        ctx.tenant_id,
        ctx.actor_ref,
        event_ref=f"settlement:{stl.id}",
        currency=stl.currency,
        lines=[
            ("100", stl.amount, Decimal("0.0000"), "Reconciled settlement clearing"),
            ("230", Decimal("0.0000"), stl.amount, "Reconciled passenger advances"),
        ],
        settlement_id=stl.id,
    )
    await db.commit()
    return {
        **serialize_model(stl),
        "reconciled_khr_equivalent": str(khr_reconciled),
    }


@router.post("/reconciliation-cases/{id}/resolve")
async def resolve_reconciliation_case(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(require_permission("pay.reconciliation_cases:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-PAY-015 (FR-075, FR-076, AC-076): Require independent provider evidence_ref before resolving."""
    rc = (
        await db.execute(
            select(ReconciliationCase).where(
                ReconciliationCase.id == id, ReconciliationCase.tenant_id == ctx.tenant_id
            )
        )
    ).scalar_one_or_none()
    if not rc:
        raise not_found("CASE_NOT_FOUND", "Reconciliation case not found")
    assert_row_version(rc, payload.get("row_version"))

    evidence_ref = str(payload.get("evidence_ref") or rc.evidence_ref or "").strip()
    if not evidence_ref:
        raise unprocessable(
            "EVIDENCE_REQUIRED",
            "Independent provider evidence_ref is mandatory before resolving a variance case (FR-076)",
        )
    if evidence_ref.lower().startswith("screenshot"):
        raise unprocessable("INVALID_EVIDENCE", "A customer screenshot cannot authorize settlement resolution")

    rc.evidence_ref = evidence_ref
    rc.resolution_code = str(payload.get("resolution_code") or "REFUND_OR_ADJUSTED")
    if ctx.staff:
        rc.owner_id = ctx.staff.id
    transition_doc_status(rc, "resolved")
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "RECONCILIATION_RESOLVED", f"case:{rc.id}", rc.resolution_code
    )
    await db.commit()
    return serialize_model(rc)


@router.post("/tickets/{id}/issue")
async def issue_ticket_action(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: PrincipalContext = Depends(require_permission("tkt.tickets:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-TKT-005 (FR-077, AC-077): Idempotent ticket issuance returning existing active ticket."""
    tkt = (
        await db.execute(select(Ticket).where(Ticket.id == id, Ticket.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not tkt:
        raise not_found("TICKET_NOT_FOUND", "Ticket not found")
    item = (await db.execute(select(BookingItem).where(BookingItem.id == tkt.item_id))).scalar_one()
    bkg = (await db.execute(select(Booking).where(Booking.id == item.booking_id))).scalar_one()
    active = await issue_ticket_for_item(db, ctx.tenant_id, ctx.actor_ref, bkg, item, revision=tkt.revision)
    await db.commit()
    return serialize_model(active)


@router.post("/tickets/{id}/reissue")
async def reissue_ticket_action(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("tkt.tickets:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-TKT-006 (FR-078, FR-080, AC-078, AC-080): Supersede current ticket, invalidate old QR token, issue rev+1."""
    tkt = (
        await db.execute(select(Ticket).where(Ticket.id == id, Ticket.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not tkt:
        raise not_found("TICKET_NOT_FOUND", "Ticket not found")
    if tkt.status != "issued":
        raise conflict("INVALID_STATE", f"Cannot reissue ticket in status '{tkt.status}'")
    assert_row_version(tkt, payload.get("row_version"))
    item = (await db.execute(select(BookingItem).where(BookingItem.id == tkt.item_id))).scalar_one()
    bkg = (await db.execute(select(Booking).where(Booking.id == item.booking_id))).scalar_one()
    new_tkt = await issue_ticket_for_item(
        db, ctx.tenant_id, ctx.actor_ref, bkg, item, revision=tkt.revision + 1
    )
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "TICKET_REISSUED", f"ticket:{new_tkt.id}", f"Superseded {tkt.id}"
    )
    await db.commit()
    return serialize_model(new_tkt)


@router.post("/ticket-tokens/{id}/verify")
async def verify_ticket_token(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("tkt.ticket_tokens:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-TKT-010 (FR-079, FR-080): Verify opaque boarding credential & current ticket revision."""
    tok = (
        await db.execute(select(TicketToken).where(TicketToken.id == id, TicketToken.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not tok:
        raise not_found("TOKEN_NOT_FOUND", "Ticket token not found")
    tkt = (await db.execute(select(Ticket).where(Ticket.id == tok.ticket_id))).scalar_one()
    now = utc_now()
    if not tok.active or tkt.status == "superseded":
        raise conflict("TOKEN_SUPERSEDED", "Ticket credential has been superseded")
    if tkt.status != "issued" or (ensure_utc(tok.valid_until) or now) <= now:
        raise conflict("INVALID_STATE", f"Ticket credential is not valid for travel (status={tkt.status})")
    return {
        **serialize_model(tok),
        "valid": True,
        "ticket_status": tkt.status,
        "revision": tkt.revision,
        "serial": tkt.serial,
    }


@router.post("/artifacts/{id}/download")
async def download_ticket_artifact(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("tkt.artifacts:V")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-TKT-013 (FR-081, FR-082, FR-085, SEC-19): Regenerate/retrieve artifact from issued snapshot + 15-min presigned URL."""
    art = (
        await db.execute(select(Artifact).where(Artifact.id == id, Artifact.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not art:
        raise not_found("ARTIFACT_NOT_FOUND", "Ticket artifact not found")

    tkt = (await db.execute(select(Ticket).where(Ticket.id == art.ticket_id))).scalar_one()
    item = (await db.execute(select(BookingItem).where(BookingItem.id == tkt.item_id))).scalar_one()
    bkg = (await db.execute(select(Booking).where(Booking.id == item.booking_id))).scalar_one()

    # SEC-04: Enforce passenger/guest ownership
    if ctx.principal_type == "passenger" and (not ctx.passenger or bkg.account_id != ctx.passenger.id):
        raise forbidden("OWNERSHIP_REQUIRED", "Passenger does not own this ticket")
    if ctx.principal_type == "guest" and ctx.guest_booking_id != bkg.id:
        raise forbidden("OWNERSHIP_REQUIRED", "Guest grant is not scoped to this booking")

    # FR-082 / AC-082: Ensure PDF bytes exist; if missing, regenerate strictly from frozen art.snapshot!
    existing_bytes = await get_private_object(art.object_key)
    if not existing_bytes:
        pdf_bytes = render_ticket_pdf(art.snapshot, locale=art.locale)
        await put_private_object(art.object_key, pdf_bytes, "application/pdf")

    presigned_url = generate_presigned_s3_url(art.object_key, expires_seconds=900)
    return {
        **serialize_model(art),
        "ticket_status": tkt.status,
        "serial": tkt.serial,
        "revision": tkt.revision,
        "presigned_url": presigned_url,
        "expires_in_seconds": 900,
        "direct_download_path": f"/api/v1/artifacts/{art.id}/pdf",
    }


@router.get("/artifacts/{id}/pdf")
async def stream_ticket_artifact_pdf(
    id: uuid.UUID,
    locale: str | None = None,
    ctx: PrincipalContext = Depends(require_permission("tkt.artifacts:V")),
    db: AsyncSession = Depends(get_db),
) -> Response:
    art = (
        await db.execute(select(Artifact).where(Artifact.id == id, Artifact.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not art:
        raise not_found("ARTIFACT_NOT_FOUND", "Artifact not found")
    tkt = (await db.execute(select(Ticket).where(Ticket.id == art.ticket_id))).scalar_one()
    item = (await db.execute(select(BookingItem).where(BookingItem.id == tkt.item_id))).scalar_one()
    bkg = (await db.execute(select(Booking).where(Booking.id == item.booking_id))).scalar_one()
    if ctx.principal_type == "passenger" and (not ctx.passenger or bkg.account_id != ctx.passenger.id):
        raise forbidden("OWNERSHIP_REQUIRED", "Passenger does not own this ticket")
    if ctx.principal_type == "guest" and ctx.guest_booking_id != bkg.id:
        raise forbidden("OWNERSHIP_REQUIRED", "Guest grant is not scoped to this booking")

    req_locale = locale if locale in ("en", "km", "zh") else None
    if req_locale and req_locale != art.locale:
        pdf_bytes = render_ticket_pdf(art.snapshot, locale=req_locale)
    else:
        pdf_bytes = await get_private_object(art.object_key)
        if not pdf_bytes:
            pdf_bytes = render_ticket_pdf(art.snapshot, locale=art.locale)
            await put_private_object(art.object_key, pdf_bytes, "application/pdf")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{tkt.serial}_rev{tkt.revision}.pdf"'},
    )


@router.post("/delivery-attempts/{id}/resend")
async def resend_ticket_delivery(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("tkt.delivery_attempts:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-TKT-016 (FR-083, FR-084, AC-084): Retry delivery without creating another travel entitlement."""
    prev = (
        await db.execute(
            select(DeliveryAttempt).where(DeliveryAttempt.id == id, DeliveryAttempt.tenant_id == ctx.tenant_id)
        )
    ).scalar_one_or_none()
    if not prev:
        raise not_found("DELIVERY_ATTEMPT_NOT_FOUND", "Delivery attempt not found")
    retry = DeliveryAttempt(
        tenant_id=ctx.tenant_id,
        created_by=ctx.actor_ref,
        ticket_id=prev.ticket_id,
        channel=str(payload.get("channel") or prev.channel),
        outcome=str(payload.get("simulated_outcome") or "sent"),
        provider_ref=f"resend-{uuid.uuid4().hex[:8]}",
    )
    db.add(retry)
    await db.commit()
    return serialize_model(retry)
