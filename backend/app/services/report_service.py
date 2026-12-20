"""SRS Section 20 Report Catalogue (RPT-01 through RPT-15) + Excel (.xlsx) & A4 PDF Export."""

from datetime import date, datetime
from decimal import Decimal
import io
from typing import Any
import uuid

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import PrincipalContext, has_flag, verify_station_scope
from app.core.exceptions import forbidden, not_found
from app.core.security import ensure_utc, utc_now
from app.models import (
    AuditEvent,
    BoardingEvent,
    Booking,
    BookingItem,
    Cancellation,
    CashMovement,
    Closing,
    CounterSale,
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
    Quote,
    Reaccommodation,
    ReconciliationCase,
    Refund,
    Restriction,
    Route,
    Scan,
    Seat,
    Settlement,
    Shift,
    Staff,
    Station,
    StopCall,
    Swap,
    Ticket,
    Traveler,
    Trip,
    TripCall,
    Vehicle,
)
from app.services.pdf_service import render_report_pdf

REPORT_CATALOG: list[dict[str, Any]] = [
    {
        "code": "RPT-01",
        "title": "Passenger load by leg",
        "domain": "Availability and seat holds",
        "permission": "inv.leg_inventory:V",
        "columns": ["trip_code", "origin_occurrence", "destination_occurrence", "occupied", "sellable", "travelers", "load_percent"],
        "currency_treatment": "Operational counts",
    },
    {
        "code": "RPT-02",
        "title": "Sold versus blocked capacity",
        "domain": "Availability and seat holds",
        "permission": "inv.restrictions:V",
        "columns": ["trip_code", "leg_no", "free", "held", "sold", "blocked", "physical_capacity"],
        "currency_treatment": "Operational counts",
    },
    {
        "code": "RPT-03",
        "title": "Hold conversion",
        "domain": "Availability and seat holds",
        "permission": "inv.holds:V",
        "columns": ["channel", "created", "consumed", "expired", "released", "conversion_pct"],
        "currency_treatment": "Operational counts",
    },
    {
        "code": "RPT-04",
        "title": "Route timetable",
        "domain": "Timetables and departures",
        "permission": "sch.trips:V",
        "columns": ["service_date", "trip_code", "ordinal", "station_code", "arrival", "departure"],
        "currency_treatment": "Operational counts",
    },
    {
        "code": "RPT-05",
        "title": "Sales by channel",
        "domain": "Reservations and sales channels",
        "permission": "bkg.bookings:V",
        "columns": ["channel", "currency", "reservations", "fare", "fees", "total"],
        "currency_treatment": "Group by ISO currency; retain source rate",
    },
    {
        "code": "RPT-06",
        "title": "Capture reconciliation",
        "domain": "Payments and reconciliation",
        "permission": "pay.payment_intents:V",
        "columns": ["provider_ref", "currency", "expected_amount", "captured_amount", "difference", "case_status"],
        "currency_treatment": "Group by ISO currency; retain source rate",
    },
    {
        "code": "RPT-07",
        "title": "Refund control",
        "domain": "Cancellation and exchange",
        "permission": "chg.refunds:V",
        "columns": ["policy_version", "currency", "requested", "paid", "unresolved"],
        "currency_treatment": "Group by ISO currency; retain source rate",
    },
    {
        "code": "RPT-08",
        "title": "Exchange register",
        "domain": "Cancellation and exchange",
        "permission": "chg.exchanges:V",
        "columns": ["doc_number", "old_item", "new_item", "status", "fare_delta"],
        "currency_treatment": "Group by ISO currency; retain source rate",
    },
    {
        "code": "RPT-09",
        "title": "Station pickup list",
        "domain": "Boarding and manifests",
        "permission": "brd.manifests:V",
        "columns": ["trip_code", "seat", "traveler", "boarding_stop", "ticket_state"],
        "currency_treatment": "Operational counts",
    },
    {
        "code": "RPT-10",
        "title": "Boarded and no-show",
        "domain": "Boarding and manifests",
        "permission": "brd.scans:V",
        "columns": ["trip_code", "pickup_stop", "boarded", "no_show", "pending"],
        "currency_treatment": "Operational counts",
    },
    {
        "code": "RPT-11",
        "title": "Vehicle swap exceptions",
        "domain": "Disruptions and vehicle changes",
        "permission": "ops.swaps:V",
        "columns": ["swap_doc", "trip_code", "old_vehicle", "new_vehicle", "affected_items", "open_cases"],
        "currency_treatment": "Operational counts",
    },
    {
        "code": "RPT-12",
        "title": "Disruption reach",
        "domain": "Disruptions and vehicle changes",
        "permission": "ops.notices:V",
        "columns": ["trip_code", "notice_locale", "notice_revision", "sent", "pending", "failed"],
        "currency_treatment": "Operational counts",
    },
    {
        "code": "RPT-13",
        "title": "Daily cash reconciliation",
        "domain": "Cash shifts and accounting export",
        "permission": "fin.shifts:V",
        "columns": ["station", "cashier", "till_code", "currency", "expected", "counted", "variance", "status"],
        "currency_treatment": "Group by ISO currency; retain source rate",
    },
    {
        "code": "RPT-14",
        "title": "Privileged action review",
        "domain": "Audit, reporting and service messages",
        "permission": "aud.audit_events:V",
        "columns": ["occurred_at", "actor", "action", "target", "reason"],
        "currency_treatment": "Operational counts",
    },
    {
        "code": "RPT-15",
        "title": "Fare performance",
        "domain": "Fares and quotations",
        "permission": "far.quotes:V",
        "columns": ["route_code", "currency", "quotes", "accepted", "mean_accepted_total"],
        "currency_treatment": "Group by ISO currency; retain source rate",
    },
]

REPORT_BY_CODE = {r["code"]: r for r in REPORT_CATALOG}


def can_run_report(ctx: PrincipalContext, meta: dict[str, Any]) -> bool:
    """SRS Section 20 names the permission each report needs; every one is a module view right."""
    module = str(meta["permission"]).split(".", 1)[0].upper()
    return ctx.principal_type == "staff" and has_flag(ctx, module, "view")


def assert_report_access(ctx: PrincipalContext, report_code: str) -> None:
    meta = REPORT_BY_CODE.get(report_code)
    if not meta:
        raise not_found("UNKNOWN_REPORT", f"Unknown report code: {report_code}")
    if not can_run_report(ctx, meta):
        raise forbidden("PERMISSION_DENIED", f"{report_code} requires permission {meta['permission']}")


async def execute_report(
    db: AsyncSession,
    ctx: PrincipalContext,
    report_code: str,
    filters: dict[str, Any] | None = None,
    cutoff_at: datetime | None = None,
) -> dict[str, Any]:
    """FR-122, FR-123, FR-128: Execute report at recorded cutoff applying operator & station scope."""
    assert_report_access(ctx, report_code)
    meta = REPORT_BY_CODE[report_code]

    flt = filters or {}
    cutoff = ensure_utc(cutoff_at) or utc_now()
    tid = ctx.tenant_id

    # FR-122: Determine station restriction if requester has station-only assignments or explicit station filter
    station_filter_id: uuid.UUID | None = None
    if flt.get("station_id"):
        station_filter_id = uuid.UUID(str(flt["station_id"]))
        # BR-AUD-02: a station-scoped requester cannot ask for another station's figures
        if ctx.role_code in ("AGENT", "SUP"):
            verify_station_scope(ctx, station_filter_id)
    elif ctx.principal_type == "staff" and ctx.role_code in ("AGENT", "SUP") and ctx.assigned_station_ids:
        station_filter_id = ctx.active_station_id or ctx.assigned_station_ids[0]

    date_from: date | None = date.fromisoformat(flt["date_from"]) if flt.get("date_from") else None
    date_to: date | None = date.fromisoformat(flt["date_to"]) if flt.get("date_to") else None

    rows: list[dict[str, Any]] = []

    if report_code == "RPT-01":
        # FR-128 / AC-128: Occupied seat-legs divided by sellable seat-legs; keep traveler totals separate
        trips_q = select(Trip).where(Trip.tenant_id == tid, Trip.created_at <= cutoff)
        if date_from:
            trips_q = trips_q.where(Trip.service_date >= date_from)
        if date_to:
            trips_q = trips_q.where(Trip.service_date <= date_to)
        trips = (await db.execute(trips_q)).scalars().all()

        stations_map = {
            s.id: s.code
            for s in (await db.execute(select(Station).where(Station.tenant_id == tid))).scalars().all()
        }

        for tr in trips:
            calls = (
                await db.execute(
                    select(StopCall).where(StopCall.route_id == tr.route_id).order_by(StopCall.ordinal.asc())
                )
            ).scalars().all()
            inv_rows = (
                await db.execute(
                    select(LegInventory).where(
                        LegInventory.trip_id == tr.id,
                        LegInventory.created_at <= cutoff,
                    )
                )
            ).scalars().all()
            items = (
                await db.execute(
                    select(BookingItem).where(
                        BookingItem.trip_id == tr.id,
                        BookingItem.created_at <= cutoff,
                        BookingItem.item_state == "active",
                    )
                )
            ).scalars().all()
            distinct_travelers = len({it.traveler_id for it in items})

            if len(calls) < 2:
                continue
            for idx in range(len(calls) - 1):
                leg_no = idx + 1
                c_orig = calls[idx]
                c_dest = calls[idx + 1]
                leg_cells = [x for x in inv_rows if x.leg_no == leg_no]
                occupied = sum(1 for x in leg_cells if x.state_code == "sold")
                blocked = sum(1 for x in leg_cells if x.state_code == "blocked")
                sellable = max(len(leg_cells) - blocked, 0)
                load_pct = (
                    str((Decimal(occupied) * Decimal(100) / Decimal(sellable)).quantize(Decimal("0.01")))
                    if sellable > 0
                    else "unavailable"
                )
                rows.append(
                    {
                        "trip_code": tr.service_code,
                        "origin_occurrence": f"{c_orig.ordinal}:{stations_map.get(c_orig.station_id, '')}",
                        "destination_occurrence": f"{c_dest.ordinal}:{stations_map.get(c_dest.station_id, '')}",
                        "occupied": occupied,
                        "sellable": sellable,
                        "travelers": distinct_travelers,
                        "load_percent": load_pct,
                    }
                )

    elif report_code == "RPT-02":
        trips = (
            await db.execute(select(Trip).where(Trip.tenant_id == tid, Trip.created_at <= cutoff))
        ).scalars().all()
        for tr in trips:
            inv_rows = (
                await db.execute(select(LegInventory).where(LegInventory.trip_id == tr.id))
            ).scalars().all()
            legs = sorted({x.leg_no for x in inv_rows})
            for ln in legs:
                cells = [x for x in inv_rows if x.leg_no == ln]
                free_c = sum(1 for x in cells if x.state_code == "free")
                held_c = sum(1 for x in cells if x.state_code == "held")
                sold_c = sum(1 for x in cells if x.state_code == "sold")
                blk_c = sum(1 for x in cells if x.state_code == "blocked")
                rows.append(
                    {
                        "trip_code": tr.service_code,
                        "leg_no": ln,
                        "free": free_c,
                        "held": held_c,
                        "sold": sold_c,
                        "blocked": blk_c,
                        "physical_capacity": free_c + held_c + sold_c + blk_c,
                    }
                )

    elif report_code == "RPT-03":
        holds = (
            await db.execute(select(Hold).where(Hold.tenant_id == tid, Hold.created_at <= cutoff))
        ).scalars().all()
        by_kind: dict[str, list[Hold]] = {}
        for h in holds:
            by_kind.setdefault(h.owner_kind, []).append(h)
        for ch, hlist in sorted(by_kind.items()):
            created = len(hlist)
            consumed = sum(1 for h in hlist if h.status == "consumed")
            expired = sum(1 for h in hlist if h.status == "expired")
            released = sum(1 for h in hlist if h.status == "released")
            term = consumed + expired + released
            conv = str((Decimal(consumed) * Decimal(100) / Decimal(term)).quantize(Decimal("0.01"))) if term else "0.00"
            rows.append(
                {
                    "channel": ch,
                    "created": created,
                    "consumed": consumed,
                    "expired": expired,
                    "released": released,
                    "conversion_pct": conv,
                }
            )

    elif report_code == "RPT-04":
        trips = (
            await db.execute(
                select(Trip).where(Trip.tenant_id == tid, Trip.status == "published", Trip.created_at <= cutoff)
            )
        ).scalars().all()
        stations_map = {
            s.id: s.code
            for s in (await db.execute(select(Station).where(Station.tenant_id == tid))).scalars().all()
        }
        calls_map = {
            c.id: c
            for c in (await db.execute(select(StopCall).where(StopCall.tenant_id == tid))).scalars().all()
        }
        for tr in trips:
            tcs = (
                await db.execute(select(TripCall).where(TripCall.trip_id == tr.id).order_by(TripCall.arrival_at.asc()))
            ).scalars().all()
            for tc in tcs:
                sc = calls_map.get(tc.call_id)
                rows.append(
                    {
                        "service_date": tr.service_date.isoformat(),
                        "trip_code": tr.service_code,
                        "ordinal": sc.ordinal if sc else 0,
                        "station_code": stations_map.get(sc.station_id, "") if sc else "",
                        "arrival": tc.arrival_at.isoformat(),
                        "departure": (tc.revised_departure or tc.departure_at).isoformat(),
                    }
                )

    elif report_code == "RPT-05":
        # FR-122 & FR-123: Station-scoped counter sales + cutoff reproducibility
        bkgs = (
            await db.execute(
                select(Booking).where(
                    Booking.tenant_id == tid,
                    Booking.created_at <= cutoff,
                    Booking.status.in_(["confirmed", "completed", "cancelled"]),
                )
            )
        ).scalars().all()
        cs_map = {
            cs.booking_id: cs
            for cs in (await db.execute(select(CounterSale).where(CounterSale.tenant_id == tid))).scalars().all()
        }
        shifts_map = {
            sh.id: sh
            for sh in (await db.execute(select(Shift).where(Shift.tenant_id == tid))).scalars().all()
        }
        refunds_before_cutoff = (
            await db.execute(
                select(Refund).where(
                    Refund.tenant_id == tid,
                    Refund.created_at <= cutoff,
                    Refund.status.in_(["approved", "submitted", "paid"]),
                )
            )
        ).scalars().all()
        refund_total_by_curr: dict[str, Decimal] = {}
        for rf in refunds_before_cutoff:
            refund_total_by_curr[rf.currency] = refund_total_by_curr.get(rf.currency, Decimal("0")) + rf.amount

        groups: dict[tuple[str, str], dict[str, Any]] = {}
        for b in bkgs:
            if station_filter_id:
                if b.channel == "counter":
                    cs = cs_map.get(b.id)
                    sh = shifts_map.get(cs.shift_id) if cs else None
                    if not sh or sh.station_id != station_filter_id:
                        continue
                else:
                    continue
            items = (
                await db.execute(
                    select(BookingItem).where(BookingItem.booking_id == b.id, BookingItem.created_at <= cutoff)
                )
            ).scalars().all()
            item_sum = sum((it.fare for it in items), Decimal("0.00"))
            key = (b.channel, b.currency)
            g = groups.setdefault(
                key,
                {"reservations": 0, "fare": Decimal("0.00"), "fees": Decimal("0.00"), "total": Decimal("0.00")},
            )
            g["reservations"] += 1
            g["fare"] += item_sum
            g["fees"] += b.fee_total
            g["total"] += b.total

        for (ch, curr), vals in sorted(groups.items()):
            net_total = vals["total"] - (refund_total_by_curr.get(curr, Decimal("0.00")) if not station_filter_id else Decimal("0.00"))
            rows.append(
                {
                    "channel": ch,
                    "currency": curr,
                    "reservations": vals["reservations"],
                    "fare": str(vals["fare"].quantize(Decimal("0.01"))),
                    "fees": str(vals["fees"].quantize(Decimal("0.01"))),
                    "total": str(net_total.quantize(Decimal("0.01"))),
                }
            )

    elif report_code == "RPT-06":
        intents = (
            await db.execute(
                select(PaymentIntent).where(PaymentIntent.tenant_id == tid, PaymentIntent.created_at <= cutoff)
            )
        ).scalars().all()
        for pi in intents:
            stls = (
                await db.execute(
                    select(Settlement).where(Settlement.intent_id == pi.id, Settlement.created_at <= cutoff)
                )
            ).scalars().all()
            cap_sum = sum((s.amount for s in stls), Decimal("0.00"))
            cases = (
                await db.execute(
                    select(ReconciliationCase).where(
                        ReconciliationCase.tenant_id == tid,
                        ReconciliationCase.created_at <= cutoff,
                    )
                )
            ).scalars().all()
            stl_ids = {s.id for s in stls}
            rel_case = next((c for c in cases if c.settlement_id in stl_ids), None)
            rows.append(
                {
                    "provider_ref": pi.provider_ref,
                    "currency": pi.currency,
                    "expected_amount": str(pi.amount.quantize(Decimal("0.01"))),
                    "captured_amount": str(cap_sum.quantize(Decimal("0.01"))),
                    "difference": str((cap_sum - pi.amount).quantize(Decimal("0.01"))),
                    "case_status": rel_case.status if rel_case else "matched",
                }
            )

    elif report_code == "RPT-07":
        refunds = (
            await db.execute(select(Refund).where(Refund.tenant_id == tid, Refund.created_at <= cutoff))
        ).scalars().all()
        cancels = {
            c.id: c
            for c in (await db.execute(select(Cancellation).where(Cancellation.tenant_id == tid))).scalars().all()
        }
        policies = {
            p.id: p.version
            for p in (await db.execute(select(Policy).where(Policy.tenant_id == tid))).scalars().all()
        }
        agg: dict[tuple[int, str], dict[str, Decimal]] = {}
        for rf in refunds:
            cn = cancels.get(rf.cancel_id) if rf.cancel_id else None
            pver = policies.get(cn.policy_id, 1) if cn else 1
            g = agg.setdefault(
                (pver, rf.currency),
                {"requested": Decimal("0"), "paid": Decimal("0"), "unresolved": Decimal("0")},
            )
            g["requested"] += rf.amount
            if rf.status == "paid":
                g["paid"] += rf.amount
            elif rf.status not in ("rejected",):
                g["unresolved"] += rf.amount
        for (pver, curr), g in sorted(agg.items()):
            rows.append(
                {
                    "policy_version": f"v{pver}",
                    "currency": curr,
                    "requested": str(g["requested"].quantize(Decimal("0.01"))),
                    "paid": str(g["paid"].quantize(Decimal("0.01"))),
                    "unresolved": str(g["unresolved"].quantize(Decimal("0.01"))),
                }
            )

    elif report_code == "RPT-08":
        exchanges = (
            await db.execute(select(Exchange).where(Exchange.tenant_id == tid, Exchange.created_at <= cutoff))
        ).scalars().all()
        for ex in exchanges:
            rows.append(
                {
                    "doc_number": ex.doc_number,
                    "old_item": str(ex.old_item_id),
                    "new_item": str(ex.new_item_id or ""),
                    "status": ex.status,
                    "fare_delta": str(ex.fare_delta.quantize(Decimal("0.01"))),
                }
            )

    elif report_code == "RPT-09":
        manifests = (
            await db.execute(select(Manifest).where(Manifest.tenant_id == tid, Manifest.created_at <= cutoff))
        ).scalars().all()
        trips_map = {
            t.id: t.service_code
            for t in (await db.execute(select(Trip).where(Trip.tenant_id == tid))).scalars().all()
        }
        for mf in manifests:
            entries = mf.entries if isinstance(mf.entries, list) else []
            for e in entries:
                rows.append(
                    {
                        "trip_code": trips_map.get(mf.trip_id, ""),
                        "seat": e.get("seat_label", ""),
                        "traveler": e.get("traveler_name", ""),
                        "boarding_stop": e.get("pickup_station_code", ""),
                        "ticket_state": e.get("status", "issued"),
                    }
                )

    elif report_code == "RPT-10":
        trips = (
            await db.execute(select(Trip).where(Trip.tenant_id == tid, Trip.created_at <= cutoff))
        ).scalars().all()
        stations_map = {
            s.id: s.code
            for s in (await db.execute(select(Station).where(Station.tenant_id == tid))).scalars().all()
        }
        calls_map = {
            c.id: c
            for c in (await db.execute(select(StopCall).where(StopCall.tenant_id == tid))).scalars().all()
        }
        for tr in trips:
            items = (
                await db.execute(
                    select(BookingItem).where(BookingItem.trip_id == tr.id, BookingItem.item_state == "active")
                )
            ).scalars().all()
            by_pickup: dict[uuid.UUID, dict[str, int]] = {}
            for it in items:
                g = by_pickup.setdefault(it.from_call_id, {"boarded": 0, "no_show": 0, "pending": 0})
                tkts = (
                    await db.execute(select(Ticket).where(Ticket.item_id == it.id))
                ).scalars().all()
                active_tkt = next((t for t in tkts if t.status in ("issued", "boarded")), None)
                if not active_tkt:
                    continue
                bevents = (
                    await db.execute(select(BoardingEvent).where(BoardingEvent.ticket_id == active_tkt.id))
                ).scalars().all()
                if active_tkt.status == "boarded":
                    g["boarded"] += 1
                elif any(ev.event_code == "NO_SHOW" for ev in bevents):
                    g["no_show"] += 1
                else:
                    g["pending"] += 1
            for cid, g in by_pickup.items():
                sc = calls_map.get(cid)
                rows.append(
                    {
                        "trip_code": tr.service_code,
                        "pickup_stop": stations_map.get(sc.station_id, "") if sc else "",
                        "boarded": g["boarded"],
                        "no_show": g["no_show"],
                        "pending": g["pending"],
                    }
                )

    elif report_code == "RPT-11":
        swaps = (
            await db.execute(select(Swap).where(Swap.tenant_id == tid, Swap.created_at <= cutoff))
        ).scalars().all()
        trips_map = {
            t.id: t.service_code
            for t in (await db.execute(select(Trip).where(Trip.tenant_id == tid))).scalars().all()
        }
        vehs_map = {
            v.id: v.fleet_no
            for v in (await db.execute(select(Vehicle).where(Vehicle.tenant_id == tid))).scalars().all()
        }
        reaccs = (
            await db.execute(select(Reaccommodation).where(Reaccommodation.tenant_id == tid))
        ).scalars().all()
        for sw in swaps:
            open_c = sum(1 for r in reaccs if r.outcome_code == "PENDING_REVIEW")
            rows.append(
                {
                    "swap_doc": sw.doc_number,
                    "trip_code": trips_map.get(sw.trip_id, ""),
                    "old_vehicle": vehs_map.get(sw.old_vehicle_id, ""),
                    "new_vehicle": vehs_map.get(sw.new_vehicle_id, ""),
                    "affected_items": len(reaccs),
                    "open_cases": open_c,
                }
            )

    elif report_code == "RPT-12":
        notices = (
            await db.execute(select(Notice).where(Notice.tenant_id == tid, Notice.created_at <= cutoff))
        ).scalars().all()
        inc_map = {
            i.id: i
            for i in (await db.execute(select(Incident).where(Incident.tenant_id == tid))).scalars().all()
        }
        trips_map = {
            t.id: t.service_code
            for t in (await db.execute(select(Trip).where(Trip.tenant_id == tid))).scalars().all()
        }
        msgs = (
            await db.execute(
                select(Message).where(Message.tenant_id == tid, Message.purpose_code == "DISRUPTION_NOTICE")
            )
        ).scalars().all()
        for nt in notices:
            inc = inc_map.get(nt.incident_id)
            tcode = trips_map.get(inc.trip_id, "") if inc else ""
            prefix = f"notice:{nt.id}:"
            rel = [m for m in msgs if m.operation_key.startswith(prefix)]
            rows.append(
                {
                    "trip_code": tcode,
                    "notice_locale": nt.locale,
                    "notice_revision": nt.revision,
                    "sent": sum(1 for m in rel if m.delivery_state == "sent"),
                    "pending": sum(1 for m in rel if m.delivery_state == "queued"),
                    "failed": sum(1 for m in rel if m.delivery_state == "failed"),
                }
            )

    elif report_code == "RPT-13":
        shifts_q = select(Shift).where(Shift.tenant_id == tid, Shift.created_at <= cutoff)
        if station_filter_id:
            shifts_q = shifts_q.where(Shift.station_id == station_filter_id)
        shifts = (await db.execute(shifts_q)).scalars().all()
        stations_map = {
            s.id: s.code
            for s in (await db.execute(select(Station).where(Station.tenant_id == tid))).scalars().all()
        }
        staff_map = {
            s.id: s.email
            for s in (await db.execute(select(Staff).where(Staff.tenant_id == tid))).scalars().all()
        }
        for sh in shifts:
            movs = (
                await db.execute(
                    select(CashMovement).where(CashMovement.shift_id == sh.id, CashMovement.created_at <= cutoff)
                )
            ).scalars().all()
            expected = sh.opening_float + sum((m.amount for m in movs), Decimal("0.00"))
            cls = (
                await db.execute(select(Closing).where(Closing.shift_id == sh.id).order_by(Closing.created_at.desc()))
            ).scalars().first()
            counted = cls.counted if cls else expected
            variance = cls.variance if cls else Decimal("0.00")
            rows.append(
                {
                    "station": stations_map.get(sh.station_id, ""),
                    "cashier": staff_map.get(sh.cashier_id, ""),
                    "till_code": sh.till_code,
                    "currency": sh.currency,
                    "expected": str(expected.quantize(Decimal("0.01"))),
                    "counted": str(counted.quantize(Decimal("0.01"))),
                    "variance": str(variance.quantize(Decimal("0.01"))),
                    "status": sh.status,
                }
            )

    elif report_code == "RPT-14":
        auds = (
            await db.execute(
                select(AuditEvent)
                .where(AuditEvent.tenant_id == tid, AuditEvent.occurred_at <= cutoff)
                .order_by(AuditEvent.occurred_at.desc())
                .limit(200)
            )
        ).scalars().all()
        for a in auds:
            rows.append(
                {
                    "occurred_at": a.occurred_at.isoformat(),
                    "actor": a.actor_ref,
                    "action": a.event_type,
                    "target": a.target_ref,
                    "reason": a.reason_text or "",
                }
            )

    elif report_code == "RPT-15":
        quotes = (
            await db.execute(select(Quote).where(Quote.tenant_id == tid, Quote.created_at <= cutoff))
        ).scalars().all()
        bkgs = (
            await db.execute(
                select(Booking).where(
                    Booking.tenant_id == tid,
                    Booking.created_at <= cutoff,
                    Booking.status.in_(["confirmed", "completed"]),
                )
            )
        ).scalars().all()
        accepted_qids = {b.quote_id: b.total for b in bkgs}
        # A round trip accepted two quotes; each counts with its own amount
        return_holds = {b.return_hold_id: b.quote_id for b in bkgs if b.return_hold_id}
        if return_holds:
            back_quotes = await db.execute(
                select(Hold.id, Quote.id, Quote.amount)
                .join(Quote, Quote.id == Hold.quote_id)
                .where(Hold.id.in_(list(return_holds)))
            )
            for hold_id, quote_id, amount in back_quotes.all():
                accepted_qids[quote_id] = amount
                accepted_qids[return_holds[hold_id]] -= amount
        trips_map = {
            t.id: t.route_id
            for t in (await db.execute(select(Trip).where(Trip.tenant_id == tid))).scalars().all()
        }
        routes_map = {
            r.id: r.route_code
            for r in (await db.execute(select(Route).where(Route.tenant_id == tid))).scalars().all()
        }
        agg_fp: dict[tuple[str, str], dict[str, Any]] = {}
        for q in quotes:
            rcode = routes_map.get(trips_map.get(q.trip_id), "UNKNOWN")
            g = agg_fp.setdefault((rcode, q.currency), {"quotes": 0, "accepted": 0, "acc_sum": Decimal("0")})
            g["quotes"] += 1
            if q.id in accepted_qids:
                g["accepted"] += 1
                g["acc_sum"] += accepted_qids[q.id]
        for (rcode, curr), g in sorted(agg_fp.items()):
            mean_val = (g["acc_sum"] / Decimal(g["accepted"])).quantize(Decimal("0.01")) if g["accepted"] else Decimal("0.00")
            rows.append(
                {
                    "route_code": rcode,
                    "currency": curr,
                    "quotes": g["quotes"],
                    "accepted": g["accepted"],
                    "mean_accepted_total": str(mean_val),
                }
            )

    return {
        "report_code": report_code,
        "title": meta["title"],
        "domain": meta["domain"],
        "currency_treatment": meta["currency_treatment"],
        "cutoff_at": cutoff.isoformat(),
        "scoped_station_id": str(station_filter_id) if station_filter_id else None,
        "columns": meta["columns"],
        "row_count": len(rows),
        "rows": rows,
    }


def export_report_xlsx(report_result: dict[str, Any]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = report_result["report_code"]

    title_font = Font(bold=True, size=13, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="0F172A")
    sub_fill = PatternFill("solid", fgColor="E2E8F0")
    col_font = Font(bold=True, size=10, color="0F172A")

    cols = report_result["columns"]
    ws.append([f"{report_result['report_code']} — {report_result['title']}"])
    ws["A1"].font = title_font
    ws["A1"].fill = header_fill
    ws.append([f"Cutoff: {report_result['cutoff_at']} | Rows: {report_result['row_count']} | {report_result['currency_treatment']}"])
    ws.append([])
    ws.append(cols)
    for idx in range(1, len(cols) + 1):
        cell = ws.cell(row=4, column=idx)
        cell.font = col_font
        cell.fill = sub_fill
        cell.alignment = Alignment(horizontal="left")

    for r in report_result["rows"]:
        ws.append([r.get(c, "") for c in cols])

    for col_cells in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col_cells), default=12)
        ws.column_dimensions[col_cells[0].column_letter].width = min(max(max_len + 4, 14), 42)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_report_pdf(report_result: dict[str, Any]) -> bytes:
    meta_line = (
        f"Cutoff: {report_result['cutoff_at']} | Scope Station: {report_result.get('scoped_station_id') or 'ALL'} | "
        f"{report_result['currency_treatment']}"
    )
    return render_report_pdf(
        report_code=report_result["report_code"],
        title=report_result["title"],
        metadata_line=meta_line,
        columns=report_result["columns"],
        rows=report_result["rows"],
    )
