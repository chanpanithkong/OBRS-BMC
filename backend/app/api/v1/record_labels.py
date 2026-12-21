"""Read-only helpers for the staff screens: names for linked records, and the timetable facts every desk needs."""

from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any
import uuid

from fastapi import APIRouter, Body, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import PrincipalContext, has_flag, require_staff
from app.core.exceptions import unprocessable
from app.core.security import ensure_utc, utc_now
from app.models import (
    Account,
    Booking,
    BookingItem,
    Calendar,
    Cancellation,
    CashMovement,
    Contact,
    DeviceAssignment,
    Exchange,
    Hold,
    Incident,
    Layout,
    Operator,
    PaymentIntent,
    Policy,
    Quote,
    Refund,
    Route,
    Seat,
    Settlement,
    Shift,
    Staff,
    Station,
    StopCall,
    Ticket,
    Traveler,
    Trip,
    Vehicle,
)
from app.services.common import mask_contact_value

router = APIRouter()

MAX_IDS_PER_KIND = 200
MAX_DEPARTURES = 500

Labels = dict[str, str]
Loader = Callable[[AsyncSession, PrincipalContext, list[uuid.UUID]], Awaitable[Labels]]


def _join(*parts: Any) -> str:
    return " · ".join(str(p) for p in parts if p not in (None, ""))


def _money(amount: Any, currency: str) -> str:
    return f"{amount:,.2f} {currency}"


def _simple(model: Any, describe: Callable[[Any], str]) -> Loader:
    async def _load(db: AsyncSession, ctx: PrincipalContext, ids: list[uuid.UUID]) -> Labels:
        rows = (
            await db.execute(select(model).where(model.tenant_id == ctx.tenant_id, model.id.in_(ids)))
        ).scalars()
        return {str(r.id): describe(r) for r in rows}

    return _load


async def _stop_calls(db: AsyncSession, ctx: PrincipalContext, ids: list[uuid.UUID]) -> Labels:
    rows = await db.execute(
        select(StopCall.id, StopCall.ordinal, Station.display_name)
        .join(Station, Station.id == StopCall.station_id)
        .where(StopCall.tenant_id == ctx.tenant_id, StopCall.id.in_(ids))
    )
    return {str(id_): f"{ordinal}. {name}" for id_, ordinal, name in rows}


async def _calendars(db: AsyncSession, ctx: PrincipalContext, ids: list[uuid.UUID]) -> Labels:
    rows = await db.execute(
        select(Calendar.id, Route.route_code, Calendar.valid_from, Calendar.valid_to)
        .join(Route, Route.id == Calendar.route_id)
        .where(Calendar.tenant_id == ctx.tenant_id, Calendar.id.in_(ids))
    )
    return {str(id_): _join(code, f"{start} – {end}") for id_, code, start, end in rows}


async def _booking_items(db: AsyncSession, ctx: PrincipalContext, ids: list[uuid.UUID]) -> Labels:
    rows = await db.execute(
        select(BookingItem.id, Booking.pnr, Seat.seat_label, Traveler.name_display)
        .join(Booking, Booking.id == BookingItem.booking_id)
        .join(Seat, Seat.id == BookingItem.seat_id)
        .join(Traveler, Traveler.id == BookingItem.traveler_id)
        .where(BookingItem.tenant_id == ctx.tenant_id, BookingItem.id.in_(ids))
    )
    # Traveler names belong to the customer module
    names = has_flag(ctx, "CUS", "view")
    return {str(id_): _join(pnr, seat, name if names else None) for id_, pnr, seat, name in rows}


# kind -> (module whose "view" right is needed, loader). None: timetable facts every passenger can already see,
# plus colleagues' names (never their e-mail), which any staff member of the operator may read.
LABEL_KINDS: dict[str, tuple[str | None, Loader]] = {
    "operators": (None, _simple(Operator, lambda r: r.display_name)),
    "staff": (None, _simple(Staff, lambda r: r.full_name or r.role_code)),
    "stations": (None, _simple(Station, lambda r: r.display_name)),
    "routes": (None, _simple(Route, lambda r: _join(r.route_code, r.display_name))),
    "stop-calls": (None, _stop_calls),
    "layouts": (None, _simple(Layout, lambda r: _join(r.layout_code, r.display_name))),
    "seats": (None, _simple(Seat, lambda r: r.seat_label)),
    "vehicles": (None, _simple(Vehicle, lambda r: _join(r.fleet_no, r.registration))),
    "calendars": (None, _calendars),
    "trips": (None, _simple(Trip, lambda r: _join(r.service_code, r.service_date))),
    "quotes": ("FAR", _simple(Quote, lambda r: _money(r.amount, r.currency))),
    "holds": ("INV", _simple(Hold, lambda r: r.doc_number)),
    "accounts": ("CUS", _simple(Account, lambda r: r.full_name or r.login_name)),
    "contacts": ("CUS", _simple(Contact, lambda r: mask_contact_value(r.contact_value, r.channel))),
    "travelers": ("CUS", _simple(Traveler, lambda r: r.name_display)),
    "bookings": ("BKG", _simple(Booking, lambda r: r.pnr)),
    "booking-items": ("BKG", _booking_items),
    "payment-intents": ("PAY", _simple(PaymentIntent, lambda r: r.doc_number)),
    "settlements": ("PAY", _simple(Settlement, lambda r: _money(r.amount, r.currency))),
    "tickets": ("TKT", _simple(Ticket, lambda r: r.serial)),
    "policies": ("CHG", _simple(Policy, lambda r: f"v{r.version}")),
    "cancellations": ("CHG", _simple(Cancellation, lambda r: _join(r.reason_code, r.requested_at.date()))),
    "exchanges": ("CHG", _simple(Exchange, lambda r: r.doc_number)),
    "refunds": ("CHG", _simple(Refund, lambda r: r.doc_number)),
    "device-assignments": ("BRD", _simple(DeviceAssignment, lambda r: r.device_code)),
    "incidents": ("OPS", _simple(Incident, lambda r: r.doc_number)),
    "shifts": ("FIN", _simple(Shift, lambda r: _join(r.doc_number, r.till_code))),
    "cash-movements": ("FIN", _simple(CashMovement, lambda r: _join(r.movement_type, f"{r.amount:,.2f}"))),
}


@router.post("/record-labels")
async def read_record_labels(
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Labels]:
    """Names for {"refs": {"trips": [id, ...], ...}}. Reads only.

    Records of another operator, unknown kinds, and kinds the role may not view are left out without an error,
    so a screen can still show the rest.
    """
    refs = payload.get("refs")
    if not isinstance(refs, dict):
        raise unprocessable("FIELD_REQUIRED", "refs is required")
    out: dict[str, Labels] = {}
    for kind, raw_ids in refs.items():
        if kind not in LABEL_KINDS or not isinstance(raw_ids, list):
            continue
        module, load = LABEL_KINDS[kind]
        if module and not has_flag(ctx, module, "view"):
            continue
        if len(raw_ids) > MAX_IDS_PER_KIND:
            raise unprocessable("TOO_MANY_IDS", f"At most {MAX_IDS_PER_KIND} ids per kind")
        try:
            ids = [uuid.UUID(str(i)) for i in set(raw_ids)]
        except ValueError:
            raise unprocessable("INVALID_VALUE", f"'{kind}' contains an invalid identifier")
        if ids:
            out[kind] = await load(db, ctx, ids)
    return out


def _pick(row: Any, *names: str) -> dict[str, Any]:
    values = {n: getattr(row, n) for n in names}
    return {n: v if v is None or isinstance(v, (str, int, bool)) else (
        ensure_utc(v).isoformat() if isinstance(v, datetime) else v.isoformat() if hasattr(v, "isoformat") else str(v)
    ) for n, v in values.items()}


@router.get("/desk-reference")
async def read_desk_reference(
    ctx: PrincipalContext = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> dict[str, list[dict[str, Any]]]:
    """Stations, routes, stops and current departures for any staff desk.

    Boarding crew (BRD) and pricing managers (FAR) have no NET or SCH rights in SRS Section 16.2, yet cannot pick a
    departure or a fare segment without them. Only facts that passengers can already see are returned; draft
    departures and everything else stay behind the module permissions.
    """
    async def rows(stmt: Any) -> Any:
        return (await db.execute(stmt)).scalars().all()

    # Yesterday is included so that an overnight service can still be boarded at its later stops
    since = utc_now().date() - timedelta(days=1)
    stations = await rows(select(Station).where(Station.tenant_id == ctx.tenant_id).order_by(Station.code))
    routes = await rows(select(Route).where(Route.tenant_id == ctx.tenant_id).order_by(Route.route_code))
    calls = await rows(
        select(StopCall).where(StopCall.tenant_id == ctx.tenant_id).order_by(StopCall.route_id, StopCall.ordinal)
    )
    trips = await rows(
        select(Trip)
        .where(
            Trip.tenant_id == ctx.tenant_id,
            Trip.status.in_(["published", "boarding", "departed"]),
            Trip.service_date >= since,
        )
        .order_by(Trip.scheduled_start)
        .limit(MAX_DEPARTURES)
    )
    return {
        "stations": [_pick(r, "id", "code", "display_name", "display_name_km", "retired") for r in stations],
        "routes": [_pick(r, "id", "route_code", "display_name", "revision", "active") for r in routes],
        "stop_calls": [_pick(r, "id", "route_id", "station_id", "ordinal", "pickup", "dropoff") for r in calls],
        "trips": [
            _pick(
                r, "id", "route_id", "vehicle_id", "layout_id", "service_code", "service_date",
                "scheduled_start", "scheduled_end", "status",
            )
            for r in trips
        ],
    }
