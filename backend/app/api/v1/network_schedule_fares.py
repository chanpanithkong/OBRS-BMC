"""M02 Network, M03 Fleet, M04 Schedule, M05 Fares, and M06 Inventory Action & Search Endpoints."""

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any
import uuid
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Body, Depends, Header, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import (
    PrincipalContext,
    get_optional_principal,
    require_permission,
    resolve_public_tenant_id,
)
from app.core.exceptions import conflict, not_found, unprocessable
from app.core.security import ensure_utc, utc_now
from app.models import (
    BookingItem,
    Calendar,
    Distance,
    FareRule,
    Hold,
    HoldItem,
    Layout,
    LegInventory,
    Operator,
    Quote,
    Restriction,
    Route,
    Seat,
    Station,
    StopCall,
    Trip,
    TripCall,
    Vehicle,
)
from app.services.common import (
    assert_row_version,
    check_idempotency,
    next_document_number,
    record_audit_event,
    save_idempotency,
    serialize_model,
    transition_doc_status,
)
from app.services.domain_service import (
    acquire_seat_hold,
    create_price_quote,
    generate_calendar_dates,
    get_ordered_route_calls,
    publish_trip_service,
    release_or_expire_hold,
    resolve_call_ordinals,
)

router = APIRouter()


@router.get("/public/stations")
async def list_public_stations(
    operator_code: str | None = Query(default=None),
    ctx: PrincipalContext | None = Depends(get_optional_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Public station directory for Passenger Travel -> Find a Bus (/search)."""
    tid = await resolve_public_tenant_id(db, ctx, operator_code)
    op = (await db.execute(select(Operator).where(Operator.id == tid))).scalar_one()
    rows = (
        await db.execute(
            select(Station)
            .where(Station.tenant_id == tid, Station.retired.is_(False))
            .order_by(Station.code.asc())
        )
    ).scalars().all()
    return {"operator": serialize_model(op), "items": [serialize_model(s) for s in rows]}


@router.post("/routes/{id}/publish")
async def publish_route(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("net.routes:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-NET-010 (FR-011..FR-016): Validate stopping pattern & strictly positive leg distances, or version route."""
    rt = (
        await db.execute(select(Route).where(Route.id == id, Route.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not rt:
        raise not_found("ROUTE_NOT_FOUND", "Route not found")
    assert_row_version(rt, payload.get("row_version"))

    # If create_new_revision requested (FR-011: Version a route before changing stopping pattern)
    if payload.get("create_new_revision"):
        new_rev = rt.revision + 1
        dup = (
            await db.execute(
                select(Route).where(
                    Route.tenant_id == ctx.tenant_id,
                    Route.route_code == rt.route_code,
                    Route.revision == new_rev,
                )
            )
        ).scalar_one_or_none()
        if dup:
            raise conflict("DUPLICATE_ROUTE_REVISION", f"Revision {new_rev} already exists for {rt.route_code}")
        cloned = Route(
            tenant_id=ctx.tenant_id,
            created_by=ctx.actor_ref,
            operator_id=rt.operator_id,
            route_code=rt.route_code,
            display_name=rt.display_name,
            revision=new_rev,
            active=False,
        )
        db.add(cloned)
        await db.flush()
        calls = await get_ordered_route_calls(db, rt.id)
        old_to_new: dict[uuid.UUID, uuid.UUID] = {}
        for c in calls:
            nc = StopCall(
                tenant_id=ctx.tenant_id,
                created_by=ctx.actor_ref,
                route_id=cloned.id,
                station_id=c.station_id,
                ordinal=c.ordinal,
                pickup=c.pickup,
                dropoff=c.dropoff,
            )
            db.add(nc)
            await db.flush()
            old_to_new[c.id] = nc.id
        for i in range(len(calls) - 1):
            d = (
                await db.execute(
                    select(Distance).where(
                        Distance.start_call_id == calls[i].id, Distance.end_call_id == calls[i + 1].id
                    )
                )
            ).scalar_one_or_none()
            if d:
                db.add(
                    Distance(
                        tenant_id=ctx.tenant_id,
                        created_by=ctx.actor_ref,
                        start_call_id=old_to_new[calls[i].id],
                        end_call_id=old_to_new[calls[i + 1].id],
                        distance_km=d.distance_km,
                    )
                )
        await db.commit()
        return serialize_model(cloned)

    calls = await get_ordered_route_calls(db, rt.id)
    if len(calls) < 2:
        raise unprocessable("INSUFFICIENT_STOPS", "A route requires at least 2 ordered stop calls")
    for i in range(len(calls) - 1):
        d = (
            await db.execute(
                select(Distance).where(
                    Distance.start_call_id == calls[i].id,
                    Distance.end_call_id == calls[i + 1].id,
                )
            )
        ).scalar_one_or_none()
        if not d or d.distance_km <= Decimal("0"):
            raise unprocessable(
                "NONPOSITIVE_DISTANCE",
                f"Consecutive leg {calls[i].ordinal}->{calls[i + 1].ordinal} requires a positive distance_km (FR-015, FR-016)",
            )
    rt.active = True
    rt.row_version += 1
    await record_audit_event(db, ctx.tenant_id, ctx.actor_ref, "ROUTE_PUBLISHED", f"route:{rt.id}")
    await db.commit()
    return serialize_model(rt)


@router.post("/layouts/{id}/publish")
async def publish_layout(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("flt.layouts:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-FLT-005 (FR-017..FR-020): Publish seating layout or clone new revision without mutating issued tickets."""
    lay = (
        await db.execute(select(Layout).where(Layout.id == id, Layout.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not lay:
        raise not_found("LAYOUT_NOT_FOUND", "Layout not found")
    assert_row_version(lay, payload.get("row_version"))

    if payload.get("create_new_revision"):
        new_rev = lay.revision + 1
        cloned = Layout(
            tenant_id=ctx.tenant_id,
            created_by=ctx.actor_ref,
            operator_id=lay.operator_id,
            layout_code=lay.layout_code,
            display_name=lay.display_name,
            revision=new_rev,
            published=False,
            layout_cells=lay.layout_cells,
        )
        db.add(cloned)
        await db.flush()
        seats = (await db.execute(select(Seat).where(Seat.layout_id == lay.id))).scalars().all()
        for s in seats:
            db.add(
                Seat(
                    tenant_id=ctx.tenant_id,
                    created_by=ctx.actor_ref,
                    layout_id=cloned.id,
                    seat_label=s.seat_label,
                    deck=s.deck,
                    row_no=s.row_no,
                    col_no=s.col_no,
                    seat_class=s.seat_class,
                    sellable=s.sellable,
                    accessibility_features=s.accessibility_features,
                )
            )
        await db.commit()
        return serialize_model(cloned)

    seats = (
        await db.execute(select(Seat).where(Seat.layout_id == lay.id, Seat.sellable.is_(True)))
    ).scalars().all()
    if not seats:
        raise unprocessable("NO_SELLABLE_SEATS", "Layout must define at least one sellable seat")
    lay.published = True
    lay.row_version += 1
    await record_audit_event(db, ctx.tenant_id, ctx.actor_ref, "LAYOUT_PUBLISHED", f"layout:{lay.id}")
    await db.commit()
    return serialize_model(lay)


@router.post("/vehicles/{id}/retire")
async def retire_vehicle(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("flt.vehicles:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-FLT-016 (FR-022, AC-022): Remove unavailable vehicle from future assignment."""
    veh = (
        await db.execute(select(Vehicle).where(Vehicle.id == id, Vehicle.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not veh:
        raise not_found("VEHICLE_NOT_FOUND", "Vehicle not found")
    assert_row_version(veh, payload.get("row_version"))
    veh.available = bool(payload["available"]) if "available" in payload else False
    veh.row_version += 1
    await record_audit_event(db, ctx.tenant_id, ctx.actor_ref, "VEHICLE_AVAILABILITY_UPDATED", f"vehicle:{veh.id}")
    await db.commit()
    return serialize_model(veh)


@router.post("/calendars/{id}/materialize")
async def materialize_calendar_departures(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("sch.calendars:U")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """FR-025..FR-028, WF-02: Materialize departures strictly on operating weekdays +/- single-date exceptions."""
    cal = (
        await db.execute(select(Calendar).where(Calendar.id == id, Calendar.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not cal:
        raise not_found("CALENDAR_NOT_FOUND", "Calendar not found")
    dates = await generate_calendar_dates(db, cal)
    vehicle_id = uuid.UUID(str(payload["vehicle_id"])) if payload.get("vehicle_id") else None
    layout_id = uuid.UUID(str(payload["layout_id"])) if payload.get("layout_id") else None
    if not layout_id:
        first_lay = (
            await db.execute(select(Layout).where(Layout.tenant_id == ctx.tenant_id).limit(1))
        ).scalar_one_or_none()
        if not first_lay:
            raise unprocessable("MISSING_LAYOUT", "layout_id required")
        layout_id = first_lay.id

    calls = await get_ordered_route_calls(db, cal.route_id)
    dep_hm = str(payload.get("departure_time") or cal.departure_local_time or "08:00").split(":")
    hh, mm = int(dep_hm[0]), int(dep_hm[1])
    ict = timezone(timedelta(hours=7))

    created_trips: list[dict[str, Any]] = []
    for idx, d in enumerate(dates):
        svc_code = f"{payload.get('service_prefix', 'CAL')}-{d.strftime('%Y%m%d')}"
        exists = (
            await db.execute(
                select(Trip).where(
                    Trip.tenant_id == ctx.tenant_id,
                    Trip.calendar_id == cal.id,
                    Trip.service_date == d,
                )
            )
        ).scalar_one_or_none()
        if exists:
            created_trips.append(serialize_model(exists))
            continue

        start_local = datetime.combine(d, time(hh, mm), tzinfo=ict)
        end_local = start_local + timedelta(hours=max(len(calls) * 2, 2))
        t_doc = await next_document_number(db, ctx.tenant_id, "TRP", d.year)
        tr = Trip(
            tenant_id=ctx.tenant_id,
            created_by=ctx.actor_ref,
            doc_number=t_doc,
            status="draft",
            route_id=cal.route_id,
            vehicle_id=vehicle_id,
            calendar_id=cal.id,
            service_date=d,
            service_code=svc_code,
            layout_id=layout_id,
            scheduled_start=start_local.astimezone(timezone.utc),
            scheduled_end=end_local.astimezone(timezone.utc),
        )
        db.add(tr)
        await db.flush()
        for ci, sc in enumerate(calls):
            c_dt = start_local + timedelta(hours=ci * 2)
            db.add(
                TripCall(
                    tenant_id=ctx.tenant_id,
                    created_by=ctx.actor_ref,
                    trip_id=tr.id,
                    call_id=sc.id,
                    pickup_local_date=c_dt.date(),
                    arrival_at=c_dt.astimezone(timezone.utc),
                    departure_at=(c_dt + timedelta(minutes=10 if 0 < ci < len(calls) - 1 else 0)).astimezone(timezone.utc),
                )
            )
        await db.flush()
        created_trips.append(serialize_model(tr))

    await db.commit()
    return {"operating_dates": [d.isoformat() for d in dates], "count": len(created_trips), "trips": created_trips}


@router.get("/trips/search")
async def search_published_trips(
    origin: str = Query(..., description="Station code, station UUID, or stop_call UUID"),
    destination: str = Query(..., description="Station code, station UUID, or stop_call UUID"),
    service_date: date = Query(..., alias="date"),
    travelers: int = Query(default=1, ge=1, le=50),
    operator_code: str | None = Query(default=None),
    ctx: PrincipalContext | None = Depends(get_optional_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-SCH-017 (FR-033, AC-033, SEC-15): Public departure search by pickup-local date without occupant PII."""
    tid = await resolve_public_tenant_id(db, ctx, operator_code)
    op = (await db.execute(select(Operator).where(Operator.id == tid))).scalar_one()

    stations = (await db.execute(select(Station).where(Station.tenant_id == tid))).scalars().all()
    st_by_id = {s.id: s for s in stations}
    st_by_code = {s.code.upper(): s for s in stations}

    trips = (
        await db.execute(
            select(Trip).where(
                Trip.tenant_id == tid,
                Trip.status == "published",
                Trip.vehicle_id.is_not(None),
            )
        )
    ).scalars().all()

    results: list[dict[str, Any]] = []
    for tr in trips:
        calls = await get_ordered_route_calls(db, tr.route_id)
        tcs = {
            tc.call_id: tc
            for tc in (await db.execute(select(TripCall).where(TripCall.trip_id == tr.id))).scalars().all()
        }

        # Match origin & destination stop occurrences (supporting loop routes with specific stop_call UUID or station code)
        orig_candidates: list[StopCall] = []
        dest_candidates: list[StopCall] = []
        for c in calls:
            st = st_by_id.get(c.station_id)
            if str(c.id) == origin or str(c.station_id) == origin or (st and st.code.upper() == origin.strip().upper()):
                if c.pickup:
                    orig_candidates.append(c)
            if str(c.id) == destination or str(c.station_id) == destination or (st and st.code.upper() == destination.strip().upper()):
                if c.dropoff:
                    dest_candidates.append(c)

        matched_pair: tuple[StopCall, StopCall] | None = None
        for oc in orig_candidates:
            tc_o = tcs.get(oc.id)
            if not tc_o or tc_o.pickup_local_date != service_date:
                continue
            for dc in dest_candidates:
                if oc.ordinal < dc.ordinal and dc.id in tcs:
                    matched_pair = (oc, dc)
                    break
            if matched_pair:
                break

        if not matched_pair:
            continue

        oc, dc = matched_pair
        tc_o = tcs[oc.id]
        tc_d = tcs[dc.id]
        _, _, req_legs = await resolve_call_ordinals(db, tr.route_id, oc.id, dc.id)

        # Count available seats across all required legs
        seats = (
            await db.execute(select(Seat).where(Seat.layout_id == tr.layout_id, Seat.sellable.is_(True)))
        ).scalars().all()
        inv_cells = (
            await db.execute(
                select(LegInventory).where(
                    LegInventory.trip_id == tr.id,
                    LegInventory.leg_no.in_(req_legs),
                )
            )
        ).scalars().all()
        now = utc_now()
        holds_map: dict[uuid.UUID, Hold] = {}
        hold_ids = {c.hold_id for c in inv_cells if c.hold_id}
        if hold_ids:
            for h in (await db.execute(select(Hold).where(Hold.id.in_(hold_ids)))).scalars().all():
                holds_map[h.id] = h

        cell_state: dict[tuple[uuid.UUID, int], str] = {}
        for c in inv_cells:
            st_code = c.state_code
            if st_code == "held" and c.hold_id:
                h_obj = holds_map.get(c.hold_id)
                if not h_obj or h_obj.status in ("expired", "released") or (ensure_utc(h_obj.expires_at) or now) <= now:
                    st_code = "free"
            cell_state[(c.seat_id, c.leg_no)] = st_code

        free_seats = sum(
            1
            for s in seats
            if all(cell_state.get((s.id, ln), "free") == "free" for ln in req_legs)
        )
        if free_seats < travelers:
            continue

        # Starting fare
        fares = (
            await db.execute(
                select(FareRule).where(
                    FareRule.tenant_id == tid,
                    FareRule.route_id == tr.route_id,
                    FareRule.start_call_id == oc.id,
                    FareRule.end_call_id == dc.id,
                    FareRule.valid_from <= tr.service_date,
                )
            )
        ).scalars().all()
        min_fare = min((f.fare for f in fares), default=Decimal("12.00"))
        fare_curr = fares[0].currency if fares else op.base_currency

        st_orig = st_by_id[oc.station_id]
        st_dest = st_by_id[dc.station_id]
        tz_o = ZoneInfo(st_orig.zone or settings.DEFAULT_TIMEZONE)
        tz_d = ZoneInfo(st_dest.zone or settings.DEFAULT_TIMEZONE)
        dep_utc = ensure_utc(tc_o.departure_at) or now
        rev_dep_utc = ensure_utc(tc_o.revised_departure) if tc_o.revised_departure else None
        arr_utc = ensure_utc(tc_d.arrival_at) or now
        duration_mins = max(int((arr_utc - (rev_dep_utc or dep_utc)).total_seconds() // 60), 0)
        route = (await db.execute(select(Route).where(Route.id == tr.route_id))).scalar_one()

        results.append(
            {
                "trip_id": str(tr.id),
                "service_code": tr.service_code,
                "origin_service_date": tr.service_date.isoformat(),
                "pickup_local_date": tc_o.pickup_local_date.isoformat(),
                "arrival_local_date": arr_utc.astimezone(tz_d).date().isoformat(),
                "route_id": str(route.id),
                "route_code": route.route_code,
                "route_name": route.display_name or route.route_code,
                "from_call_id": str(oc.id),
                "from_ordinal": oc.ordinal,
                "from_station_code": st_orig.code,
                "from_station_name": st_orig.display_name,
                "from_station_name_km": st_orig.display_name_km,
                "from_boarding_address": st_orig.boarding_address,
                "to_call_id": str(dc.id),
                "to_ordinal": dc.ordinal,
                "to_station_code": st_dest.code,
                "to_station_name": st_dest.display_name,
                "to_station_name_km": st_dest.display_name_km,
                "departure_at": dep_utc.isoformat(),
                "revised_departure_at": rev_dep_utc.isoformat() if rev_dep_utc else None,
                "boarding_local_time": dep_utc.astimezone(tz_o).strftime("%H:%M"),
                "revised_boarding_local_time": rev_dep_utc.astimezone(tz_o).strftime("%H:%M") if rev_dep_utc else None,
                "arrival_at": arr_utc.isoformat(),
                "arrival_local_time": arr_utc.astimezone(tz_d).strftime("%H:%M"),
                "duration_minutes": duration_mins,
                "available_seats": free_seats,
                "total_seats": len(seats),
                "currency": fare_curr,
                "starting_fare": str(Decimal(str(min_fare)).quantize(Decimal("0.01"))),
                "exchange_rate_khr": str(Decimal(str(op.exchange_rate_khr)).quantize(Decimal("0.01"))),
                "sales_enabled": op.sales_enabled and not tr.sales_paused,
            }
        )

    results.sort(key=lambda r: r["departure_at"])
    return {"items": results, "total": len(results)}


@router.get("/trips/{id}/availability")
async def get_trip_availability(
    id: uuid.UUID,
    from_call_id: uuid.UUID | None = Query(default=None),
    to_call_id: uuid.UUID | None = Query(default=None),
    operator_code: str | None = Query(default=None),
    ctx: PrincipalContext | None = Depends(get_optional_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-SCH-019 (FR-034, AC-034, NFR-21, NFR-22, SEC-15): Accessible seat list AND seat grid with zero occupant PII."""
    tid = await resolve_public_tenant_id(db, ctx, operator_code)
    tr = (await db.execute(select(Trip).where(Trip.id == id, Trip.tenant_id == tid))).scalar_one_or_none()
    if not tr:
        raise not_found("TRIP_NOT_FOUND", "Trip not found")

    calls = await get_ordered_route_calls(db, tr.route_id)
    f_id = from_call_id or calls[0].id
    t_id = to_call_id or calls[-1].id
    _, _, req_legs = await resolve_call_ordinals(db, tr.route_id, f_id, t_id)

    layout = (await db.execute(select(Layout).where(Layout.id == tr.layout_id))).scalar_one()
    seats = (
        await db.execute(
            select(Seat)
            .where(Seat.layout_id == layout.id, Seat.sellable.is_(True))
            .order_by(Seat.deck.asc(), Seat.row_no.asc(), Seat.col_no.asc())
        )
    ).scalars().all()
    inv_cells = (
        await db.execute(
            select(LegInventory).where(LegInventory.trip_id == tr.id, LegInventory.leg_no.in_(req_legs))
        )
    ).scalars().all()
    now = utc_now()
    hold_ids = {c.hold_id for c in inv_cells if c.hold_id}
    holds_map = {
        h.id: h
        for h in ((await db.execute(select(Hold).where(Hold.id.in_(hold_ids)))).scalars().all() if hold_ids else [])
    }

    by_seat: dict[uuid.UUID, list[str]] = {}
    for c in inv_cells:
        st_code = c.state_code
        if st_code == "held" and c.hold_id:
            h_obj = holds_map.get(c.hold_id)
            if not h_obj or h_obj.status in ("expired", "released") or (ensure_utc(h_obj.expires_at) or now) <= now:
                st_code = "free"
        by_seat.setdefault(c.seat_id, []).append(st_code)

    seat_list: list[dict[str, Any]] = []
    seat_by_pos: dict[tuple[int, int, int], dict[str, Any]] = {}
    summary = {"free": 0, "held": 0, "sold": 0, "blocked": 0}

    for s in seats:
        states = by_seat.get(s.id, ["free"])
        if "blocked" in states:
            agg_state = "blocked"
        elif "sold" in states:
            agg_state = "sold"
        elif "held" in states:
            agg_state = "held"
        else:
            agg_state = "free"
        summary[agg_state] += 1
        item = {
            "seat_id": str(s.id),
            "seat_label": s.seat_label,
            "deck": s.deck,
            "row_no": s.row_no,
            "col_no": s.col_no,
            "seat_class": s.seat_class,
            "accessibility_features": s.accessibility_features,
            "state": agg_state,
            "selectable": agg_state == "free",
        }
        seat_list.append(item)
        seat_by_pos[(s.deck, s.row_no, s.col_no)] = item

    # Build grid combining sellable seats with non-selectable aisle/driver cells (FR-019)
    raw_cells = layout.layout_cells if isinstance(layout.layout_cells, list) else []
    seat_grid: list[dict[str, Any]] = []
    if raw_cells:
        for rc in raw_cells:
            pos = (int(rc.get("deck", 1)), int(rc.get("row", 0)), int(rc.get("col", 1)))
            if rc.get("kind") == "seat" and pos in seat_by_pos:
                seat_grid.append({"kind": "seat", **seat_by_pos[pos]})
            else:
                seat_grid.append(
                    {
                        "kind": rc.get("kind", "aisle"),
                        "deck": pos[0],
                        "row_no": pos[1],
                        "col_no": pos[2],
                        "label": rc.get("label", ""),
                        "selectable": False,
                    }
                )
    else:
        seat_grid = [{"kind": "seat", **s} for s in seat_list]

    return {
        "trip_id": str(tr.id),
        "service_code": tr.service_code,
        "layout_id": str(layout.id),
        "layout_code": layout.layout_code,
        "layout_revision": layout.revision,
        "from_call_id": str(f_id),
        "to_call_id": str(t_id),
        "legs": req_legs,
        "summary": summary,
        "seat_list": seat_list,
        "seat_grid": seat_grid,
    }


@router.post("/trips/{id}/publish")
async def publish_trip_endpoint(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("sch.trips:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-SCH-015 (FR-029..FR-032): Publish validated departure."""
    tr = (
        await db.execute(select(Trip).where(Trip.id == id, Trip.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not tr:
        raise not_found("TRIP_NOT_FOUND", "Trip not found")
    assert_row_version(tr, payload.get("row_version"))
    await publish_trip_service(db, ctx.tenant_id, ctx.actor_ref, tr)
    await db.commit()
    return serialize_model(tr)


@router.post("/trips/{id}/cancel")
async def cancel_trip_endpoint(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: PrincipalContext = Depends(require_permission("sch.trips:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-SCH-016: Cancel departure, pause sales, and open disruption incident if seats were sold."""
    op_key = idempotency_key or payload.get("operation_key")
    cached = await check_idempotency(db, ctx.tenant_id, f"trip_cancel:{id}", op_key, payload)
    if cached:
        return cached

    tr = (
        await db.execute(select(Trip).where(Trip.id == id, Trip.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not tr:
        raise not_found("TRIP_NOT_FOUND", "Trip not found")
    assert_row_version(tr, payload.get("row_version"))
    transition_doc_status(tr, "cancelled")
    tr.sales_paused = True
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "TRIP_CANCELLED", f"trip:{tr.id}", str(payload.get("reason") or "Cancelled")
    )
    res = serialize_model(tr)
    await save_idempotency(db, ctx.tenant_id, ctx.actor_ref, f"trip_cancel:{id}", op_key, payload, 200, res)
    await db.commit()
    return res


@router.post("/quotes/price")
async def price_quote_endpoint(
    request: Request,
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext | None = Depends(get_optional_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-FAR-018 (FR-035..FR-043): Price itinerary, traveler mix, promo, fees, currency, and expiry."""
    tid = await resolve_public_tenant_id(db, ctx, payload.get("operator_code"))
    actor = ctx.actor_ref if ctx else "public:quoter"
    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    quote = await create_price_quote(
        db,
        tid,
        actor,
        trip_id=uuid.UUID(str(payload["trip_id"])),
        from_call_id=uuid.UUID(str(payload["from_call_id"])),
        to_call_id=uuid.UUID(str(payload["to_call_id"])),
        traveler_count=int(payload.get("traveler_count", 1)),
        seat_class=str(payload.get("seat_class") or "STANDARD"),
        currency=str(payload.get("currency") or "USD"),
        promo_code=payload.get("promo_code"),
        traveler_categories=payload.get("traveler_categories"),
        now=eff_now,
    )
    await db.commit()
    return serialize_model(quote)


@router.post("/holds/acquire", status_code=201)
async def acquire_hold_endpoint(
    request: Request,
    payload: dict[str, Any] = Body(...),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: PrincipalContext = Depends(require_permission("inv.holds:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-INV-007 (FR-044..FR-051): Atomically claim all requested seat-legs until authoritative server expiry."""
    op_key = idempotency_key or payload.get("operation_key")
    cached = await check_idempotency(db, ctx.tenant_id, "holds_acquire", op_key, payload)
    if cached:
        return cached

    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    owner_kind = (
        "counter"
        if ctx.principal_type == "staff"
        else ("guest" if ctx.principal_type == "guest" else "passenger")
    )
    owner_ref = str(ctx.checkout_ref or ctx.actor_ref)
    hold = await acquire_seat_hold(
        db,
        ctx.tenant_id,
        ctx.actor_ref,
        owner_ref=owner_ref,
        owner_kind=owner_kind,
        trip_id=uuid.UUID(str(payload["trip_id"])),
        quote_id=uuid.UUID(str(payload["quote_id"])),
        selections=list(payload.get("selections") or []),
        layout_revision=payload.get("layout_revision"),
        operation_key=op_key,
        now=eff_now,
    )
    items = (await db.execute(select(HoldItem).where(HoldItem.hold_id == hold.id))).scalars().all()
    quote = (await db.execute(select(Quote).where(Quote.id == hold.quote_id))).scalar_one()
    res = {
        **serialize_model(hold),
        "quoted_amount": str(Decimal(str(quote.amount)).quantize(Decimal("0.01"))),
        "currency": quote.currency,
        "items": [serialize_model(i) for i in items],
    }
    await save_idempotency(db, ctx.tenant_id, ctx.actor_ref, "holds_acquire", op_key, payload, 201, res)
    await db.commit()
    return res


@router.post("/holds/{id}/release")
async def release_hold_endpoint(
    id: uuid.UUID,
    request: Request,
    payload: dict[str, Any] = Body(default={}),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: PrincipalContext = Depends(require_permission("inv.holds:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-INV-005 (FR-050, FR-051): Release active hold and append release events."""
    op_key = idempotency_key or payload.get("operation_key")
    cached = await check_idempotency(db, ctx.tenant_id, f"hold_release:{id}", op_key, payload)
    if cached:
        return cached

    hold = (
        await db.execute(select(Hold).where(Hold.id == id, Hold.tenant_id == ctx.tenant_id).with_for_update())
    ).scalar_one_or_none()
    if not hold:
        raise not_found("HOLD_NOT_FOUND", "Hold not found")
    assert_row_version(hold, payload.get("row_version"))
    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    await release_or_expire_hold(db, ctx.tenant_id, ctx.actor_ref, hold, "released", eff_now)
    res = serialize_model(hold)
    await save_idempotency(db, ctx.tenant_id, ctx.actor_ref, f"hold_release:{id}", op_key, payload, 200, res)
    await db.commit()
    return res


@router.post("/holds/{id}/expire")
async def expire_hold_endpoint(
    id: uuid.UUID,
    request: Request,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("inv.holds:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-INV-006 (FR-047, FR-051): Authoritative expiry releasing only inventory still owned by this hold."""
    hold = (
        await db.execute(select(Hold).where(Hold.id == id, Hold.tenant_id == ctx.tenant_id).with_for_update())
    ).scalar_one_or_none()
    if not hold:
        raise not_found("HOLD_NOT_FOUND", "Hold not found")
    assert_row_version(hold, payload.get("row_version"))
    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    await release_or_expire_hold(db, ctx.tenant_id, ctx.actor_ref, hold, "expired", eff_now)
    await db.commit()
    return serialize_model(hold)
