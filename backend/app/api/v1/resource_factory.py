"""Uniform SRS Section 15 CRUD + History Router Factory across all 60 Resources with Domain Validation Hooks."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
import uuid

from fastapi import APIRouter, Body, Depends, Query, Request
from sqlalchemy import Date, DateTime, Integer, Numeric, Boolean, asc, desc, func, or_, select, Text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import GUID, get_db
from app.core.deps import PrincipalContext, require_permission, verify_station_scope
from app.core.exceptions import conflict, not_found, unprocessable
from app.core.ownership import assert_hold_access, is_staff, owner_clause
from app.core.security import ensure_utc, hash_password, sha256_hex, utc_now
from app.models import (
    Account,
    Artifact,
    Assignment,
    AuditEvent,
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
    ImportBatch,
    Incident,
    InventoryEvent,
    JournalExport,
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
    ReportRun,
    Restriction,
    Route,
    Scan,
    Seat,
    Session,
    Settlement,
    Shift,
    Staff,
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
    next_document_number,
    record_audit_event,
    serialize_model,
)
from app.api.v1.changes_boarding_ops import generate_stop_manifest
from app.api.v1.finance_audit_system import close_cash_shift, open_cash_shift
from app.services.change_service import exchange_terms
from app.services.domain_service import create_pending_booking, issue_ticket_for_item, resolve_call_ordinals
from app.services.report_service import assert_report_access
from app.services.write_guard import (
    COMPUTED,
    assert_definition_unlocked,
    assert_passenger_write,
    assert_tenant_references,
    assert_writable,
    changed_columns,
)

# Exact 60 SRS resource specs: (url_slug, perm_resource, Model, actions_str, doc_prefix_or_none, default_status_or_none)
SRS_RESOURCE_SPECS: list[tuple[str, str, Any, str, str | None, str | None]] = [
    ("operators", "iam.operators", Operator, "VCU", None, None),
    ("staff", "iam.staff", Staff, "VCUH", None, None),
    ("assignments", "iam.assignments", Assignment, "VCUH", None, None),
    ("sessions", "iam.sessions", Session, "V", None, None),
    ("stations", "net.stations", Station, "VCUH", None, None),
    ("routes", "net.routes", Route, "VCUH", None, None),
    ("stop-calls", "net.stop_calls", StopCall, "VCUH", None, None),
    ("distances", "net.distances", Distance, "VCUH", None, None),
    ("layouts", "flt.layouts", Layout, "VCUH", None, None),
    ("seats", "flt.seats", Seat, "VCUH", None, None),
    ("vehicles", "flt.vehicles", Vehicle, "VCUH", None, None),
    ("restrictions", "flt.restrictions", Restriction, "VCUH", None, None),
    ("calendars", "sch.calendars", Calendar, "VCUH", None, None),
    ("exceptions", "sch.exceptions", CalendarException, "VCUH", None, None),
    ("trips", "sch.trips", Trip, "VCUH", "TRP", "draft"),
    ("trip-calls", "sch.trip_calls", TripCall, "VCUH", None, None),
    ("fare-rules", "far.fare_rules", FareRule, "VCUH", None, None),
    ("promotions", "far.promotions", Promotion, "VCUH", None, None),
    ("fee-rules", "far.fee_rules", FeeRule, "VCUH", None, None),
    ("quotes", "far.quotes", Quote, "VH", None, None),
    ("leg-inventory", "inv.leg_inventory", LegInventory, "V", None, None),
    ("holds", "inv.holds", Hold, "VH", "HLD", "active"),
    ("hold-items", "inv.hold_items", HoldItem, "V", None, None),
    ("inventory-events", "inv.inventory_events", InventoryEvent, "V", None, None),
    ("accounts", "cus.accounts", Account, "VCUH", None, None),
    ("travelers", "cus.travelers", Traveler, "VCUH", None, None),
    ("contacts", "cus.contacts", Contact, "VCUH", None, None),
    ("preferences", "cus.preferences", Preference, "VCUH", None, None),
    ("bookings", "bkg.bookings", Booking, "VCUH", "BKG", "pending"),
    ("booking-items", "bkg.booking_items", BookingItem, "V", None, None),
    ("counter-sales", "bkg.counter_sales", CounterSale, "VH", None, None),
    ("booking-events", "bkg.booking_events", BookingEvent, "V", None, None),
    ("payment-intents", "pay.payment_intents", PaymentIntent, "VH", "PAY", "pending"),
    ("provider-events", "pay.provider_events", ProviderEvent, "V", None, None),
    ("settlements", "pay.settlements", Settlement, "V", None, None),
    ("reconciliation-cases", "pay.reconciliation_cases", ReconciliationCase, "VCUH", "REC", "open"),
    ("tickets", "tkt.tickets", Ticket, "VCUH", "TKT", "issued"),
    ("ticket-tokens", "tkt.ticket_tokens", TicketToken, "V", None, None),
    ("artifacts", "tkt.artifacts", Artifact, "V", None, None),
    ("delivery-attempts", "tkt.delivery_attempts", DeliveryAttempt, "V", None, None),
    ("policies", "chg.policies", Policy, "VCUH", None, None),
    ("cancellations", "chg.cancellations", Cancellation, "VCUH", None, None),
    ("exchanges", "chg.exchanges", Exchange, "VCUH", "EXC", "proposed"),
    ("refunds", "chg.refunds", Refund, "VH", "RFD", "requested"),
    ("manifests", "brd.manifests", Manifest, "VCUH", None, None),
    ("device-assignments", "brd.device_assignments", DeviceAssignment, "VCUH", None, None),
    ("scans", "brd.scans", Scan, "V", None, None),
    ("boarding-events", "brd.boarding_events", BoardingEvent, "VCH", None, None),
    ("incidents", "ops.incidents", Incident, "VCUH", "INC", "open"),
    ("swaps", "ops.swaps", Swap, "VCUH", "SWP", "draft"),
    ("reaccommodations", "ops.reaccommodations", Reaccommodation, "VCUH", None, None),
    ("notices", "ops.notices", Notice, "VCUH", None, None),
    ("shifts", "fin.shifts", Shift, "VCUH", "SHF", "open"),
    ("cash-movements", "fin.cash_movements", CashMovement, "V", None, None),
    ("closings", "fin.closings", Closing, "VCUH", None, None),
    ("journal-exports", "fin.journal_exports", JournalExport, "V", None, None),
    ("audit-events", "aud.audit_events", AuditEvent, "V", None, None),
    ("report-runs", "aud.report_runs", ReportRun, "VCUH", None, None),
    ("messages", "aud.messages", Message, "V", None, None),
    ("imports", "aud.imports", ImportBatch, "VCUH", "IMP", "staged"),
]


def _coerce_column_value(col, val: Any) -> Any:
    try:
        return _convert_column_value(col, val)
    except (ValueError, TypeError, ArithmeticError):
        raise unprocessable("INVALID_VALUE", f"'{col.name}' has an invalid value")


def _convert_column_value(col, val: Any) -> Any:
    if val is None:
        return None
    col_type = col.type
    if isinstance(col_type, GUID):
        return val if isinstance(val, uuid.UUID) else uuid.UUID(str(val))
    if isinstance(col_type, Numeric):
        return Decimal(str(val))
    if isinstance(col_type, Integer):
        return int(val)
    if isinstance(col_type, Boolean):
        if isinstance(val, str):
            return val.lower() in ("true", "1", "yes")
        return bool(val)
    if isinstance(col_type, DateTime):
        if isinstance(val, datetime):
            return ensure_utc(val)
        return ensure_utc(datetime.fromisoformat(str(val).replace("Z", "+00:00")))
    if isinstance(col_type, Date):
        if isinstance(val, date) and not isinstance(val, datetime):
            return val
        return date.fromisoformat(str(val)[:10])
    return val


async def _validate_domain_rules_on_write(
    db: AsyncSession,
    ctx: PrincipalContext,
    slug: str,
    payload: dict[str, Any],
    existing: Any | None = None,
) -> None:
    tid = ctx.tenant_id

    if slug == "distances":
        dkm = Decimal(str(payload.get("distance_km", existing.distance_km if existing else "0")))
        if dkm <= Decimal("0"):
            raise unprocessable("NONPOSITIVE_DISTANCE", "Leg distance_km must be > 0")

    elif slug == "stop-calls" and existing is None:
        st_id = uuid.UUID(str(payload["station_id"]))
        st = (
            await db.execute(select(Station).where(Station.id == st_id, Station.tenant_id == tid))
        ).scalar_one_or_none()
        if not st:
            raise unprocessable("INVALID_STATION", "Station not found in operator tenant")
        if st.retired:
            raise conflict("STATION_RETIRED", "Retired stations cannot be added to new routes")

    elif slug == "vehicles":
        lay_id = uuid.UUID(str(payload.get("layout_id") or (existing.layout_id if existing else "")))
        cap = int(payload.get("capacity") if payload.get("capacity") is not None else (existing.capacity if existing else 0))
        if cap <= 0:
            raise unprocessable("INVALID_CAPACITY", "Vehicle capacity must be positive")
        sellable_cnt = (
            await db.execute(
                select(func.count(Seat.id)).where(Seat.layout_id == lay_id, Seat.sellable.is_(True))
            )
        ).scalar() or 0
        if sellable_cnt > 0 and cap < int(sellable_cnt):
            raise conflict(
                "CAPACITY_MISMATCH",
                f"Vehicle capacity ({cap}) is below layout sellable seats ({sellable_cnt}) (FR-021)",
            )

    elif slug == "calendars":
        vf_raw = payload.get("valid_from", existing.valid_from if existing else None)
        vt_raw = payload.get("valid_to", existing.valid_to if existing else None)
        if vf_raw and vt_raw:
            vf = vf_raw if isinstance(vf_raw, date) else date.fromisoformat(str(vf_raw)[:10])
            vt = vt_raw if isinstance(vt_raw, date) else date.fromisoformat(str(vt_raw)[:10])
            if vt < vf:
                raise unprocessable("INVALID_DATE_RANGE", "Calendar valid_to cannot be before valid_from")

    elif slug == "trip-calls":
        arr_raw = payload.get("arrival_at", existing.arrival_at if existing else None)
        dep_raw = payload.get("departure_at", existing.departure_at if existing else None)
        if arr_raw and dep_raw:
            arr = arr_raw if isinstance(arr_raw, datetime) else datetime.fromisoformat(str(arr_raw).replace("Z", "+00:00"))
            dep = dep_raw if isinstance(dep_raw, datetime) else datetime.fromisoformat(str(dep_raw).replace("Z", "+00:00"))
            if ensure_utc(dep) < ensure_utc(arr):
                raise unprocessable(
                    "INVALID_STOP_TIMING",
                    "Stop departure cannot be earlier than its arrival (FR-032)",
                )

    elif slug == "trips":
        veh_id_raw = payload.get("vehicle_id", existing.vehicle_id if existing else None)
        if veh_id_raw:
            veh_id = uuid.UUID(str(veh_id_raw))
            veh = (
                await db.execute(select(Vehicle).where(Vehicle.id == veh_id, Vehicle.tenant_id == tid))
            ).scalar_one_or_none()
            if not veh or not veh.available:
                raise conflict("VEHICLE_UNAVAILABLE", "Unavailable vehicles cannot be newly assigned")

    elif slug == "fare-rules" and existing is None:
        # FR-036: Reject competing equally specific rules with identical priority and valid_from
        rt_id = uuid.UUID(str(payload["route_id"]))
        sc_id = uuid.UUID(str(payload["start_call_id"]))
        ec_id = uuid.UUID(str(payload["end_call_id"]))
        s_cls = str(payload.get("seat_class") or "STANDARD")
        curr = str(payload.get("currency") or "USD")
        vf = date.fromisoformat(str(payload["valid_from"])[:10])
        prio = int(payload.get("priority", 10))
        dup = (
            await db.execute(
                select(FareRule.id).where(
                    FareRule.tenant_id == tid,
                    FareRule.route_id == rt_id,
                    FareRule.start_call_id == sc_id,
                    FareRule.end_call_id == ec_id,
                    FareRule.seat_class == s_cls,
                    FareRule.currency == curr,
                    FareRule.valid_from == vf,
                    FareRule.priority == prio,
                )
            )
        ).scalar_one_or_none()
        if dup:
            raise conflict(
                "AMBIGUOUS_FARE_RULE",
                "Equally specific competing fare rule with identical priority already exists (FR-036)",
            )

    elif slug == "shifts" and existing is None:
        st_id = uuid.UUID(str(payload["station_id"]))
        verify_station_scope(ctx, st_id)
        till = str(payload.get("till_code") or "TILL-01").strip().upper()
        curr = str(payload.get("currency") or "USD").strip().upper()
        overlap = (
            await db.execute(
                select(Shift.id).where(
                    Shift.tenant_id == tid,
                    Shift.station_id == st_id,
                    Shift.till_code == till,
                    Shift.currency == curr,
                    Shift.status == "open",
                )
            )
        ).scalar_one_or_none()
        if overlap:
            raise conflict("SHIFT_ALREADY_OPEN", "Overlapping open till shift in same currency is prohibited")


async def _validate_write(
    db: AsyncSession, ctx: PrincipalContext, slug: str, payload: dict[str, Any], existing: Any | None = None
) -> None:
    try:
        await _validate_domain_rules_on_write(db, ctx, slug, payload, existing)
    except KeyError as exc:
        raise unprocessable("FIELD_REQUIRED", f"{exc.args[0]} is required")
    except (ValueError, TypeError, ArithmeticError):
        raise unprocessable("INVALID_VALUE", f"One or more {slug} values are invalid")


async def _computed_create_values(
    db: AsyncSession, ctx: PrincipalContext, slug: str, values: dict[str, Any]
) -> dict[str, Any]:
    """Values the server decides on create, whatever the form sent."""
    if slug == "routes":
        return {"active": False}
    if slug == "boarding-events" and ctx.staff:
        return {"actor_id": ctx.staff.id}
    if slug == "cancellations" and values.get("item_id"):
        item = (await db.execute(select(BookingItem).where(BookingItem.id == values["item_id"]))).scalar_one()
        pol = (await db.execute(select(Policy).where(Policy.id == item.policy_id))).scalar_one()
        return {"policy_id": pol.id, "penalty": min(pol.penalty, item.fare)}
    if slug == "exchanges" and values.get("old_item_id") and values.get("new_hold_id"):
        item = (await db.execute(select(BookingItem).where(BookingItem.id == values["old_item_id"]))).scalar_one()
        hold = (await db.execute(select(Hold).where(Hold.id == values["new_hold_id"]))).scalar_one()
        return {"fare_delta": (await exchange_terms(db, item, hold)).delta}
    return {}


async def _verified_contact_values(db: AsyncSession, ctx: PrincipalContext) -> set[str]:
    """Contacts this caller has proved they control: their verified account or their guest OTP session."""
    proved: set[str] = set()
    if ctx.passenger and ctx.passenger.verified_at:
        phone = ctx.passenger.phone if ctx.passenger.phone_verified_at else None
        proved |= {v.strip().lower() for v in (ctx.passenger.email, phone) if v}
    if ctx.principal_type == "guest" and ctx.session_id:
        # /auth/challenge records the contact that answered the one-time code in the session scope
        scope = (
            await db.execute(select(Session.scope_code).where(Session.id == ctx.session_id))
        ).scalar_one_or_none() or ""
        if scope.startswith("guest:checkout:"):
            proved.add(scope.removeprefix("guest:checkout:").strip().lower())
    return proved


async def _issue_ticket_for_request(db: AsyncSession, ctx: PrincipalContext, payload: dict[str, Any]) -> Ticket:
    """POST /tickets issues through the same single-entitlement path as every other ticket (FR-077)."""
    item = (
        await db.execute(
            select(BookingItem)
            .where(BookingItem.id == _as_uuid(payload, "item_id"), BookingItem.tenant_id == ctx.tenant_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if not item:
        raise not_found("BOOKING_ITEM_NOT_FOUND", "Booking item not found")
    bkg = (await db.execute(select(Booking).where(Booking.id == item.booking_id))).scalar_one()
    if bkg.status != "confirmed" or item.item_state != "active":
        raise conflict("INVALID_STATE", "Tickets are issued only for active items on a confirmed booking")
    tickets = (await db.execute(select(Ticket).where(Ticket.item_id == item.id))).scalars().all()
    live = next((t for t in tickets if t.status in ("issued", "boarded")), None)
    if live:
        return live
    return await issue_ticket_for_item(
        db, ctx.tenant_id, ctx.actor_ref, bkg, item, revision=max((t.revision for t in tickets), default=0) + 1
    )


def _as_uuid(payload: dict[str, Any], name: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(payload[name]))
    except KeyError:
        raise unprocessable("FIELD_REQUIRED", f"{name} is required")
    except ValueError:
        raise unprocessable("INVALID_VALUE", f"'{name}' is not a valid identifier")


async def _apply_post_create_effects(
    db: AsyncSession, ctx: PrincipalContext, slug: str, obj: Any
) -> dict[str, Any] | None:
    if slug == "restrictions":
        # FR-023 & FR-024: Block specific seat over stated leg range; create reaccommodation if sold!
        tr = (await db.execute(select(Trip).where(Trip.id == obj.trip_id))).scalar_one()
        _, _, r_legs = await resolve_call_ordinals(db, tr.route_id, obj.from_call_id, obj.to_call_id)
        cells = (
            await db.execute(
                select(LegInventory)
                .where(
                    LegInventory.trip_id == tr.id,
                    LegInventory.seat_id == obj.seat_id,
                    LegInventory.leg_no.in_(r_legs),
                )
                .with_for_update()
            )
        ).scalars().all()
        sold_item_ids = sorted({c.booking_item_id for c in cells if c.state_code == "sold" and c.booking_item_id}, key=str)
        reacc_ids: list[str] = []
        if sold_item_ids:
            # FR-024 / AC-024: Require resolution when blocking a sold seat -> create 1 reaccommodation per sold entitlement before block takes effect!
            obj.state_code = "pending_resolution"
            inc_doc = await next_document_number(db, ctx.tenant_id, "INC")
            inc = Incident(
                tenant_id=ctx.tenant_id,
                created_by=ctx.actor_ref,
                doc_number=inc_doc,
                status="open",
                trip_id=tr.id,
                incident_type="SEAT_BLOCK",
                opened_at=utc_now(),
                note=f"Seat block on {obj.seat_id}: {obj.reason}",
            )
            db.add(inc)
            await db.flush()
            for item_id in sold_item_ids:
                rc = Reaccommodation(
                    tenant_id=ctx.tenant_id,
                    created_by=ctx.actor_ref,
                    item_id=item_id,
                    incident_id=inc.id,
                    outcome_code="PENDING_REVIEW",
                )
                db.add(rc)
                await db.flush()
                reacc_ids.append(str(rc.id))
            return {**serialize_model(obj), "requires_resolution": True, "reaccommodation_ids": reacc_ids}
        else:
            for c in cells:
                if c.state_code == "free":
                    c.state_code = "blocked"
                    c.version += 1
            return {**serialize_model(obj), "requires_resolution": False, "blocked_legs": r_legs}
    return None


def build_srs_resource_router() -> APIRouter:
    router = APIRouter()

    for slug, perm_res, model_cls, actions, doc_prefix, default_status in SRS_RESOURCE_SPECS:
        _register_single_resource(router, slug, perm_res, model_cls, actions, doc_prefix, default_status)

    return router


def _register_single_resource(
    router: APIRouter,
    slug: str,
    perm_res: str,
    model_cls: Any,
    actions: str,
    doc_prefix: str | None,
    default_status: str | None,
) -> None:
    has_c = "C" in actions
    has_u = "U" in actions
    has_h = "H" in actions

    async def _find(db: AsyncSession, ctx: PrincipalContext, id: uuid.UUID, lock: bool = False) -> Any:
        """Load one record of the caller's operator, limited to their own for passengers and guests."""
        stmt = select(model_cls).where(model_cls.id == id, model_cls.tenant_id == ctx.tenant_id)
        own = owner_clause(ctx, slug, model_cls)
        if own is not None:
            stmt = stmt.where(own)
        obj = (await db.execute(stmt.with_for_update() if lock else stmt)).scalar_one_or_none()
        if not obj:
            raise not_found("NOT_FOUND", f"{slug} record not found")
        return obj

    # 1. LIST: GET /<slug>
    @router.get(f"/{slug}", name=f"list_{slug.replace('-', '_')}")
    async def _list_items(
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=50, ge=1, le=200),
        q: str | None = Query(default=None),
        sort: str | None = Query(default=None),
        status: str | None = Query(default=None),
        ctx: PrincipalContext = Depends(require_permission(f"{perm_res}:V")),
        db: AsyncSession = Depends(get_db),
    ) -> dict[str, Any]:
        stmt = select(model_cls).where(model_cls.tenant_id == ctx.tenant_id)

        # SRS 16.1 / SEC-04: passengers and guests see only their own records
        own = owner_clause(ctx, slug, model_cls)
        if own is not None:
            stmt = stmt.where(own)

        if status and hasattr(model_cls, "status"):
            stmt = stmt.where(model_cls.status == status)

        if q and q.strip():
            term = f"%{q.strip()}%"
            text_cols = [
                col
                for col in model_cls.__table__.columns
                if isinstance(col.type, Text) and col.name not in ("password_hash", "totp_secret")
            ]
            if text_cols:
                stmt = stmt.where(or_(*[col.ilike(term) for col in text_cols[:5]]))

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = int((await db.execute(count_stmt)).scalar() or 0)

        if sort:
            desc_dir = sort.startswith("-")
            col_name = sort.lstrip("-+")
            sortable = col_name in model_cls.__table__.columns and col_name not in ("password_hash", "totp_secret")
            col_attr = getattr(model_cls, col_name, None) if sortable else None
            if col_attr is not None:
                stmt = stmt.order_by(desc(col_attr) if desc_dir else asc(col_attr))
            else:
                stmt = stmt.order_by(desc(model_cls.created_at))
        else:
            stmt = stmt.order_by(desc(model_cls.created_at))

        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        rows = (await db.execute(stmt)).scalars().all()

        # FR-057 / SEC-16: Mask contact details on shared counter list views
        mask = slug == "contacts" and is_staff(ctx) and ctx.role_code != "SYS"
        return {
            "items": [serialize_model(r, mask_contacts=mask) for r in rows],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    # 2. CREATE: POST /<slug>
    if has_c:
        @router.post(f"/{slug}", status_code=201, name=f"create_{slug.replace('-', '_')}")
        async def _create_item(
            request: Request,
            payload: dict[str, Any] = Body(...),
            ctx: PrincipalContext = Depends(require_permission(f"{perm_res}:C")),
            db: AsyncSession = Depends(get_db),
        ) -> dict[str, Any]:
            # Records with their own business workflow are created by it, not by a bare insert
            if slug == "manifests":
                return await generate_stop_manifest(request, payload, ctx, db)
            if slug == "shifts":
                return await open_cash_shift(payload, ctx, db)
            if slug == "closings":
                return (await close_cash_shift(_as_uuid(payload, "shift_id"), payload, ctx, db))["closing"]
            if slug == "tickets":
                tkt = await _issue_ticket_for_request(db, ctx, payload)
                await record_audit_event(db, ctx.tenant_id, ctx.actor_ref, "TICKET_ISSUED", f"ticket:{tkt.id}")
                await db.commit()
                return serialize_model(tkt)

            if slug == "bookings":
                hold_id = _as_uuid(payload, "hold_id")
                assert_hold_access(
                    ctx, (await db.execute(select(Hold).where(Hold.id == hold_id))).scalar_one_or_none()
                )
                return_hold_id = _as_uuid(payload, "return_hold_id") if payload.get("return_hold_id") else None
                if return_hold_id:
                    assert_hold_access(
                        ctx, (await db.execute(select(Hold).where(Hold.id == return_hold_id))).scalar_one_or_none()
                    )
                eff_now = getattr(request.state, "effective_now", None) or utc_now()
                bkg = await create_pending_booking(
                    db,
                    ctx.tenant_id,
                    ctx.actor_ref,
                    hold_id=hold_id,
                    travelers_input=list(payload.get("travelers") or []),
                    contact_input=payload.get("contact"),
                    channel=str(payload.get("channel") or "web")
                    if is_staff(ctx)
                    else ("mobile" if payload.get("channel") == "mobile" else "web"),
                    account_id=ctx.passenger.id if ctx.passenger else (
                        _as_uuid(payload, "account_id") if is_staff(ctx) and payload.get("account_id") else None
                    ),
                    contact_verified_by=await _verified_contact_values(db, ctx),
                    now=eff_now,
                    return_hold_id=return_hold_id,
                )
                # Section 15.1.1: Bind guest checkout context to this single PNR and replace checkout scope
                if ctx.principal_type == "guest" and ctx.session_id:
                    sess = (await db.execute(select(Session).where(Session.id == ctx.session_id))).scalar_one_or_none()
                    if sess:
                        sess.guest_booking_id = bkg.id
                        sess.checkout_ref = None
                        sess.scope_code = f"guest:booking:{bkg.pnr}"
                await db.commit()
                return serialize_model(bkg)

            computed = COMPUTED.get(slug, set())
            values = {
                col.name: _coerce_column_value(col, payload[col.name])
                for col in model_cls.__table__.columns
                if payload.get(col.name) not in (None, "") and col.name not in computed
            }
            if values.get("status") == default_status:
                values.pop("status", None)
            assert_writable(slug, set(values), updating=False)
            await assert_tenant_references(db, ctx, model_cls, values)
            await assert_passenger_write(db, ctx, slug, values, updating=False)
            await assert_definition_unlocked(db, ctx, slug, values, None)
            if slug == "report-runs":
                assert_report_access(ctx, str(values.get("report_code") or ""))
            await _validate_write(db, ctx, slug, payload)

            kwargs: dict[str, Any] = {
                "tenant_id": ctx.tenant_id,
                "created_by": ctx.actor_ref,
            }
            if doc_prefix:
                kwargs["doc_number"] = await next_document_number(db, ctx.tenant_id, doc_prefix)
                kwargs["status"] = default_status or "draft"

            # Auto-fill operator_id if model has it
            if hasattr(model_cls, "operator_id") and "operator_id" not in payload:
                kwargs["operator_id"] = ctx.tenant_id
            if slug == "report-runs" and "requested_by" not in payload and ctx.staff:
                kwargs["requested_by"] = ctx.staff.id
            if slug == "report-runs" and "cutoff_at" not in payload:
                kwargs["cutoff_at"] = utc_now()
            if slug == "preferences" and "changed_at" not in payload:
                kwargs["changed_at"] = utc_now()
            if slug == "cancellations" and "requested_at" not in payload:
                kwargs["requested_at"] = utc_now()
            if slug == "incidents" and "opened_at" not in payload:
                kwargs["opened_at"] = utc_now()
            if slug == "swaps" and "initiated_at" not in payload:
                kwargs["initiated_at"] = utc_now()
            if slug == "imports" and "source_digest" not in payload:
                kwargs["source_digest"] = sha256_hex(str(payload.get("source_rows") or []))
            if slug == "imports" and "row_count" not in payload and isinstance(payload.get("source_rows"), list):
                kwargs["row_count"] = len(payload["source_rows"])
            if slug in ("staff", "accounts") and payload.get("password"):
                kwargs["password_hash"] = hash_password(str(payload["password"]))

            if slug == "preferences" and ctx.passenger:
                kwargs["account_id"] = ctx.passenger.id
            kwargs.update(values)
            kwargs.update(await _computed_create_values(db, ctx, slug, values))

            if slug == "operators" and not payload.get("isolated_in_current_tenant", False):
                new_op_id = uuid.uuid4()
                kwargs["id"] = new_op_id
                kwargs["tenant_id"] = new_op_id

            obj = model_cls(**kwargs)
            db.add(obj)
            try:
                await db.flush()
                await record_audit_event(
                    db, ctx.tenant_id, ctx.actor_ref, f"{slug.upper().replace('-', '_')}_CREATED", f"{slug}:{obj.id}",
                    metadata={"fields": sorted(values)},
                )
                custom_resp = await _apply_post_create_effects(db, ctx, slug, obj)
                await db.commit()
            except IntegrityError as exc:
                await db.rollback()
                raise conflict(
                    f"DUPLICATE_{slug.upper().replace('-', '_')}",
                    f"Unique or foreign-key constraint violation creating {slug}: {exc.orig}",
                )
            return custom_resp or serialize_model(obj)

    # 3. GET ONE: GET /<slug>/{id}
    @router.get(f"/{slug}/{{id}}", name=f"get_{slug.replace('-', '_')}")
    async def _get_item(
        id: uuid.UUID,
        ctx: PrincipalContext = Depends(require_permission(f"{perm_res}:V")),
        db: AsyncSession = Depends(get_db),
    ) -> dict[str, Any]:
        obj = await _find(db, ctx, id)
        mask = slug == "contacts" and ctx.role_code == "AGENT"
        return serialize_model(obj, mask_contacts=mask)

    # 4. UPDATE: PATCH /<slug>/{id}
    if has_u:
        @router.patch(f"/{slug}/{{id}}", name=f"update_{slug.replace('-', '_')}")
        async def _update_item(
            id: uuid.UUID,
            payload: dict[str, Any] = Body(...),
            ctx: PrincipalContext = Depends(require_permission(f"{perm_res}:U")),
            db: AsyncSession = Depends(get_db),
        ) -> dict[str, Any]:
            obj = await _find(db, ctx, id, lock=True)
            assert_row_version(obj, payload.get("row_version"))

            # row_version is the concurrency check above; everything else is compared with the stored record
            changes = changed_columns(
                model_cls, {k: v for k, v in payload.items() if k != "row_version"}, obj, _coerce_column_value
            )
            new_password = slug in ("staff", "accounts") and payload.get("password")
            assert_writable(slug, set(changes), updating=True)
            await assert_tenant_references(db, ctx, model_cls, changes)
            await assert_passenger_write(
                db, ctx, slug, {**changes, **({"password": True} if new_password else {})}, updating=True
            )
            await assert_definition_unlocked(db, ctx, slug, changes, obj)
            await _validate_write(db, ctx, slug, {k: payload[k] for k in changes}, existing=obj)

            for name, value in changes.items():
                setattr(obj, name, value)
            if slug == "contacts" and {"contact_value", "channel"} & set(changes):
                obj.verified_at = None
            if slug == "accounts" and "phone" in changes:
                if ctx.passenger and not obj.email:
                    raise unprocessable("SIGN_IN_PHONE", "You sign in with this phone number; it cannot be changed here")
                obj.phone_verified_at = None
            if new_password:
                obj.password_hash = hash_password(str(payload["password"]))
            await record_audit_event(
                db, ctx.tenant_id, ctx.actor_ref, f"{slug.upper().replace('-', '_')}_UPDATED", f"{slug}:{obj.id}",
                metadata={"fields": sorted(changes) + (["password"] if new_password else [])},
            )
            if slug == "preferences":
                obj.changed_at = utc_now()

            if hasattr(obj, "row_version"):
                obj.row_version += 1
            if hasattr(obj, "updated_at"):
                obj.updated_at = utc_now()

            try:
                await db.commit()
            except IntegrityError as exc:
                await db.rollback()
                raise conflict("CONFLICT", f"Constraint conflict updating {slug}: {exc.orig}")
            return serialize_model(obj)

    # 5. HISTORY: GET /<slug>/{id}/history
    if has_h:
        @router.get(f"/{slug}/{{id}}/history", name=f"history_{slug.replace('-', '_')}")
        async def _get_history(
            id: uuid.UUID,
            ctx: PrincipalContext = Depends(require_permission(f"{perm_res}:V")),
            db: AsyncSession = Depends(get_db),
        ) -> dict[str, Any]:
            obj = await _find(db, ctx, id)

            events = (
                await db.execute(
                    select(AuditEvent)
                    .where(
                        AuditEvent.tenant_id == ctx.tenant_id,
                        AuditEvent.target_ref.ilike(f"%{id}%"),
                    )
                    .order_by(AuditEvent.occurred_at.desc())
                    .limit(50)
                )
            ).scalars().all()

            extra_events: list[dict[str, Any]] = []
            if slug == "bookings":
                bevs = (
                    await db.execute(
                        select(BookingEvent)
                        .where(BookingEvent.booking_id == id)
                        .order_by(BookingEvent.occurred_at.asc())
                    )
                ).scalars().all()
                extra_events = [serialize_model(b) for b in bevs]

            return {
                "resource": slug,
                "id": str(id),
                "row_version": getattr(obj, "row_version", 1),
                "audit_events": [serialize_model(e) for e in events],
                "booking_events": extra_events,
            }
