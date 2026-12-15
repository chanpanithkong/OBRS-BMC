"""Staged route, fleet and timetable imports (FR-126, FR-127, SEC-29).

Every row is checked in quarantine before anything is written, and each kind has a stable natural key, so
replaying an accepted file adds nothing: routes by code and revision, vehicles by fleet number, departures by
service code and date. Imported departures stay in draft; publishing them runs the normal timetable checks.
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import conflict
from app.models import Distance, Layout, Route, Seat, Station, StopCall, Trip, TripCall, Vehicle
from app.services.common import next_document_number

IMPORT_KINDS = ("routes", "fleet", "timetable")
MAX_ROWS = 5000


def _text(row: dict[str, Any], name: str, upper: bool = False) -> str:
    value = str(row.get(name) or "").strip()
    return value.upper() if upper else value


def _positive(value: Any) -> Decimal | None:
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return None
    return number if number.is_finite() and number > 0 else None


class ImportReference:
    """The operator's own records that import rows may refer to."""

    def __init__(self) -> None:
        self.stations: dict[str, Station] = {}
        self.station_by_id: dict[uuid.UUID, Station] = {}
        self.layouts: dict[str, Layout] = {}
        self.seats_per_layout: dict[uuid.UUID, int] = {}
        self.routes: dict[str, Route] = {}
        self.calls: dict[uuid.UUID, list[StopCall]] = {}
        self.vehicles: dict[str, Vehicle] = {}


async def load_reference(db: AsyncSession, tenant_id: uuid.UUID) -> ImportReference:
    ref = ImportReference()
    for st in (await db.execute(select(Station).where(Station.tenant_id == tenant_id))).scalars():
        ref.station_by_id[st.id] = st
        if not st.retired:
            ref.stations[st.code.upper()] = st
    for lay in (
        await db.execute(
            select(Layout)
            .where(Layout.tenant_id == tenant_id, Layout.published.is_(True))
            .order_by(Layout.revision.asc())
        )
    ).scalars():
        ref.layouts[lay.layout_code.upper()] = lay
    for layout_id, count in (
        await db.execute(
            select(Seat.layout_id, func.count(Seat.id))
            .where(Seat.tenant_id == tenant_id, Seat.sellable.is_(True))
            .group_by(Seat.layout_id)
        )
    ).all():
        ref.seats_per_layout[layout_id] = int(count)
    for rt in (
        await db.execute(
            select(Route).where(Route.tenant_id == tenant_id, Route.active.is_(True)).order_by(Route.revision.asc())
        )
    ).scalars():
        ref.routes[rt.route_code.upper()] = rt
    for call in (
        await db.execute(select(StopCall).where(StopCall.tenant_id == tenant_id).order_by(StopCall.ordinal.asc()))
    ).scalars():
        ref.calls.setdefault(call.route_id, []).append(call)
    for veh in (await db.execute(select(Vehicle).where(Vehicle.tenant_id == tenant_id))).scalars():
        ref.vehicles[veh.fleet_no.upper()] = veh
    return ref


def _route_errors(row: dict[str, Any], ref: ImportReference) -> list[str]:
    errors = [] if _text(row, "route_code") else ["Missing route_code"]
    stops = row.get("stops")
    if not isinstance(stops, list) or len(stops) < 2:
        return errors + ["stops must list at least 2 station codes"]
    errors += [
        f"Unknown or retired station '{code}'" for code in stops if str(code).strip().upper() not in ref.stations
    ]
    if row.get("revision") is not None and not str(row["revision"]).isdigit():
        errors.append("revision must be a whole number")
    distances = row.get("distances_km")
    if distances is not None and (
        not isinstance(distances, list)
        or len(distances) != len(stops) - 1
        or any(_positive(d) is None for d in distances)
    ):
        errors.append("distances_km must give one positive distance per leg (FR-015, FR-016)")
    return errors


def _fleet_errors(row: dict[str, Any], ref: ImportReference) -> list[str]:
    errors = [f"Missing {name}" for name in ("fleet_no", "registration") if not _text(row, name)]
    layout = ref.layouts.get(_text(row, "layout_code", upper=True))
    if not layout:
        return errors + [f"Unknown or unpublished layout '{_text(row, 'layout_code')}'"]
    capacity = _positive(row.get("capacity"))
    if capacity is None or capacity != int(capacity):
        errors.append("capacity must be a positive whole number")
    elif capacity < ref.seats_per_layout.get(layout.id, 0):
        errors.append("capacity is below the layout's sellable seats (FR-021)")
    return errors


def _call_times(row: dict[str, Any], calls: list[StopCall], ref: ImportReference) -> list[datetime]:
    """One UTC instant per stop, read as local time at that stop unless the value carries an offset."""
    instants = []
    for raw, call in zip(row["times"], calls):
        moment = datetime.fromisoformat(str(raw))
        if moment.tzinfo is None:
            zone = ref.station_by_id[call.station_id].zone or settings.DEFAULT_TIMEZONE
            moment = moment.replace(tzinfo=ZoneInfo(zone))
        instants.append(moment.astimezone(timezone.utc))
    return instants


def _timetable_errors(row: dict[str, Any], ref: ImportReference) -> list[str]:
    errors = [] if _text(row, "service_code") else ["Missing service_code"]
    try:
        date.fromisoformat(_text(row, "service_date"))
    except ValueError:
        errors.append("service_date must be YYYY-MM-DD")
    vehicle = ref.vehicles.get(_text(row, "fleet_no", upper=True))
    if not vehicle or not vehicle.available:
        errors.append(f"Unknown or unavailable vehicle '{_text(row, 'fleet_no')}'")
    route = ref.routes.get(_text(row, "route_code", upper=True))
    if not route:
        return errors + [f"Unknown or unpublished route '{_text(row, 'route_code')}'"]
    calls = ref.calls.get(route.id, [])
    if not isinstance(row.get("times"), list) or len(row["times"]) != len(calls):
        return errors + [f"times must give one local date and time for each of the route's {len(calls)} stops"]
    try:
        instants = _call_times(row, calls, ref)
    except ValueError:
        return errors + ["times must be ISO dates and times, for example 2026-12-20T08:00"]
    if any(later <= earlier for earlier, later in zip(instants, instants[1:])):
        errors.append("times must increase from stop to stop (FR-031)")
    return errors


_VALIDATORS = {"routes": _route_errors, "fleet": _fleet_errors, "timetable": _timetable_errors}


def _natural_key(kind: str, row: dict[str, Any]) -> tuple[str, ...]:
    if kind == "routes":
        return (_text(row, "route_code", upper=True), str(row.get("revision") or 1))
    if kind == "fleet":
        return (_text(row, "fleet_no", upper=True),)
    return (_text(row, "service_code", upper=True), _text(row, "service_date"))


async def validate_rows(db: AsyncSession, tenant_id: uuid.UUID, kind: str, rows: Any) -> list[dict[str, Any]]:
    if kind not in IMPORT_KINDS:
        return [{"row": 0, "error": f"Unsupported import_kind '{kind}'; use one of {', '.join(IMPORT_KINDS)}"}]
    if not isinstance(rows, list) or not rows:
        return [{"row": 0, "error": "The batch contains no rows"}]
    ref = await load_reference(db, tenant_id)
    report: list[dict[str, Any]] = []
    seen: dict[tuple[str, ...], int] = {}
    for number, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            report.append({"row": number, "error": "Each row must be an object with named fields"})
            continue
        errors = _VALIDATORS[kind](row, ref)
        first = seen.setdefault(_natural_key(kind, row), number)
        if first != number:
            errors.append(f"Duplicates row {first}")
        report += [{"row": number, "error": e} for e in errors]
    return report


async def commit_rows(
    db: AsyncSession, tenant_id: uuid.UUID, actor_ref: str, kind: str, rows: list[dict[str, Any]]
) -> tuple[int, int]:
    """Write a validated batch. Returns (created, skipped because it already exists)."""
    # Stations, layouts or routes may have changed since validation, so references are checked again
    stale = await validate_rows(db, tenant_id, kind, rows)
    if stale:
        raise conflict(
            "IMPORT_STALE",
            f"Referenced records changed after validation; stage the file again. "
            f"First problem, row {stale[0]['row']}: {stale[0]['error']}",
        )
    ref = await load_reference(db, tenant_id)
    stamp = {"tenant_id": tenant_id, "created_by": actor_ref}
    created = skipped = 0
    for row in rows:
        if kind == "routes":
            made = await _create_route(db, stamp, row, ref)
        elif kind == "fleet":
            made = _create_vehicle(db, stamp, row, ref)
        else:
            made = await _create_departure(db, stamp, row, ref)
        created += made
        skipped += not made
    await db.flush()
    return created, skipped


async def _create_route(db: AsyncSession, stamp: dict[str, Any], row: dict[str, Any], ref: ImportReference) -> bool:
    code, revision = _text(row, "route_code", upper=True), int(row.get("revision") or 1)
    exists = (
        await db.execute(
            select(Route.id).where(
                Route.tenant_id == stamp["tenant_id"], Route.route_code == code, Route.revision == revision
            )
        )
    ).scalar_one_or_none()
    if exists:
        return False
    distances = row.get("distances_km")
    route = Route(
        **stamp,
        operator_id=stamp["tenant_id"],
        route_code=code,
        display_name=_text(row, "display_name") or code,
        revision=revision,
        # Without leg distances the route waits for them and for the Publish action (FR-015)
        active=bool(distances),
    )
    db.add(route)
    await db.flush()
    stops = row["stops"]
    calls = [
        StopCall(
            **stamp,
            route_id=route.id,
            station_id=ref.stations[str(stop).strip().upper()].id,
            ordinal=ordinal,
            pickup=ordinal < len(stops),
            dropoff=ordinal > 1,
        )
        for ordinal, stop in enumerate(stops, start=1)
    ]
    db.add_all(calls)
    await db.flush()
    for start, end, km in zip(calls, calls[1:], distances or []):
        db.add(Distance(**stamp, start_call_id=start.id, end_call_id=end.id, distance_km=Decimal(str(km))))
    return True


def _create_vehicle(db: AsyncSession, stamp: dict[str, Any], row: dict[str, Any], ref: ImportReference) -> bool:
    fleet_no = _text(row, "fleet_no", upper=True)
    if fleet_no in ref.vehicles:
        return False
    db.add(
        Vehicle(
            **stamp,
            layout_id=ref.layouts[_text(row, "layout_code", upper=True)].id,
            fleet_no=fleet_no,
            registration=_text(row, "registration"),
            capacity=int(Decimal(str(row["capacity"]))),
            available=True,
        )
    )
    return True


async def _create_departure(
    db: AsyncSession, stamp: dict[str, Any], row: dict[str, Any], ref: ImportReference
) -> bool:
    service_code = _text(row, "service_code", upper=True)
    service_date = date.fromisoformat(_text(row, "service_date"))
    exists = (
        await db.execute(
            select(Trip.id)
            .where(
                Trip.tenant_id == stamp["tenant_id"],
                Trip.service_code == service_code,
                Trip.service_date == service_date,
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if exists:
        return False
    route = ref.routes[_text(row, "route_code", upper=True)]
    vehicle = ref.vehicles[_text(row, "fleet_no", upper=True)]
    calls = ref.calls[route.id]
    instants = _call_times(row, calls, ref)
    trip = Trip(
        **stamp,
        doc_number=await next_document_number(db, stamp["tenant_id"], "TRP", service_date.year),
        status="draft",
        route_id=route.id,
        vehicle_id=vehicle.id,
        layout_id=vehicle.layout_id,
        service_date=service_date,
        service_code=service_code,
        scheduled_start=instants[0],
        scheduled_end=max(instants[-1], instants[0] + timedelta(minutes=1)),
    )
    db.add(trip)
    await db.flush()
    for call, instant in zip(calls, instants):
        zone = ZoneInfo(ref.station_by_id[call.station_id].zone or settings.DEFAULT_TIMEZONE)
        db.add(
            TripCall(
                **stamp,
                trip_id=trip.id,
                call_id=call.id,
                pickup_local_date=instant.astimezone(zone).date(),
                arrival_at=instant,
                departure_at=instant,
            )
        )
    return True
