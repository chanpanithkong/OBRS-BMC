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
from app.core.exceptions import ApiException, conflict, not_found, unprocessable
from app.core.security import ensure_utc, utc_now
from app.models import (
    Booking,
    BookingItem,
    Calendar,
    Distance,
    FareRule,
    Hold,
    HoldItem,
    Layout,
    LegInventory,
    Operator,
    Promotion,
    Quote,
    Restriction,
    Route,
    Seat,
    Station,
    StopCall,
    TaxRule,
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
from app.core.ownership import assert_hold_access
from app.services.change_service import cancel_departure
from app.services.domain_service import (
    acquire_seat_hold,
    create_price_quote,
    generate_calendar_dates,
    get_ordered_route_calls,
    publish_trip_service,
    release_or_expire_hold,
    resolve_call_ordinals,
    select_effective_fare,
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


@router.get("/public/operators")
async def list_public_operators(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The companies to choose from when signing in."""
    rows = (await db.execute(select(Operator).order_by(Operator.operator_code.asc()))).scalars().all()
    return {
        "items": [
            {"operator_code": o.operator_code, "display_name": o.display_name, "display_name_km": o.display_name_km}
            for o in rows
        ]
    }


@router.get("/public/storefront")
async def get_public_storefront(
    operator_code: str | None = Query(default=None),
    ctx: PrincipalContext | None = Depends(get_optional_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Live storefront aggregation derived from Admin stations, published routes, trips, fares, and promos."""
    tid = await resolve_public_tenant_id(db, ctx, operator_code)
    op = (await db.execute(select(Operator).where(Operator.id == tid))).scalar_one()
    rate = Decimal(str(op.exchange_rate_khr or 4000))
    now = utc_now()
    today_local = now.astimezone(ZoneInfo(op.default_zone or settings.DEFAULT_TIMEZONE)).date()

    stations = (
        await db.execute(
            select(Station)
            .where(Station.tenant_id == tid, Station.retired.is_(False))
            .order_by(Station.code.asc())
        )
    ).scalars().all()
    st_by_id = {s.id: s for s in stations}

    routes = (
        await db.execute(
            select(Route)
            .where(Route.tenant_id == tid, Route.active.is_(True))
            .order_by(Route.route_code.asc(), Route.revision.desc())
        )
    ).scalars().all()

    # Keep latest active revision per route_code
    latest_routes: list[Route] = []
    seen_codes: set[str] = set()
    for rt in routes:
        if rt.route_code not in seen_codes:
            seen_codes.add(rt.route_code)
            latest_routes.append(rt)

    all_calls = (
        await db.execute(
            select(StopCall)
            .where(StopCall.tenant_id == tid)
            .order_by(StopCall.ordinal.asc())
        )
    ).scalars().all()
    calls_by_route: dict[uuid.UUID, list[StopCall]] = {}
    for c in all_calls:
        calls_by_route.setdefault(c.route_id, []).append(c)

    all_dists = (await db.execute(select(Distance).where(Distance.tenant_id == tid))).scalars().all()
    dist_map: dict[tuple[uuid.UUID, uuid.UUID], Decimal] = {
        (d.start_call_id, d.end_call_id): Decimal(str(d.distance_km)) for d in all_dists
    }

    all_fares = (
        await db.execute(
            select(FareRule)
            .where(FareRule.tenant_id == tid, FareRule.valid_from <= today_local + timedelta(days=30))
            .order_by(FareRule.priority.desc(), FareRule.fare.asc())
        )
    ).scalars().all()

    promos = (
        await db.execute(
            select(Promotion)
            .where(
                Promotion.tenant_id == tid,
                Promotion.valid_to >= now,
                Promotion.redeemed_count < Promotion.max_uses,
            )
            .order_by(Promotion.discount.desc())
        )
    ).scalars().all()
    top_promo = promos[0] if promos else None

    upcoming_trips = (
        await db.execute(
            select(Trip)
            .where(
                Trip.tenant_id == tid,
                Trip.status.in_(["published", "boarding"]),
                Trip.service_date >= today_local,
                Trip.sales_paused.is_(False),
            )
            .order_by(Trip.service_date.asc(), Trip.scheduled_start.asc())
        )
    ).scalars().all()

    trip_ids = [t.id for t in upcoming_trips]
    tcs_by_trip: dict[uuid.UUID, dict[uuid.UUID, TripCall]] = {}
    inv_by_trip: dict[uuid.UUID, list[LegInventory]] = {}
    seats_by_layout: dict[uuid.UUID, list[Seat]] = {}
    holds_map: dict[uuid.UUID, Hold] = {}

    if trip_ids:
        tcs = (await db.execute(select(TripCall).where(TripCall.trip_id.in_(trip_ids)))).scalars().all()
        for tc in tcs:
            tcs_by_trip.setdefault(tc.trip_id, {})[tc.call_id] = tc

        invs = (await db.execute(select(LegInventory).where(LegInventory.trip_id.in_(trip_ids)))).scalars().all()
        hold_ids = {c.hold_id for c in invs if c.hold_id}
        if hold_ids:
            for h in (await db.execute(select(Hold).where(Hold.id.in_(hold_ids)))).scalars().all():
                holds_map[h.id] = h
        for c in invs:
            inv_by_trip.setdefault(c.trip_id, []).append(c)

        layout_ids = list({t.layout_id for t in upcoming_trips})
        all_seats = (
            await db.execute(select(Seat).where(Seat.layout_id.in_(layout_ids), Seat.sellable.is_(True)))
        ).scalars().all()
        for s in all_seats:
            seats_by_layout.setdefault(s.layout_id, []).append(s)

    # Real historical + active booking popularity per route_id (no traveler PII exposed)
    trip_to_route: dict[uuid.UUID, uuid.UUID] = {}
    for tr_row in (await db.execute(select(Trip.id, Trip.route_id).where(Trip.tenant_id == tid))).all():
        trip_to_route[tr_row[0]] = tr_row[1]

    route_bookings: dict[uuid.UUID, int] = {}
    bk_rows = (
        await db.execute(
            select(BookingItem.trip_id)
            .join(Booking, Booking.id == BookingItem.booking_id)
            .where(BookingItem.tenant_id == tid, Booking.status.in_(["confirmed", "completed"]))
        )
    ).all()
    for (tr_id,) in bk_rows:
        r_id = trip_to_route.get(tr_id)
        if r_id:
            route_bookings[r_id] = route_bookings.get(r_id, 0) + 1

    # Helper: best fare & seats available for a trip/segment
    def _segment_fares(
        route_id: uuid.UUID, from_call_id: uuid.UUID, to_call_id: uuid.UUID
    ) -> tuple[Decimal | None, Decimal | None]:
        seg = [
            f
            for f in all_fares
            if f.route_id == route_id and f.start_call_id == from_call_id and f.end_call_id == to_call_id
        ]
        std = [Decimal(str(f.fare)) for f in seg if str(f.seat_class).upper() == "STANDARD"]
        vip = [Decimal(str(f.fare)) for f in seg if str(f.seat_class).upper() == "VIP"]
        all_vals = [Decimal(str(f.fare)) for f in seg]
        min_std = min(std) if std else (min(all_vals) if all_vals else None)
        min_vip = min(vip) if vip else None
        return min_std, min_vip

    def _free_seats_count(tr: Trip, from_ord: int, to_ord: int) -> int:
        req_legs = set(range(from_ord, to_ord))
        seats = seats_by_layout.get(tr.layout_id, [])
        cells = inv_by_trip.get(tr.id, [])
        cell_state: dict[tuple[uuid.UUID, int], str] = {}
        for c in cells:
            if c.leg_no not in req_legs:
                continue
            st_code = c.state_code
            if st_code == "held" and c.hold_id:
                h_obj = holds_map.get(c.hold_id)
                if not h_obj or h_obj.status in ("expired", "released") or (ensure_utc(h_obj.expires_at) or now) <= now:
                    st_code = "free"
            cell_state[(c.seat_id, c.leg_no)] = st_code
        return sum(1 for s in seats if all(cell_state.get((s.id, ln), "free") == "free" for ln in req_legs))

    corridors: list[dict[str, Any]] = []
    flash_deals: list[dict[str, Any]] = []
    dest_stats: dict[str, dict[str, Any]] = {}
    seen_corridor_pairs: set[tuple[str, str]] = set()
    seen_deal_keys: set[tuple[uuid.UUID, uuid.UUID, uuid.UUID]] = set()

    trips_by_route: dict[uuid.UUID, list[Trip]] = {}
    for tr in upcoming_trips:
        trips_by_route.setdefault(tr.route_id, []).append(tr)

    for rt in latest_routes:
        sc_list = calls_by_route.get(rt.id, [])
        r_trips = trips_by_route.get(rt.id, [])
        for i, oc in enumerate(sc_list):
            if not oc.pickup or oc.station_id not in st_by_id:
                continue
            st_o = st_by_id[oc.station_id]
            for dc in sc_list[i + 1 :]:
                if not dc.dropoff or dc.station_id not in st_by_id:
                    continue
                st_d = st_by_id[dc.station_id]
                if st_o.id == st_d.id:
                    continue

                min_fare, vip_fare = _segment_fares(rt.id, oc.id, dc.id)
                if min_fare is None:
                    continue  # no published fare means the segment cannot be sold, so it is not advertised
                # Compute duration from next upcoming trip if available, else estimate from leg distance
                duration_mins = 0
                next_pickup = None
                for tr in r_trips:
                    tc_map = tcs_by_trip.get(tr.id, {})
                    tc_o = tc_map.get(oc.id)
                    tc_d = tc_map.get(dc.id)
                    if tc_o and tc_d:
                        dep_u = ensure_utc(tc_o.revised_departure or tc_o.departure_at)
                        arr_u = ensure_utc(tc_d.arrival_at)
                        if dep_u and arr_u and arr_u > dep_u:
                            duration_mins = int((arr_u - dep_u).total_seconds() // 60)
                            next_pickup = tc_o.pickup_local_date.isoformat()
                            break
                if duration_mins <= 0:
                    total_km = Decimal("0")
                    for k in range(i, sc_list.index(dc)):
                        total_km += dist_map.get((sc_list[k].id, sc_list[k + 1].id), Decimal("0"))
                    duration_mins = max(int((total_km / Decimal("65")) * Decimal("60")), 60) if total_km > 0 else 180

                is_cross_border = (
                    (st_o.zone or "Asia/Phnom_Penh") != "Asia/Phnom_Penh"
                    or (st_d.zone or "Asia/Phnom_Penh") != "Asia/Phnom_Penh"
                )
                pair_key = (st_o.code, st_d.code)
                if pair_key not in seen_corridor_pairs:
                    seen_corridor_pairs.add(pair_key)
                    corridors.append(
                        {
                            "route_id": str(rt.id),
                            "route_code": rt.route_code,
                            "origin_code": st_o.code,
                            "origin_name": st_o.display_name,
                            "origin_name_km": st_o.display_name_km,
                            "dest_code": st_d.code,
                            "dest_name": st_d.display_name,
                            "dest_name_km": st_d.display_name_km,
                            "duration_minutes": duration_mins,
                            "starting_fare_usd": str(min_fare.quantize(Decimal("0.01"))),
                            "starting_fare_khr": str((min_fare * rate).quantize(Decimal("1"))),
                            "vip_fare_usd": str(vip_fare.quantize(Decimal("0.01"))) if vip_fare is not None else None,
                            "upcoming_trip_count": len(r_trips),
                            "next_pickup_date": next_pickup,
                            "is_cross_border": is_cross_border,
                            "is_full_corridor": oc.ordinal == sc_list[0].ordinal and dc.ordinal == sc_list[-1].ordinal,
                        }
                    )

                # Aggregate Trending Destination metrics for st_d (align fare & duration with primary_origin_code)
                d_entry = dest_stats.get(st_d.code)
                score = len(r_trips) * 3 + route_bookings.get(rt.id, 0) + (2 if oc.ordinal == 1 else 0)
                if not d_entry:
                    dest_stats[st_d.code] = {
                        "dest_code": st_d.code,
                        "display_name": st_d.display_name,
                        "display_name_km": st_d.display_name_km,
                        "boarding_address": st_d.boarding_address,
                        "primary_origin_code": st_o.code,
                        "from_usd": min_fare,
                        "duration_minutes": duration_mins,
                        "upcoming_trips": len(r_trips),
                        "popularity_score": score,
                        "is_cross_border": is_cross_border,
                    }
                else:
                    if oc.ordinal == 1:
                        d_entry["primary_origin_code"] = st_o.code
                        d_entry["from_usd"] = min_fare
                        d_entry["duration_minutes"] = duration_mins
                    elif d_entry["primary_origin_code"] == st_o.code and min_fare < d_entry["from_usd"]:
                        d_entry["from_usd"] = min_fare
                    d_entry["upcoming_trips"] = max(d_entry["upcoming_trips"], len(r_trips))
                    d_entry["popularity_score"] += score

                # Candidate Flash Deals from live upcoming trips
                for tr in r_trips[:3]:
                    deal_key = (tr.id, oc.id, dc.id)
                    if deal_key in seen_deal_keys:
                        continue
                    tc_map = tcs_by_trip.get(tr.id, {})
                    tc_o = tc_map.get(oc.id)
                    tc_d = tc_map.get(dc.id)
                    if not tc_o or not tc_d:
                        continue
                    free_seats = _free_seats_count(tr, oc.ordinal, dc.ordinal)
                    if free_seats < 1:
                        continue
                    seen_deal_keys.add(deal_key)
                    tz_o = ZoneInfo(st_o.zone or settings.DEFAULT_TIMEZONE)
                    dep_u = ensure_utc(tc_o.revised_departure or tc_o.departure_at) or now
                    if dep_u <= now:
                        continue  # this bus has left; its seats can no longer be bought
                    promo_disc = Decimal(str(top_promo.discount)) if top_promo else Decimal("0.00")
                    sale_usd = max(min_fare - promo_disc, Decimal("1.00"))
                    orig_usd = min_fare if promo_disc > 0 else min_fare
                    flash_deals.append(
                        {
                            "id": f"{tr.id}-{oc.ordinal}-{dc.ordinal}",
                            "trip_id": str(tr.id),
                            "from_call_id": str(oc.id),
                            "to_call_id": str(dc.id),
                            "service_code": tr.service_code,
                            "route_title": f"{st_o.display_name} to {st_d.display_name}",
                            "origin_code": st_o.code,
                            "origin_name": st_o.display_name,
                            "origin_name_km": st_o.display_name_km,
                            "dest_code": st_d.code,
                            "dest_name": st_d.display_name,
                            "dest_name_km": st_d.display_name_km,
                            "corridor_badge": f"{st_o.code} → {st_d.code}",
                            "pickup_date": tc_o.pickup_local_date.isoformat(),
                            "departure_local_time": dep_u.astimezone(tz_o).strftime("%H:%M"),
                            "valid_until": top_promo.valid_to.date().isoformat() if top_promo else (today_local + timedelta(days=30)).isoformat(),
                            "promo_code": top_promo.promo_code if top_promo else None,
                            "orig_usd": float(orig_usd.quantize(Decimal("0.01"))),
                            "sale_usd": float(sale_usd.quantize(Decimal("0.01"))),
                            "available_seats": free_seats,
                            "is_full_corridor": oc.ordinal == sc_list[0].ordinal and dc.ordinal == sc_list[-1].ordinal,
                        }
                    )

    # Sort flash deals: prefer full-corridor express departures with soonest dates & most open seats
    flash_deals.sort(key=lambda d: (not d["is_full_corridor"], d["pickup_date"], d["departure_local_time"]))

    trending_destinations = sorted(
        [
            {
                **v,
                "from_usd": float(Decimal(str(v["from_usd"])).quantize(Decimal("0.01"))),
                "from_khr": float((Decimal(str(v["from_usd"])) * rate).quantize(Decimal("1"))),
            }
            for v in dest_stats.values()
        ],
        key=lambda x: (-x["popularity_score"], x["from_usd"]),
    )

    corridors.sort(key=lambda c: (c["is_cross_border"], not c["is_full_corridor"], -c["upcoming_trip_count"]))

    return {
        "operator": serialize_model(op),
        "stations": [serialize_model(s) for s in stations],
        "active_promo": serialize_model(top_promo) if top_promo else None,
        "flash_deals": flash_deals[:4],
        "trending_destinations": trending_destinations,
        "corridors": corridors,
    }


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
                Trip.id.in_(
                    select(TripCall.trip_id).where(
                        TripCall.tenant_id == tid, TripCall.pickup_local_date == service_date
                    )
                ),
            )
        )
    ).scalars().all()

    search_now = utc_now()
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
            leaves_at = ensure_utc(tc_o.revised_departure or tc_o.departure_at)
            if leaves_at and leaves_at <= search_now:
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
        if not fares:
            continue  # FR-035: without an effective fare this segment cannot be quoted or sold
        fare_curr = op.base_currency if any(f.currency == op.base_currency for f in fares) else fares[0].currency
        min_fare = min(f.fare for f in fares if f.currency == fare_curr)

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

    # A class without a published fare for this segment cannot be sold, so its seats are not selectable
    op = (await db.execute(select(Operator).where(Operator.id == tid))).scalar_one()
    currencies = set(
        (
            await db.execute(
                select(FareRule.currency).where(
                    FareRule.tenant_id == tid,
                    FareRule.route_id == tr.route_id,
                    FareRule.start_call_id == f_id,
                    FareRule.end_call_id == t_id,
                    FareRule.valid_from <= tr.service_date,
                )
            )
        ).scalars().all()
    )
    fare_currency = op.base_currency if not currencies or op.base_currency in currencies else sorted(currencies)[0]
    class_fares: dict[str, str] = {}
    for seat_class in {str(s.seat_class).upper() for s in seats}:
        try:
            rule = await select_effective_fare(
                db, tid, tr.route_id, f_id, t_id, seat_class, tr.service_date, fare_currency
            )
        except ApiException:
            continue
        class_fares[seat_class] = str(Decimal(str(rule.fare)).quantize(Decimal("0.01")))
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
            "fare": class_fares.get(str(s.seat_class).upper()),
            "priced": str(s.seat_class).upper() in class_fares,
            "selectable": agg_state == "free" and str(s.seat_class).upper() in class_fares,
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
        "currency": fare_currency,
        "fares": class_fares,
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
    incident, cases = await cancel_departure(
        db, ctx.tenant_id, ctx.actor_ref, tr, utc_now(), str(payload.get("reason") or "Departure cancelled")
    )
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "TRIP_CANCELLED", f"trip:{tr.id}", str(payload.get("reason") or "Cancelled")
    )
    res = {
        **serialize_model(tr),
        "incident_id": str(incident.id) if incident else None,
        "reaccommodation_count": len(cases),
    }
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
        seat_classes=payload.get("seat_classes") or None,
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
    cached = await check_idempotency(db, ctx.tenant_id, f"holds_acquire:{ctx.actor_ref}", op_key, payload)
    if cached:
        return cached

    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    owner_kind = (
        "counter"
        if ctx.principal_type == "staff"
        else ("guest" if ctx.principal_type == "guest" else "passenger")
    )
    # The session reference survives the moment a guest's checkout scope is replaced by their booking
    owner_ref = ctx.actor_ref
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
    await save_idempotency(db, ctx.tenant_id, ctx.actor_ref, f"holds_acquire:{ctx.actor_ref}", op_key, payload, 201, res)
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
    hold = (
        await db.execute(select(Hold).where(Hold.id == id, Hold.tenant_id == ctx.tenant_id).with_for_update())
    ).scalar_one_or_none()
    assert_hold_access(ctx, hold)
    op_key = idempotency_key or payload.get("operation_key")
    cached = await check_idempotency(db, ctx.tenant_id, f"hold_release:{id}", op_key, payload)
    if cached:
        return cached
    assert_row_version(hold, payload.get("row_version"))
    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    await release_or_expire_hold(db, ctx.tenant_id, ctx.actor_ref, hold, "released", eff_now)
    await record_audit_event(db, ctx.tenant_id, ctx.actor_ref, "HOLD_RELEASED", f"hold:{hold.id}")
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
    assert_hold_access(ctx, hold)
    assert_row_version(hold, payload.get("row_version"))
    eff_now = getattr(request.state, "effective_now", None) or utc_now()
    if ctx.role_code != "SYS" and (ensure_utc(hold.expires_at) or eff_now) > eff_now:
        raise conflict("HOLD_NOT_EXPIRED", "This hold is still valid; release it instead")
    await release_or_expire_hold(db, ctx.tenant_id, ctx.actor_ref, hold, "expired", eff_now)
    await record_audit_event(db, ctx.tenant_id, ctx.actor_ref, "HOLD_EXPIRED", f"hold:{hold.id}")
    await db.commit()
    return serialize_model(hold)


# --- SRS Section 10: Effective-dated Tax Rate History ---
@router.get("/tax-rules")
async def list_tax_rules(
    ctx: PrincipalContext = Depends(require_permission("far.fee_rules:V")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(TaxRule)
            .where(TaxRule.tenant_id == ctx.tenant_id)
            .order_by(TaxRule.effective_from.desc())
        )
    ).scalars().all()
    return {"items": [serialize_model(r) for r in rows], "total": len(rows)}


@router.post("/tax-rules", status_code=201)
async def create_tax_rule(
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(require_permission("far.fee_rules:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        eff_from = date.fromisoformat(str(payload["effective_from"])[:10])
        eff_to = date.fromisoformat(str(payload["effective_to"])[:10]) if payload.get("effective_to") else None
        rate_pct = Decimal(str(payload.get("rate_pct", "0")))
    except (KeyError, ValueError, Exception) as exc:
        raise unprocessable("INVALID_TAX_RULE", f"Invalid tax rule payload: {exc}")
    if rate_pct < Decimal("0") or rate_pct > Decimal("100"):
        raise unprocessable("INVALID_TAX_RATE", "Tax rate_pct must be between 0 and 100")
    if eff_to is not None and eff_to < eff_from:
        raise unprocessable("INVALID_DATE_RANGE", "effective_to must be on or after effective_from")

    rule = TaxRule(
        tenant_id=ctx.tenant_id,
        created_by=ctx.actor_ref,
        operator_id=ctx.tenant_id,
        tax_code=str(payload.get("tax_code") or "VAT").strip().upper(),
        display_name=str(payload.get("display_name") or "Standard VAT").strip(),
        rate_pct=rate_pct,
        effective_from=eff_from,
        effective_to=eff_to,
        active=bool(payload.get("active", True)),
    )
    db.add(rule)
    await db.flush()
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "TAX_RULE_CREATED", f"tax_rule:{rule.id}", None,
        {"tax_code": rule.tax_code, "rate_pct": str(rate_pct), "effective_from": eff_from.isoformat()},
    )
    await db.commit()
    return serialize_model(rule)


@router.put("/tax-rules/{id}")
async def update_tax_rule(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(require_permission("far.fee_rules:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rule = (
        await db.execute(select(TaxRule).where(TaxRule.id == id, TaxRule.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not rule:
        raise not_found("TAX_RULE_NOT_FOUND", "Tax rule not found")
    assert_row_version(rule, payload.get("row_version"))
    if "tax_code" in payload:
        rule.tax_code = str(payload["tax_code"]).strip().upper()
    if "display_name" in payload:
        rule.display_name = str(payload["display_name"]).strip()
    if "rate_pct" in payload:
        rate_pct = Decimal(str(payload["rate_pct"]))
        if rate_pct < Decimal("0") or rate_pct > Decimal("100"):
            raise unprocessable("INVALID_TAX_RATE", "Tax rate_pct must be between 0 and 100")
        rule.rate_pct = rate_pct
    if "effective_from" in payload:
        rule.effective_from = date.fromisoformat(str(payload["effective_from"])[:10])
    if "effective_to" in payload:
        rule.effective_to = date.fromisoformat(str(payload["effective_to"])[:10]) if payload["effective_to"] else None
    if "active" in payload:
        rule.active = bool(payload["active"])
    if rule.effective_to is not None and rule.effective_to < rule.effective_from:
        raise unprocessable("INVALID_DATE_RANGE", "effective_to must be on or after effective_from")
    rule.row_version += 1
    await record_audit_event(db, ctx.tenant_id, ctx.actor_ref, "TAX_RULE_UPDATED", f"tax_rule:{rule.id}")
    await db.commit()
    return serialize_model(rule)
