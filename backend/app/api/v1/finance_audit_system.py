"""M14 Finance/Shifts/Journal, M15 Audit/Reports/Messages/Imports, Dashboard, Settings RBAC, Attachments & System Health."""

from datetime import date, datetime, timedelta
from decimal import Decimal
import gzip
import json
from pathlib import Path
from typing import Any
import uuid

from fastapi import APIRouter, Body, Depends, File, Form, Header, Query, Request, UploadFile
from fastapi.responses import PlainTextResponse, Response
from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.deps import (
    PrincipalContext,
    assert_mfa,
    get_current_principal,
    has_flag,
    require_permission,
    require_staff,
    verify_station_scope,
)
from app.core.exceptions import conflict, forbidden, not_found, unprocessable
from app.core.rbac import ACTION_FLAGS, DEFAULT_RBAC_MATRIX, MODULES, ROLE_DEFINITIONS
from app.core.security import utc_now
from app.services.gateway_service import (
    check_gateways_health,
    check_redis_health,
    send_facebook_messenger_message,
    send_telegram_message,
)
from app.services.facebook_service import (
    is_facebook_configured,
    process_inbound_messenger_event,
    verify_facebook_signature,
)
from app.services.telegram_service import (
    ALL_TELEGRAM_CATEGORIES,
    enabled_telegram_categories,
    is_telegram_configured,
)
from app.models import (
    Attachment,
    AuditEvent,
    Booking,
    CashMovement,
    Closing,
    DocumentSequence,
    Hold,
    ImportBatch,
    JournalExport,
    LegInventory,
    Message,
    Notification,
    Operator,
    Preference,
    ReconciliationCase,
    Refund,
    ReportRun,
    RolePermission,
    Route,
    Settlement,
    Shift,
    Staff,
    Station,
    StopCall,
    Ticket,
    Trip,
    Vehicle,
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
from app.services.import_service import MAX_ROWS, commit_rows, validate_rows
from app.services.messaging_service import DISPATCHED_STATES, dispatch_message
from app.services.report_service import REPORT_CATALOG, can_run_report, execute_report, export_report_pdf, export_report_xlsx
from app.services.storage_service import (
    check_minio_health,
    generate_presigned_s3_url,
    get_private_object,
    put_private_object,
    validate_upload_file,
)

router = APIRouter()


# --- M14: Cash Shifts, Movements, Closings & Journal Exports ---
@router.post("/shifts/open")
async def open_cash_shift(
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(require_permission("fin.shifts:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-FIN-006 (FR-005, FR-112, FR-113): Prevent overlapping open shifts per cashier/till/currency."""
    station_id = uuid.UUID(str(payload["station_id"]))
    verify_station_scope(ctx, station_id)

    if not ctx.staff:
        raise forbidden("STAFF_REQUIRED", "A cash shift needs a signed-in cashier")
    cashier_id = uuid.UUID(str(payload.get("cashier_id") or ctx.staff.id))
    if cashier_id != ctx.staff.id:
        if ctx.role_code not in ("SUP", "SYS"):
            raise forbidden("SUPERVISOR_REQUIRED", "Only a supervisor can open a shift for another cashier")
        known = (
            await db.execute(select(Staff.id).where(Staff.id == cashier_id, Staff.tenant_id == ctx.tenant_id))
        ).scalar_one_or_none()
        if not known:
            raise unprocessable("INVALID_REFERENCE", "cashier_id does not reference an existing staff member")
    till_code = str(payload.get("till_code") or "TILL-01").strip().upper()
    currency = str(payload.get("currency") or "USD").strip().upper()
    opening_float = Decimal(str(payload.get("opening_float") or "0.00")).quantize(Decimal("0.01"))
    if opening_float < Decimal("0"):
        raise unprocessable("NEGATIVE_FLOAT", "Opening float cannot be negative")

    # FR-112 / AC-112 & FR-113 / AC-113: Allow separate currencies per drawer, block overlapping open shift in same currency!
    overlap = (
        await db.execute(
            select(Shift).where(
                Shift.tenant_id == ctx.tenant_id,
                Shift.currency == currency,
                Shift.status == "open",
                # one open drawer per till, and one per cashier, in each currency (BR-FIN-01)
                or_(
                    and_(Shift.station_id == station_id, Shift.till_code == till_code),
                    Shift.cashier_id == cashier_id,
                ),
            )
        )
    ).scalars().first()
    if overlap:
        raise conflict(
            "SHIFT_ALREADY_OPEN",
            f"An open {currency} shift already exists on till {till_code} or for this cashier (FR-112)",
        )

    doc_no = await next_document_number(db, ctx.tenant_id, "SHF")
    sh = Shift(
        tenant_id=ctx.tenant_id,
        created_by=ctx.actor_ref,
        doc_number=doc_no,
        status="open",
        station_id=station_id,
        cashier_id=cashier_id,
        opening_float=opening_float,
        currency=currency,
        till_code=till_code,
    )
    db.add(sh)
    await db.flush()
    await record_audit_event(db, ctx.tenant_id, ctx.actor_ref, "SHIFT_OPENED", f"shift:{sh.id}")
    await db.commit()
    return serialize_model(sh)


@router.post("/shifts/{id}/close")
async def close_cash_shift(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(require_permission("fin.shifts:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-FIN-005 (FR-113, FR-116, FR-117, WF-11): Freeze shift, compute expected vs counted variance, flag nonzero variance."""
    sh = (
        await db.execute(select(Shift).where(Shift.id == id, Shift.tenant_id == ctx.tenant_id).with_for_update())
    ).scalar_one_or_none()
    if not sh:
        raise not_found("SHIFT_NOT_FOUND", "Shift not found")
    verify_station_scope(ctx, sh.station_id)
    assert_row_version(sh, payload.get("row_version"))
    if sh.status != "open":
        raise conflict("INVALID_STATE", f"This shift is already {sh.status}; it is counted once")
    if payload.get("counted") in (None, ""):
        raise unprocessable("COUNT_REQUIRED", "Enter the physically counted cash (FR-116)")

    movs = (await db.execute(select(CashMovement).where(CashMovement.shift_id == sh.id))).scalars().all()
    signed_sum = Decimal("0.0000")
    for m in movs:
        if m.movement_type in ("PAYOUT",):
            signed_sum -= abs(m.amount)
        else:
            signed_sum += m.amount
    expected = (sh.opening_float + signed_sum).quantize(Decimal("0.01"))
    counted = Decimal(str(payload["counted"])).quantize(Decimal("0.01"))
    # FR-116 / AC-116: variance = counted - expected ($34 - $35 = -$1.00)
    variance = (counted - expected).quantize(Decimal("0.01"))

    cls = Closing(
        tenant_id=ctx.tenant_id,
        created_by=ctx.actor_ref,
        shift_id=sh.id,
        counted=counted,
        expected=expected,
        variance=variance,
        variance_flagged=(variance != Decimal("0.00")),
    )
    db.add(cls)
    # FR-117 / AC-117: Nonzero variance stays 'counted' & flagged until independent supervisor disposition!
    transition_doc_status(sh, "counted")
    if variance == Decimal("0.00"):
        transition_doc_status(sh, "closed")
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "SHIFT_COUNTED", f"shift:{sh.id}", None,
        {"expected": str(expected), "counted": str(counted), "variance": str(variance)},
    )

    await db.commit()
    return {
        **serialize_model(sh),
        "closing": serialize_model(cls),
    }


@router.post("/cash-movements/{id}/reverse")
async def reverse_cash_movement(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(require_permission("fin.cash_movements:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-FIN-010 (FR-114, FR-115, AC-115): Immutable cash movements corrected strictly via linked opposite reversal."""
    orig = (
        await db.execute(
            select(CashMovement).where(CashMovement.id == id, CashMovement.tenant_id == ctx.tenant_id)
        )
    ).scalar_one_or_none()
    if not orig:
        raise not_found("CASH_MOVEMENT_NOT_FOUND", "Cash movement not found")
    sh = (await db.execute(select(Shift).where(Shift.id == orig.shift_id))).scalar_one()
    verify_station_scope(ctx, sh.station_id)
    if orig.movement_type == "REVERSAL":
        raise conflict("INVALID_STATE", "A reversal cannot itself be reversed")
    if not str(payload.get("reason") or "").strip():
        raise unprocessable("REASON_REQUIRED", "A reason is mandatory for a cash reversal")
    if sh.status != "open":
        raise conflict("INVALID_STATE", "Cannot post reversal to a non-open shift")
    already = (
        await db.execute(select(CashMovement).where(CashMovement.reversal_of == orig.id))
    ).scalar_one_or_none()
    if already:
        raise conflict("ALREADY_REVERSED", "Cash movement has already been reversed")

    signed_orig = -abs(orig.amount) if orig.movement_type == "PAYOUT" else orig.amount
    rev = CashMovement(
        tenant_id=ctx.tenant_id,
        created_by=ctx.actor_ref,
        shift_id=orig.shift_id,
        booking_id=orig.booking_id,
        amount=-signed_orig,
        movement_type="REVERSAL",
        reversal_of=orig.id,
    )
    db.add(rev)
    await record_audit_event(
        db,
        ctx.tenant_id,
        ctx.actor_ref,
        "CASH_MOVEMENT_REVERSED",
        f"cash_movement:{orig.id}",
        str(payload.get("reason") or "Reversal"),
    )
    await db.commit()
    return serialize_model(rev)


@router.post("/closings/{id}/review")
async def review_closing_variance(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(require_permission("fin.closings:M", require_mfa=True)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-FIN-015 (FR-117, AC-117, SEC-05): Independent supervisor disposition of nonzero cash drawer variance."""
    cls = (
        await db.execute(select(Closing).where(Closing.id == id, Closing.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not cls:
        raise not_found("CLOSING_NOT_FOUND", "Closing record not found")
    assert_row_version(cls, payload.get("row_version"))
    sh = (await db.execute(select(Shift).where(Shift.id == cls.shift_id).with_for_update())).scalar_one()
    # FR-117 names a supervisor, not any role that can manage finance
    if ctx.role_code not in ("SUP", "SYS"):
        raise forbidden("SUPERVISOR_REQUIRED", "Variance disposition requires a Station Supervisor")
    verify_station_scope(ctx, sh.station_id)
    if not cls.variance_flagged:
        raise conflict("INVALID_STATE", "This closing has no variance waiting for review")

    # SEC-05: Reviewer cannot be the cashier who ran the shift!
    if ctx.staff and sh.cashier_id == ctx.staff.id:
        raise forbidden(
            "SEPARATION_OF_DUTIES_VIOLATION",
            "Cashier cannot self-approve a nonzero shift variance",
        )
    reason = str(payload.get("reason") or payload.get("disposition_note") or "").strip()
    if not reason:
        raise unprocessable("REASON_REQUIRED", "Supervisor disposition reason is required")

    cls.reviewed_by = ctx.staff.id if ctx.staff else None
    cls.disposition_note = reason
    cls.variance_flagged = False
    cls.row_version += 1
    if sh.status == "counted":
        transition_doc_status(sh, "closed")
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "CLOSING_VARIANCE_REVIEWED", f"closing:{cls.id}", reason
    )
    await db.commit()
    return serialize_model(cls)


@router.post("/journal-exports/{id}/export")
async def export_journal_batch(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("fin.journal_exports:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-FIN-019 (FR-118, FR-119, AC-118, AC-119): Replay-safe balanced double-entry journal export."""
    # Ensure every settlement has balanced postings using stable event_ref (reusing event references on replay!)
    stls = (await db.execute(select(Settlement).where(Settlement.tenant_id == ctx.tenant_id))).scalars().all()
    for s in stls:
        existing_ref = (
            await db.execute(
                select(JournalExport).where(
                    JournalExport.tenant_id == ctx.tenant_id,
                    JournalExport.settlement_id == s.id,
                )
            )
        ).scalars().first()
        if not existing_ref:
            await post_balanced_journal(
                db,
                ctx.tenant_id,
                ctx.actor_ref,
                event_ref=f"settlement:{s.id}",
                currency=s.currency,
                lines=[
                    ("100", s.amount, Decimal("0.0000"), "Cash or PSP clearing"),
                    ("230", Decimal("0.0000"), s.amount, "Passenger advances"),
                ],
                settlement_id=s.id,
            )

    rows = (
        await db.execute(
            select(JournalExport)
            .where(JournalExport.tenant_id == ctx.tenant_id)
            .order_by(JournalExport.created_at.asc())
        )
    ).scalars().all()
    await db.commit()

    by_curr: dict[str, dict[str, Decimal]] = {}
    for r in rows:
        g = by_curr.setdefault(r.currency, {"debit": Decimal("0.00"), "credit": Decimal("0.00")})
        g["debit"] += r.debit
        g["credit"] += r.credit

    return {
        "requested_id": str(id),
        "entry_count": len(rows),
        "event_refs": sorted({r.event_ref for r in rows}),
        "totals_by_currency": {
            c: {
                "debit": str(v["debit"].quantize(Decimal("0.01"))),
                "credit": str(v["credit"].quantize(Decimal("0.01"))),
                "balanced": v["debit"] == v["credit"],
            }
            for c, v in by_curr.items()
        },
        "items": [serialize_model(r) for r in rows],
    }


# --- M15: Report Runs, Messages & Imports ---
@router.post("/report-runs/{id}/run")
async def run_report_action(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("aud.report_runs:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-AUD-007 (FR-122, FR-123, FR-128): Execute report run at recorded cutoff and snapshot totals."""
    rr = (
        await db.execute(select(ReportRun).where(ReportRun.id == id, ReportRun.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not rr:
        raise not_found("REPORT_RUN_NOT_FOUND", "Report run not found")
    res = await execute_report(db, ctx, rr.report_code, rr.filters, rr.cutoff_at)
    xlsx_bytes = export_report_xlsx(res)
    obj_key = f"tenants/{ctx.tenant_id}/reports/{rr.id}_{rr.report_code}.xlsx"
    await put_private_object(
        obj_key, xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    rr.export_object_key = obj_key
    rr.result_snapshot = res
    rr.row_version += 1
    await db.commit()
    return {**serialize_model(rr), "report": res}


@router.post("/messages/{id}/dispatch")
async def dispatch_message_action(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("aud.messages:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-AUD-011 (FR-058, FR-059, FR-124, FR-125): Evaluate current consent at dispatch & suppress duplicate sends."""
    msg = (
        await db.execute(select(Message).where(Message.id == id, Message.tenant_id == ctx.tenant_id).with_for_update())
    ).scalar_one_or_none()
    if not msg:
        raise not_found("MESSAGE_NOT_FOUND", "Message not found")

    # FR-125 / AC-125: Suppress repeated dispatch of an already dispatched occurrence
    if msg.delivery_state in DISPATCHED_STATES:
        return {**serialize_model(msg), "suppressed_duplicate": True}

    # FR-058 & FR-059 / AC-059: consent is evaluated inside dispatch_message, at the moment of sending
    outcome = await dispatch_message(db, msg)
    await record_audit_event(db, ctx.tenant_id, ctx.actor_ref, "MESSAGE_DISPATCHED", f"message:{msg.id}", outcome)
    await db.commit()
    return {
        **serialize_model(msg),
        "suppressed_duplicate": False,
        "suppressed_by_consent": outcome == "suppressed",
    }


@router.post("/imports/{id}/validate")
async def validate_import_batch(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("aud.imports:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-AUD-016 (FR-126, AC-126, SEC-29): Quarantine validation of timetable/route/fleet import rows."""
    imp = (
        await db.execute(select(ImportBatch).where(ImportBatch.id == id, ImportBatch.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not imp:
        raise not_found("IMPORT_NOT_FOUND", "Import batch not found")
    assert_row_version(imp, payload.get("row_version"))

    if imp.status not in ("staged", "validated"):
        raise conflict("INVALID_STATE", f"A {imp.status} batch cannot be validated again; stage the file again")
    rows = imp.source_rows if isinstance(imp.source_rows, list) else []
    if len(rows) > MAX_ROWS:
        raise unprocessable("IMPORT_ROW_LIMIT_EXCEEDED", f"Batch exceeds {MAX_ROWS} row quarantine limit")
    errors_report = await validate_rows(db, ctx.tenant_id, imp.import_kind, rows)

    imp.row_count = len(rows)
    imp.errors = len(errors_report)
    imp.validation_report = errors_report
    if imp.status == "staged":
        transition_doc_status(imp, "rejected" if errors_report else "validated")
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "IMPORT_VALIDATED", f"import:{imp.id}", None,
        {"rows": len(rows), "errors": len(errors_report)},
    )
    await db.commit()
    return serialize_model(imp)


@router.post("/imports/{id}/commit")
async def commit_import_batch(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: PrincipalContext = Depends(require_permission("aud.imports:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-AUD-017 (FR-126, FR-127, AC-126, AC-127): Commit validated import using stable source keys without duplicates."""
    op_key = idempotency_key or payload.get("operation_key")
    cached = await check_idempotency(db, ctx.tenant_id, f"import_commit:{id}", op_key, payload)
    if cached:
        return cached

    imp = (
        await db.execute(
            select(ImportBatch).where(ImportBatch.id == id, ImportBatch.tenant_id == ctx.tenant_id).with_for_update()
        )
    ).scalar_one_or_none()
    if not imp:
        raise not_found("IMPORT_NOT_FOUND", "Import batch not found")
    if imp.status == "committed":
        return serialize_model(imp)
    if imp.status != "validated" or imp.errors > 0:
        raise conflict("INVALID_STATE", "Import batch must pass validation with zero errors before commit")

    created, skipped_existing = await commit_rows(
        db, ctx.tenant_id, ctx.actor_ref, imp.import_kind, list(imp.source_rows or [])
    )
    transition_doc_status(imp, "committed")
    res = {**serialize_model(imp), "created_count": created, "skipped_existing": skipped_existing}
    if imp.import_kind == "routes":
        res["created_routes"] = created
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "IMPORT_COMMITTED", f"import:{imp.id}", None,
        {"created": created, "skipped_existing": skipped_existing},
    )
    await save_idempotency(db, ctx.tenant_id, ctx.actor_ref, f"import_commit:{id}", op_key, payload, 200, res)
    await db.commit()
    return res


# --- Executive Dashboard, Unified Reports, Settings RBAC, Attachments, Notifications & Health ---
@router.get("/dashboard/summary")
async def get_dashboard_summary(
    period: str = "ytd",
    ctx: PrincipalContext = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Executive Dashboard KPIs, dual-series revenue vs refunds chart, channel mix, departure load & recent sales."""
    tid = ctx.tenant_id
    op = (await db.execute(select(Operator).where(Operator.id == tid))).scalar_one()
    bkgs = (await db.execute(select(Booking).where(Booking.tenant_id == tid))).scalars().all()
    all_confirmed = [b for b in bkgs if b.status in ("confirmed", "completed")]
    all_refunds = (
        await db.execute(
            select(Refund).where(Refund.tenant_id == tid, Refund.status.in_(["approved", "submitted", "paid"]))
        )
    ).scalars().all()

    today = utc_now().date()
    p_norm = (period or "ytd").lower()
    if p_norm == "today":
        start_d = today
    elif p_norm == "7d":
        start_d = today - timedelta(days=6)
    elif p_norm == "mtd":
        start_d = today.replace(day=1)
    else:
        p_norm = "ytd"
        start_d = date(today.year, 1, 1)

    confirmed = [
        b for b in all_confirmed if (b.origin_service_date and b.origin_service_date >= start_d)
    ]
    refunds = [
        r for r in all_refunds if (r.created_at and r.created_at.date() >= start_d)
    ]

    gross_rev = sum((b.total for b in confirmed if b.currency == "USD"), Decimal("0.00"))
    refund_sum = sum((r.amount for r in refunds if r.currency == "USD"), Decimal("0.00"))

    trips = (
        await db.execute(select(Trip).where(Trip.tenant_id == tid).order_by(Trip.scheduled_start.asc()))
    ).scalars().all()
    active_holds = (
        await db.execute(select(Hold).where(Hold.tenant_id == tid, Hold.status == "active"))
    ).scalars().all()
    open_cases = (
        await db.execute(
            select(ReconciliationCase).where(
                ReconciliationCase.tenant_id == tid, ReconciliationCase.status != "resolved"
            )
        )
    ).scalars().all()
    open_shifts = (
        await db.execute(select(Shift).where(Shift.tenant_id == tid, Shift.status == "open"))
    ).scalars().all()
    tickets = (await db.execute(select(Ticket).where(Ticket.tenant_id == tid))).scalars().all()

    # Channel mix scoped to selected period
    by_channel: dict[str, Decimal] = {}
    for b in (b for b in confirmed if b.currency == "USD"):
        by_channel[b.channel] = by_channel.get(b.channel, Decimal("0.00")) + b.total

    # Trajectory series: 12-month buckets for YTD, daily buckets for MTD / 7D / TODAY
    series: list[dict[str, Any]] = []
    if p_norm == "ytd":
        for m_offset in range(-11, 1):
            yr = today.year
            mo = today.month + m_offset
            while mo <= 0:
                mo += 12
                yr -= 1
            m_label = date(yr, mo, 1).strftime("%b")
            m_rev = sum(
                (
                    b.total
                    for b in all_confirmed
                    if b.currency == "USD"
                    and b.origin_service_date
                    and b.origin_service_date.year == yr
                    and b.origin_service_date.month == mo
                ),
                Decimal("0.00"),
            )
            m_rfd = sum(
                (
                    r.amount
                    for r in all_refunds
                    if r.currency == "USD"
                    and r.created_at
                    and r.created_at.date().year == yr
                    and r.created_at.date().month == mo
                ),
                Decimal("0.00"),
            )
            series.append(
                {
                    "date": f"{yr:04d}-{mo:02d}",
                    "label": m_label,
                    "revenue": float(m_rev.quantize(Decimal("0.01"))),
                    "refunds": float(m_rfd.quantize(Decimal("0.01"))),
                }
            )
    elif p_norm == "mtd":
        days_count = max((today - start_d).days + 1, 7)
        for idx in range(days_count):
            d = start_d + timedelta(days=idx)
            day_rev = sum((b.total for b in all_confirmed if b.currency == "USD" and b.origin_service_date == d), Decimal("0.00"))
            day_rfd = sum((r.amount for r in all_refunds if r.currency == "USD" and r.created_at.date() == d), Decimal("0.00"))
            series.append(
                {
                    "date": d.isoformat(),
                    "label": d.strftime("%b %d"),
                    "revenue": float(day_rev.quantize(Decimal("0.01"))),
                    "refunds": float(day_rfd.quantize(Decimal("0.01"))),
                }
            )
    else:
        for offset in range(-5, 2):
            d = today + timedelta(days=offset)
            day_rev = sum((b.total for b in all_confirmed if b.currency == "USD" and b.origin_service_date == d), Decimal("0.00"))
            day_rfd = sum((r.amount for r in all_refunds if r.currency == "USD" and r.created_at.date() == d), Decimal("0.00"))
            series.append(
                {
                    "date": d.isoformat(),
                    "label": d.strftime("%b %d"),
                    "revenue": float(day_rev.quantize(Decimal("0.01"))),
                    "refunds": float(day_rfd.quantize(Decimal("0.01"))),
                }
            )

    # Upcoming departures load
    trip_cards = []
    for tr in trips[:8]:
        cells = (await db.execute(select(LegInventory).where(LegInventory.trip_id == tr.id))).scalars().all()
        sold_c = sum(1 for c in cells if c.state_code == "sold")
        sellable_c = sum(1 for c in cells if c.state_code != "blocked")
        load_pct = float((Decimal(sold_c) * Decimal(100) / Decimal(sellable_c)).quantize(Decimal("0.1"))) if sellable_c else 0.0
        trip_cards.append(
            {
                "id": str(tr.id),
                "service_code": tr.service_code,
                "service_date": tr.service_date.isoformat(),
                "status": tr.status,
                "occupied_legs": sold_c,
                "sellable_legs": sellable_c,
                "load_percent": load_pct,
            }
        )

    recent_bkgs = sorted(bkgs, key=lambda x: x.created_at, reverse=True)[:8]
    return {
        "operator": serialize_model(op),
        "cutoff_at": utc_now().isoformat(),
        "lag_seconds": 0,
        "kpis": {
            "gross_revenue_usd": str(gross_rev.quantize(Decimal("0.01"))),
            "gross_revenue_khr": str((gross_rev * op.exchange_rate_khr).quantize(Decimal("1"))),
            "refunds_usd": str(refund_sum.quantize(Decimal("0.01"))),
            "confirmed_bookings": len(confirmed),
            "issued_tickets": sum(1 for t in tickets if t.status in ("issued", "boarded")),
            "boarded_tickets": sum(1 for t in tickets if t.status == "boarded"),
            "published_trips": sum(1 for t in trips if t.status == "published"),
            "active_holds": len(active_holds),
            "open_reconciliation_cases": len(open_cases),
            "open_cash_shifts": len(open_shifts),
        },
        "series": series,
        "channel_mix": [
            {"channel": k.upper(), "amount": float(v.quantize(Decimal("0.01")))} for k, v in by_channel.items()
        ],
        "departures": trip_cards,
        "recent_bookings": [serialize_model(b) for b in recent_bkgs],
    }


@router.get("/reports/catalog")
async def get_reports_catalog(
    ctx: PrincipalContext = Depends(require_staff),
) -> dict[str, Any]:
    return {"items": [r for r in REPORT_CATALOG if can_run_report(ctx, r)]}


@router.post("/reports/execute")
async def execute_report_direct(
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    code = str(payload.get("report_code") or "RPT-01")
    cutoff = datetime.fromisoformat(payload["cutoff_at"].replace("Z", "+00:00")) if payload.get("cutoff_at") else None
    res = await execute_report(db, ctx, code, payload.get("filters") or {}, cutoff)
    if ctx.staff:
        rr = ReportRun(
            tenant_id=ctx.tenant_id,
            created_by=ctx.actor_ref,
            requested_by=ctx.staff.id,
            report_code=code,
            filters=payload.get("filters") or {},
            cutoff_at=cutoff or utc_now(),
            result_snapshot=res,
        )
        db.add(rr)
        await db.commit()
    return res


@router.get("/reports/export/{report_code}")
async def export_report_file(
    report_code: str,
    format: str = Query(default="xlsx", pattern="^(xlsx|pdf)$"),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    station_id: str | None = Query(default=None),
    cutoff_at: str | None = Query(default=None),
    ctx: PrincipalContext = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> Response:
    flt = {k: v for k, v in {"date_from": date_from, "date_to": date_to, "station_id": station_id}.items() if v}
    cutoff = datetime.fromisoformat(cutoff_at.replace("Z", "+00:00")) if cutoff_at else None
    res = await execute_report(db, ctx, report_code, flt, cutoff)
    if format == "pdf":
        data = export_report_pdf(res)
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{report_code}.pdf"'},
        )
    data = export_report_xlsx(res)
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{report_code}.xlsx"'},
    )


@router.get("/reports/journal")
async def get_double_entry_journal_trial_balance(
    ctx: PrincipalContext = Depends(require_permission("fin.journal_exports:V")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Double-Entry Journal Ledger & Live Trial Balance Equality Check (Appendix F, FR-118)."""
    rows = (
        await db.execute(
            select(JournalExport)
            .where(JournalExport.tenant_id == ctx.tenant_id)
            .order_by(JournalExport.created_at.desc())
        )
    ).scalars().all()
    total_dr = sum((r.debit for r in rows if r.currency == "USD"), Decimal("0.00"))
    total_cr = sum((r.credit for r in rows if r.currency == "USD"), Decimal("0.00"))
    by_acct: dict[str, dict[str, Any]] = {}
    for r in rows:
        g = by_acct.setdefault(
            r.account_code,
            {"account_code": r.account_code, "account_name": r.account_name or r.account_code, "debit": Decimal("0"), "credit": Decimal("0")},
        )
        g["debit"] += r.debit
        g["credit"] += r.credit

    return {
        "balanced": total_dr == total_cr,
        "total_debit_usd": str(total_dr.quantize(Decimal("0.01"))),
        "total_credit_usd": str(total_cr.quantize(Decimal("0.01"))),
        "trial_balance": [
            {
                "account_code": k,
                "account_name": v["account_name"],
                "debit": str(v["debit"].quantize(Decimal("0.01"))),
                "credit": str(v["credit"].quantize(Decimal("0.01"))),
                "net": str((v["debit"] - v["credit"]).quantize(Decimal("0.01"))),
            }
            for k, v in sorted(by_acct.items())
        ],
        "entries": [serialize_model(r) for r in rows],
    }


# --- Settings & 3-View RBAC Matrix Endpoints ---
@router.get("/settings/rbac")
async def get_rbac_matrix_config(
    ctx: PrincipalContext = Depends(require_permission("IAM", "view")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    matrix = {
        r["code"]: {
            m["code"]: dict(DEFAULT_RBAC_MATRIX.get(r["code"], {}).get(m["code"], {f: False for f in ACTION_FLAGS}))
            for m in MODULES
        }
        for r in ROLE_DEFINITIONS
    }
    rows = (
        await db.execute(select(RolePermission).where(RolePermission.tenant_id == ctx.tenant_id))
    ).scalars().all()
    for row in rows:
        if row.role_code in matrix and row.module_code in matrix[row.role_code] and isinstance(row.flags_json, dict):
            matrix[row.role_code][row.module_code].update({k: bool(v) for k, v in row.flags_json.items()})

    staff_counts_rows = (
        await db.execute(
            select(Staff.role_code, func.count(Staff.id))
            .where(Staff.tenant_id == ctx.tenant_id)
            .group_by(Staff.role_code)
        )
    ).all()
    staff_counts = {r: int(c) for r, c in staff_counts_rows}

    return {
        "roles": [{**r, "staff_count": staff_counts.get(r["code"], 0)} for r in ROLE_DEFINITIONS],
        "modules": MODULES,
        "flags": list(ACTION_FLAGS),
        "matrix": matrix,
    }


@router.put("/settings/rbac/{role_code}")
async def update_role_rbac_permissions(
    role_code: str,
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(require_permission("IAM", "manage", require_mfa=True)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rcode = role_code.strip().upper()
    mod_permissions: dict[str, dict[str, bool]] = payload.get("permissions") or {}
    if rcode not in {r["code"] for r in ROLE_DEFINITIONS}:
        raise not_found("ROLE_NOT_FOUND", f"Unknown role '{rcode}'")
    unknown = sorted(set(mod_permissions) - {m["code"] for m in MODULES})
    if unknown:
        raise unprocessable("INVALID_MODULE", f"Unknown module(s): {', '.join(unknown)}")
    if ctx.role_code != "SYS" and rcode in (ctx.role_code, "SYS"):
        raise forbidden("SEPARATION_OF_DUTIES_VIOLATION", "You cannot change your own role's permissions")
    for mod_code, flags in mod_permissions.items():
        clean_flags = {f: bool(flags.get(f, False)) for f in ACTION_FLAGS}
        existing = (
            await db.execute(
                select(RolePermission).where(
                    RolePermission.tenant_id == ctx.tenant_id,
                    RolePermission.role_code == rcode,
                    RolePermission.module_code == mod_code,
                )
            )
        ).scalar_one_or_none()
        if existing:
            existing.flags_json = clean_flags
            existing.row_version += 1
        else:
            db.add(
                RolePermission(
                    tenant_id=ctx.tenant_id,
                    created_by=ctx.actor_ref,
                    role_code=rcode,
                    module_code=mod_code,
                    flags_json=clean_flags,
                )
            )
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "RBAC_MATRIX_UPDATED", f"role:{rcode}", "Updated module permissions"
    )
    await db.commit()
    return {"status": "updated", "role_code": rcode}


@router.patch("/settings/profile")
async def update_operator_profile_settings(
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(require_permission("IAM", "update")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    op = (await db.execute(select(Operator).where(Operator.id == ctx.tenant_id))).scalar_one()
    if payload.get("sales_enabled") is not None and bool(payload["sales_enabled"]) != op.sales_enabled:
        assert_mfa(ctx)  # same control as POST /operators/{id}/suspend (FR-002, FR-004)
    try:
        bounds_ok = (
            Decimal(str(payload.get("exchange_rate_khr") or op.exchange_rate_khr)) > 0
            and 0 <= Decimal(str(payload.get("tax_rate_pct") or 0)) <= 100
            and 60 <= int(payload.get("hold_ttl_seconds") or op.hold_ttl_seconds) <= 3600
        )
    except (ArithmeticError, ValueError):
        bounds_ok = False
    if not bounds_ok:
        raise unprocessable(
            "INVALID_VALUE", "Exchange rate must be positive, tax 0 to 100 percent, and hold time 60 to 3600 seconds"
        )
    for field in (
        "display_name",
        "display_name_km",
        "default_zone",
        "sales_enabled",
        "base_currency",
        "secondary_currency",
        "phone",
        "email",
        "address",
        "hold_ttl_seconds",
    ):
        if field in payload and payload[field] is not None:
            setattr(op, field, payload[field])
    if "exchange_rate_khr" in payload and payload["exchange_rate_khr"] is not None:
        op.exchange_rate_khr = Decimal(str(payload["exchange_rate_khr"]))
    if "tax_rate_pct" in payload and payload["tax_rate_pct"] is not None:
        op.tax_rate_pct = Decimal(str(payload["tax_rate_pct"]))
    op.row_version += 1
    await record_audit_event(db, ctx.tenant_id, ctx.actor_ref, "OPERATOR_PROFILE_UPDATED", f"operator:{op.id}")
    await db.commit()
    return serialize_model(op)


# --- Attachments (Magic-Byte Validation & 15-min SigV4 Presigned URLs) ---
@router.post("/attachments", status_code=201)
async def upload_attachment(
    file: UploadFile = File(...),
    entity_type: str = Form(default="reconciliation_case"),
    entity_id: str = Form(default="general"),
    retention_hold: bool = Form(default=False),
    ctx: PrincipalContext = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """SEC-19, SEC-20: Validate binary magic bytes (.jpg, .png, .webp, .pdf) & store privately."""
    data = await file.read()
    ext, content_type = validate_upload_file(file.filename or "upload.bin", data)
    att_id = uuid.uuid4()
    obj_key = f"tenants/{ctx.tenant_id}/attachments/{att_id}{ext}"
    digest = await put_private_object(obj_key, data, content_type)
    att = Attachment(
        id=att_id,
        tenant_id=ctx.tenant_id,
        created_by=ctx.actor_ref,
        entity_type=entity_type,
        entity_id=entity_id,
        filename=file.filename or f"file{ext}",
        content_type=content_type,
        size_bytes=len(data),
        object_key=obj_key,
        sha256_digest=digest,
        retention_hold=retention_hold,
    )
    db.add(att)
    await db.commit()
    return serialize_model(att)


@router.get("/attachments/{id}/presigned")
async def get_attachment_presigned_url(
    id: uuid.UUID,
    ctx: PrincipalContext = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """SEC-19: Return 15-minute (900s) AWS SigV4 presigned URL."""
    att = (
        await db.execute(select(Attachment).where(Attachment.id == id, Attachment.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not att:
        raise not_found("ATTACHMENT_NOT_FOUND", "Attachment not found")
    url = generate_presigned_s3_url(att.object_key, expires_seconds=900)
    return {
        "attachment_id": str(att.id),
        "filename": att.filename,
        "presigned_url": url,
        "expires_seconds": 900,
    }


@router.get("/attachments/{id}/download")
async def download_attachment_direct(
    id: uuid.UUID,
    ctx: PrincipalContext = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> Response:
    att = (
        await db.execute(select(Attachment).where(Attachment.id == id, Attachment.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not att:
        raise not_found("ATTACHMENT_NOT_FOUND", "Attachment not found")
    data = await get_private_object(att.object_key)
    if data is None:
        raise not_found("OBJECT_MISSING", "Stored file payload not found")
    return Response(
        content=data,
        media_type=att.content_type,
        headers={"Content-Disposition": f'attachment; filename="{att.filename}"'},
    )


@router.delete("/attachments/{id}")
async def delete_attachment(
    id: uuid.UUID,
    ctx: PrincipalContext = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """SEC-20: Retention hold prevents destruction of disputed payment/boarding evidence."""
    att = (
        await db.execute(select(Attachment).where(Attachment.id == id, Attachment.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not att:
        raise not_found("ATTACHMENT_NOT_FOUND", "Attachment not found")
    if att.retention_hold:
        raise conflict("RETENTION_HOLD_ACTIVE", "Evidence under retention hold cannot be deleted")
    if att.created_by != ctx.actor_ref and not has_flag(ctx, "IAM", "manage"):
        raise forbidden("PERMISSION_DENIED", "Only the uploader or an administrator can delete a file")
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "ATTACHMENT_DELETED", f"attachment:{att.id}", None, {"filename": att.filename}
    )
    await db.delete(att)
    await db.commit()
    return {"deleted": True}


# --- Header Notifications ---
def _addressed_to(ctx: PrincipalContext):
    return or_(
        Notification.recipient_staff_id.is_(None),
        Notification.recipient_staff_id == (ctx.staff.id if ctx.staff else None),
    )


@router.get("/notifications")
async def list_notifications(
    ctx: PrincipalContext = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(Notification)
            .where(Notification.tenant_id == ctx.tenant_id, _addressed_to(ctx))
            .order_by(Notification.created_at.desc())
            .limit(25)
        )
    ).scalars().all()
    unread = sum(1 for r in rows if not r.is_read)
    return {"unread_count": unread, "items": [serialize_model(r) for r in rows]}


@router.post("/notifications/mark-all-read")
async def mark_all_notifications_read(
    ctx: PrincipalContext = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(Notification).where(
                Notification.tenant_id == ctx.tenant_id, Notification.is_read.is_(False), _addressed_to(ctx)
            )
        )
    ).scalars().all()
    for r in rows:
        r.is_read = True
    await db.commit()
    return {"marked_read": len(rows)}


# --- System Health & Tenant-Scoped Backup Export (NFR-37, SEC-30) ---
@router.get("/system/health")
async def get_system_health(
    ctx: PrincipalContext = Depends(require_permission("IAM", "view")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    minio_info = await check_minio_health()
    redis_info = await check_redis_health()
    gateways_info = check_gateways_health()
    db_rls_enforced = False
    db_role = "sqlite"
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        row = (
            await db.execute(
                text("SELECT current_user, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
            )
        ).first()
        if row:
            db_role = str(row[0])
            db_rls_enforced = not bool(row[1]) and not bool(row[2])
    backup_dir = Path(settings.PG_BACKUP_DIR)
    backups = sorted(backup_dir.glob("*.dump.gz")) if backup_dir.exists() else []
    pg_backup_info = {
        "status": "healthy" if backups else "standby",
        "directory": str(backup_dir),
        "archive_count": len(backups),
        "latest_archive": backups[-1].name if backups else None,
    }
    seqs = (
        await db.execute(select(DocumentSequence).where(DocumentSequence.tenant_id == ctx.tenant_id))
    ).scalars().all()

    counts = {}
    for label, model in [
        ("operators", Operator),
        ("staff", Staff),
        ("stations", Station),
        ("routes", Route),
        ("vehicles", Vehicle),
        ("trips", Trip),
        ("bookings", Booking),
        ("tickets", Ticket),
        ("shifts", Shift),
        ("audit_events", AuditEvent),
    ]:
        cnt = (
            await db.execute(select(func.count(model.id)).where(model.tenant_id == ctx.tenant_id))
        ).scalar() or 0
        counts[label] = int(cnt)

    return {
        "status": "healthy",
        "version": settings.APP_VERSION,
        "timestamp": utc_now().isoformat(),
        "total_tables": len(Base.metadata.tables),
        "row_counts": counts,
        "sequences": [serialize_model(s) for s in seqs],
        "integrations": {
            "MINIO": minio_info,
            "REDIS": redis_info,
            "PG_BACKUP": pg_backup_info,
            "POSTGRES_RLS": {
                "status": "enforced" if db_rls_enforced else "app_scoped",
                "role": db_role,
                "enforced_at_db": db_rls_enforced,
            },
            "GATEWAYS": gateways_info,
            "PSP_WEBHOOK": {
                "status": "live_gateway" if settings.PSP_GATEWAY_URL.strip() else "configured_sandbox",
                "merchant": settings.PSP_MERCHANT,
            },
            "MESSAGING_OUTBOX": {
                "status": "healthy",
                "email_mode": "smtp_live" if settings.SMTP_HOST.strip() else "simulated_outbox",
                "sms_mode": "sms_webhook_live" if settings.SMS_WEBHOOK_URL.strip() else "simulated_outbox",
                "telegram_mode": "telegram_live" if is_telegram_configured() else "simulated_outbox",
                "facebook_mode": "facebook_live" if is_facebook_configured() else "simulated_outbox",
            },
        },
    }


@router.get("/settings/telegram")
async def get_telegram_settings(
    ctx: PrincipalContext = Depends(require_permission("IAM", "view")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return Telegram group bot alert configuration, active categories, and recent Telegram outbox deliveries."""
    recent = (
        await db.execute(
            select(Message)
            .where(Message.tenant_id == ctx.tenant_id, Message.channel == "telegram")
            .order_by(Message.created_at.desc())
            .limit(15)
        )
    ).scalars().all()
    configured = is_telegram_configured()
    return {
        "configured": configured,
        "mode": "telegram_live" if configured else "simulated_outbox",
        "chat_id": settings.TELEGRAM_CHAT_ID.strip() or None,
        "thread_id": settings.TELEGRAM_THREAD_ID.strip() or None,
        "enabled_events": enabled_telegram_categories(),
        "all_events": list(ALL_TELEGRAM_CATEGORIES),
        "recent_messages": [serialize_model(m) for m in recent],
    }


@router.post("/settings/telegram/test")
async def send_telegram_test(
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("IAM", "manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Send a test activity alert to the configured Telegram group and record the delivery outcome in the outbox."""
    from html import escape
    from app.services.messaging_service import delivery_outcome

    custom_text = str(payload.get("message") or "").strip()
    chat_override = str(payload.get("chat_id") or "").strip() or None
    thread_override = str(payload.get("thread_id") or "").strip() or None
    target_chat = chat_override or settings.TELEGRAM_CHAT_ID.strip() or "telegram:simulated"

    body = (
        f"✅ <b>OBRS · Telegram Group Test</b>\n"
        f"<b>Triggered by:</b> <code>{escape(ctx.actor_ref)}</code>\n"
        f"<b>Note:</b> {escape(custom_text or 'Operational activity and log alerts are connected.')}"
    )
    result = await send_telegram_message(text=body, chat_id=chat_override, thread_id=thread_override)
    state = delivery_outcome(result)

    msg = Message(
        tenant_id=ctx.tenant_id,
        created_by=ctx.actor_ref,
        purpose_code="TELEGRAM_TEST",
        channel="telegram",
        operation_key=f"tg:test:{uuid.uuid4().hex[:12]}",
        delivery_state=state,
        recipient=target_chat,
        body_preview=body,
    )
    db.add(msg)
    await db.commit()
    return {
        "delivered": bool(result.get("delivered")),
        "mode": result.get("mode"),
        "delivery_state": state,
        "error": result.get("error"),
        "message_id": str(msg.id),
    }


@router.get("/webhooks/facebook", response_class=PlainTextResponse)
async def verify_facebook_webhook(
    hub_mode: str = Query(default="", alias="hub.mode"),
    hub_verify_token: str = Query(default="", alias="hub.verify_token"),
    hub_challenge: str = Query(default="", alias="hub.challenge"),
) -> PlainTextResponse:
    """Meta Webhook Verification Handshake (GET /api/v1/webhooks/facebook)."""
    expected = settings.FACEBOOK_VERIFY_TOKEN.strip()
    if hub_mode == "subscribe" and expected and hub_verify_token == expected:
        return PlainTextResponse(content=hub_challenge, status_code=200)
    raise forbidden("FACEBOOK_VERIFY_FAILED", "Invalid Facebook webhook verification token")


@router.post("/webhooks/facebook")
async def ingest_facebook_webhook(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None, alias="X-Hub-Signature-256"),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Receive HMAC-SHA256 signed Facebook Messenger webhook events and reply automatically."""
    raw_body = await request.body()
    if not verify_facebook_signature(raw_body, x_hub_signature_256):
        raise forbidden("INVALID_FACEBOOK_SIGNATURE", "Invalid or missing X-Hub-Signature-256 header")

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception:
        raise unprocessable("INVALID_JSON", "Webhook body must be valid JSON")

    op = (
        await db.execute(select(Operator).where(Operator.operator_code == "PP01").limit(1))
    ).scalar_one_or_none() or (await db.execute(select(Operator).limit(1))).scalar_one_or_none()
    if not op:
        return {"status": "ignored", "processed": 0}

    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        await db.execute(text("SELECT set_config('app.current_tenant_id', :tid, true)"), {"tid": str(op.id)})

    processed = 0
    results: list[dict[str, Any]] = []
    for entry in payload.get("entry") or []:
        for event in entry.get("messaging") or []:
            sender_id = str((event.get("sender") or {}).get("id") or "").strip()
            msg_obj = event.get("message") or {}
            if not sender_id or msg_obj.get("is_echo"):
                continue
            msg_text = str(msg_obj.get("text") or "").strip()
            if not msg_text:
                continue
            mid = str(msg_obj.get("mid") or "").strip() or None
            res = await process_inbound_messenger_event(db, op.id, sender_id, msg_text, mid=mid)
            results.append(res)
            if not res.get("duplicate"):
                processed += 1

    await db.commit()
    return {"status": "ok", "processed": processed, "results": results}


@router.get("/settings/facebook")
async def get_facebook_settings(
    ctx: PrincipalContext = Depends(require_permission("IAM", "view")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return Facebook Messenger webhook configuration status and recent Messenger outbox deliveries."""
    recent = (
        await db.execute(
            select(Message)
            .where(Message.tenant_id == ctx.tenant_id, Message.channel == "messenger")
            .order_by(Message.created_at.desc())
            .limit(15)
        )
    ).scalars().all()
    configured = is_facebook_configured()
    return {
        "configured": configured,
        "mode": "facebook_live" if configured else "simulated_outbox",
        "webhook_path": f"{settings.API_V1_STR}/webhooks/facebook",
        "graph_version": settings.FACEBOOK_GRAPH_VERSION.strip() or "v21.0",
        "has_app_secret": bool(settings.FACEBOOK_APP_SECRET.strip()),
        "has_verify_token": bool(settings.FACEBOOK_VERIFY_TOKEN.strip()),
        "has_page_token": bool(settings.FACEBOOK_PAGE_ACCESS_TOKEN.strip()),
        "recent_messages": [serialize_model(m) for m in recent],
    }


@router.post("/settings/facebook/test")
async def test_facebook_webhook_flow(
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("IAM", "manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Simulate an inbound Messenger customer inquiry or send a direct test message to a PSID."""
    psid = str(payload.get("recipient_psid") or "").strip() or "fb:simulated:admin-test"
    inbound_text = str(payload.get("message") or "").strip() or "routes"
    res = await process_inbound_messenger_event(db, ctx.tenant_id, psid, inbound_text)
    await db.commit()
    return res


@router.get("/system/backup/export")
async def export_tenant_backup(
    ctx: PrincipalContext = Depends(require_permission("IAM", "manage", require_mfa=True)),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """SEC-30: Authorized tenant-isolated compressed JSON snapshot export."""
    snapshot: dict[str, Any] = {
        "exported_at": utc_now().isoformat(),
        "tenant_id": str(ctx.tenant_id),
        "exported_by": ctx.actor_ref,
        "tables": {},
    }
    for model in (Operator, Station, Route, StopCall, Vehicle, Trip, Booking, Ticket, Shift):
        rows = (await db.execute(select(model).where(model.tenant_id == ctx.tenant_id))).scalars().all()
        snapshot["tables"][model.__tablename__] = [serialize_model(r) for r in rows]

    gz_bytes = gzip.compress(json.dumps(snapshot, indent=2).encode("utf-8"))
    ts = utc_now().strftime("%Y%m%d_%H%M%S")
    return Response(
        content=gz_bytes,
        media_type="application/gzip",
        headers={"Content-Disposition": f'attachment; filename="obrs_tenant_{ts}.json.gz"'},
    )


@router.get("/system/backups")
async def list_full_backups(
    ctx: PrincipalContext = Depends(require_permission("IAM", "view")),
) -> dict[str, Any]:
    """List full PostgreSQL .dump.gz backup archives in PG_BACKUP_DIR."""
    backup_dir = Path(settings.PG_BACKUP_DIR)
    items = []
    if backup_dir.exists():
        for f in sorted(backup_dir.glob("*.dump.gz"), key=lambda p: p.stat().st_mtime, reverse=True):
            st = f.stat()
            items.append(
                {
                    "filename": f.name,
                    "size_bytes": st.st_size,
                    "modified_at": datetime.fromtimestamp(st.st_mtime).isoformat() + "Z",
                }
            )
    return {"directory": str(backup_dir), "items": items}


@router.post("/system/backups/run")
async def run_full_backup_now(
    ctx: PrincipalContext = Depends(require_permission("IAM", "manage", require_mfa=True)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Trigger an on-demand full PostgreSQL pg_dump (.dump.gz) archive (MFA required)."""
    import asyncio
    import shutil
    from urllib.parse import urlparse

    backup_dir = Path(settings.PG_BACKUP_DIR)
    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = utc_now().strftime("%Y%m%d_%H%M%S")
    filename = f"manual_{ts}.dump.gz"
    target_path = backup_dir / filename

    bind = db.get_bind()
    used_pg_dump = False
    if bind is not None and bind.dialect.name == "postgresql" and shutil.which("pg_dump"):
        dsn = settings.MIGRATION_DATABASE_URL.strip() or settings.DATABASE_URL.strip()
        parsed = urlparse(dsn.replace("+asyncpg", ""))
        env = {
            "PGHOST": parsed.hostname or "postgres",
            "PGPORT": str(parsed.port or 5432),
            "PGUSER": parsed.username or "obrs",
            "PGPASSWORD": parsed.password or "",
            "PGDATABASE": (parsed.path or "/obrs").lstrip("/"),
        }
        proc = await asyncio.create_subprocess_exec(
            "pg_dump",
            "-Fc",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            raise unprocessable("BACKUP_FAILED", f"pg_dump failed: {stderr.decode('utf-8', errors='replace')[:240]}")
        target_path.write_bytes(gzip.compress(stdout))
        used_pg_dump = True
    else:
        # Test / SQLite fallback: write compressed tenant snapshot into .dump.gz archive
        snapshot = {"exported_at": utc_now().isoformat(), "tenant_id": str(ctx.tenant_id), "mode": "fallback_snapshot"}
        target_path.write_bytes(gzip.compress(json.dumps(snapshot).encode("utf-8")))

    size_bytes = target_path.stat().st_size
    await record_audit_event(
        db,
        ctx.tenant_id,
        ctx.actor_ref,
        "BACKUP_CREATED",
        f"backup:{filename}",
        "On-demand full database backup",
        {"filename": filename, "size_bytes": size_bytes, "engine": "pg_dump" if used_pg_dump else "snapshot"},
    )
    await db.commit()
    return {"filename": filename, "size_bytes": size_bytes, "engine": "pg_dump" if used_pg_dump else "snapshot"}


@router.get("/system/backups/{filename}/download")
async def download_full_backup(
    filename: str,
    ctx: PrincipalContext = Depends(require_permission("IAM", "manage", require_mfa=True)),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Download a specific .dump.gz archive from PG_BACKUP_DIR (MFA required, path-traversal safe)."""
    import re

    if not re.match(r"^[A-Za-z0-9_.-]+\.dump\.gz$", filename) or ".." in filename:
        raise unprocessable("INVALID_FILENAME", "Invalid backup archive filename")
    target = Path(settings.PG_BACKUP_DIR) / filename
    if not target.exists() or not target.is_file():
        raise not_found("BACKUP_NOT_FOUND", "Backup archive not found")

    await record_audit_event(
        db,
        ctx.tenant_id,
        ctx.actor_ref,
        "BACKUP_DOWNLOADED",
        f"backup:{filename}",
        "Full backup archive downloaded",
        {"filename": filename, "size_bytes": target.stat().st_size},
    )
    await db.commit()
    return Response(
        content=target.read_bytes(),
        media_type="application/gzip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/devices/push-token")
async def register_push_token(
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Register or enable mobile push notifications (FCM/APNs token) for the signed-in passenger account."""
    if not ctx.passenger:
        raise forbidden("PASSENGER_REQUIRED", "Push preferences belong to a signed-in passenger account")
    enabled = bool(payload.get("enabled", True))
    token = str(payload.get("token") or "").strip()[:255]
    platform = str(payload.get("platform") or "mobile").strip().lower()[:20]

    pref = (
        await db.execute(
            select(Preference).where(
                Preference.tenant_id == ctx.tenant_id,
                Preference.account_id == ctx.passenger.id,
                Preference.purpose == "push_notifications",
            )
        )
    ).scalar_one_or_none()
    now = utc_now()
    channel_val = f"push:{platform}:{token}" if token else "push"
    if pref:
        pref.allowed = enabled
        pref.channel = channel_val
        pref.changed_at = now
        pref.row_version += 1
    else:
        pref = Preference(
            tenant_id=ctx.tenant_id,
            created_by=ctx.actor_ref,
            account_id=ctx.passenger.id,
            purpose="push_notifications",
            channel=channel_val,
            allowed=enabled,
            changed_at=now,
        )
        db.add(pref)
    await db.commit()
    return {"enabled": pref.allowed, "platform": platform, "registered": bool(token)}


@router.delete("/devices/push-token")
async def unregister_push_token(
    ctx: PrincipalContext = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Disable mobile push notifications for the signed-in passenger account."""
    if not ctx.passenger:
        return {"enabled": False}
    pref = (
        await db.execute(
            select(Preference).where(
                Preference.tenant_id == ctx.tenant_id,
                Preference.account_id == ctx.passenger.id,
                Preference.purpose == "push_notifications",
            )
        )
    ).scalar_one_or_none()
    if pref:
        pref.allowed = False
        pref.changed_at = utc_now()
        pref.row_version += 1
        await db.commit()
    return {"enabled": False}
