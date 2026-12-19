"""Control tests: who may do what, where money may go, and which states are reachable (SRS Sections 6, 10, 15, 18)."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import uuid

import httpx
from sqlalchemy import func, select, update

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models import (
    Booking,
    BookingItem,
    CashMovement,
    Hold,
    Layout,
    LegInventory,
    Message,
    Notification,
    Promotion,
    ReconciliationCase,
    Route,
    Seat,
    Ticket,
    Trip,
    Vehicle,
)
from app.worker import run_sweep_iteration
from conftest import hdr, login, psp_callback

API = "/api/v1"


def _tomorrow() -> str:
    return ((datetime.now(timezone.utc) + timedelta(hours=7)).date() + timedelta(days=1)).isoformat()


async def _guest(client: httpx.AsyncClient, contact: str) -> dict:
    ch = (await client.post(f"{API}/auth/challenge", json={"contact_value": contact, "action": "checkout"})).json()
    res = await client.post(
        f"{API}/auth/challenge", json={"challenge_id": ch["challenge_id"], "code": ch["challenge_code_preview"]}
    )
    assert res.status_code == 200, res.text
    return res.json()


async def _departure(client: httpx.AsyncClient, code: str = "T01") -> dict:
    base_day = (datetime.now(timezone.utc) + timedelta(hours=7)).date()
    for delta_days in (1, 2, 0):
        day_str = (base_day + timedelta(days=delta_days)).isoformat()
        items = (
            await client.get(f"{API}/trips/search?origin=PP&destination=SR&date={day_str}&travelers=1")
        ).json()["items"]
        if items:
            trip = next((m for m in items if m["service_code"] == code), items[0])
            av = (await client.get(f"{API}/trips/{trip['trip_id']}/availability")).json()
            return {
                "trip_id": trip["trip_id"],
                "from": av["from_call_id"],
                "to": av["to_call_id"],
                "seats": av["seat_list"],
                "service_date": day_str,
            }
    raise AssertionError("No published PP->SR departure available for test")


def _free(dep: dict, seat_class: str, count: int = 1) -> list[dict]:
    found = [s for s in dep["seats"] if s["selectable"] and s["seat_class"] == seat_class]
    assert len(found) >= count
    return found[-count:]


async def _quote(client, auth, dep, classes: list[str], **extra) -> httpx.Response:
    return await client.post(
        f"{API}/quotes/price",
        json={
            "trip_id": dep["trip_id"], "from_call_id": dep["from"], "to_call_id": dep["to"],
            "traveler_count": len(classes), "seat_classes": classes, "currency": "USD", **extra,
        },
        headers=hdr(auth),
    )


async def _hold(client, auth, dep, quote: dict, seats: list[dict]) -> httpx.Response:
    return await client.post(
        f"{API}/holds/acquire",
        json={
            "trip_id": dep["trip_id"], "quote_id": quote["id"],
            "selections": [{"seat_id": s["seat_id"]} for s in seats],
        },
        headers=hdr(auth),
    )


async def _reserve(client, auth, dep, seats, contact: str, **quote_extra) -> dict:
    """Quote, hold and create the pending booking for these seats."""
    q = await _quote(client, auth, dep, [s["seat_class"] for s in seats], **quote_extra)
    assert q.status_code == 200, q.text
    h = await _hold(client, auth, dep, q.json(), seats)
    assert h.status_code == 201, h.text
    b = await client.post(
        f"{API}/bookings",
        json={
            "hold_id": h.json()["id"],
            "travelers": [{"name_display": f"Traveler {i}", "category": "ADULT"} for i, _ in enumerate(seats, 1)],
            "contact": {"contact_value": contact, "channel": "email"},
        },
        headers=hdr(auth),
    )
    assert b.status_code == 201, b.text
    return b.json()


async def _pay(client, auth, booking: dict) -> dict:
    pi = await client.post(
        f"{API}/payment-intents/initiate",
        json={"booking_id": booking["id"], "operation_key": f"pi-{booking['id']}"},
        headers=hdr(auth),
    )
    assert pi.status_code == 201, pi.text
    paid = await client.post(f"{API}/payment-intents/{pi.json()['id']}/sandbox-pay", json={}, headers=hdr(auth))
    assert paid.status_code == 200, paid.text
    return {**paid.json(), "intent": pi.json()}


async def _detail(client, auth, pnr: str) -> dict:
    res = await client.post(f"{API}/bookings/retrieve", json={"pnr": pnr}, headers=hdr(auth))
    assert res.status_code == 200, res.text
    return res.json()


async def test_guest_purchase_is_private_to_the_guest_and_priced_per_seat_class(client: httpx.AsyncClient):
    """FR-035, FR-041, FR-052, FR-060, SEC-12: mixed classes, verified contact, ownership and signed captures."""
    ana, ben = await _guest(client, "ana@example.com"), await _guest(client, "ben@example.com")
    dep = await _departure(client)
    vip, std = _free(dep, "VIP")[0], _free(dep, "STANDARD")[0]

    # One VIP (16) and one standard (12) plus the booking fee (2): nobody pays the other seat's fare
    q = (await _quote(client, ana, dep, ["VIP", "STANDARD"])).json()
    assert q["amount"] == "30.00"
    cheap = (await _quote(client, ana, dep, ["STANDARD"])).json()
    mismatch = await _hold(client, ana, dep, cheap, [vip])
    assert mismatch.status_code == 409 and mismatch.json()["error"]["code"] == "QUOTE_CLASS_MISMATCH"

    bkg = await _reserve(client, ana, dep, [vip, std], "ana@example.com")
    assert bkg["total"] == "30.00"

    # Another guest can neither see, pay for, nor confirm this booking
    for method, path, body in (
        ("POST", f"/bookings/{bkg['id']}/confirm", {}),
        ("POST", "/payment-intents/initiate", {"booking_id": bkg["id"], "operation_key": "ben-1"}),
        ("POST", "/bookings/retrieve", {"pnr": bkg["pnr"]}),
        ("GET", f"/bookings/{bkg['id']}", None),
        ("POST", f"/holds/{bkg['hold_id']}/release", {}),
    ):
        res = await client.request(method, f"{API}{path}", json=body, headers=hdr(ben))
        assert res.status_code in (403, 404), (path, res.status_code, res.text)

    # Money arrives only with the provider's signature over the body: not with the raw key, nor a staff session
    pi = (
        await client.post(
            f"{API}/payment-intents/initiate", json={"booking_id": bkg["id"], "operation_key": "ana-1"}, headers=hdr(ana)
        )
    ).json()
    event = {"provider_event_ref": "forged-1", "provider_ref": pi["provider_ref"], "amount": "30.00", "currency": "USD"}
    director = await login(client, "director@pp01.obrs.kh", with_mfa=True)
    for headers in ({"X-Webhook-Signature": settings.WEBHOOK_KEY}, hdr(director), hdr(ana)):
        assert (await client.post(f"{API}/provider-events/ingest", json=event, headers=headers)).status_code == 401
    assert (
        await client.post(f"{API}/payment-intents/{pi['id']}/sandbox-pay", json={}, headers=hdr(ben))
    ).status_code in (403, 404)

    paid = await client.post(f"{API}/payment-intents/{pi['id']}/sandbox-pay", json={}, headers=hdr(ana))
    assert paid.status_code == 200 and paid.json()["outcome"] == "confirmed" and paid.json()["tickets_issued"] == 2

    detail = await _detail(client, ana, bkg["pnr"])
    assert detail["contacts"][0]["verified_at"]
    assert sorted(i["fare"] for i in detail["items"]) == ["12.00", "16.00"]


async def test_hold_rules(client: httpx.AsyncClient):
    """FR-041, FR-047, SEC-03: a hold covers the quoted segment and does not end early on request."""
    guest = await _guest(client, "holder@example.com")
    agent = await login(client, "agent@pp01.obrs.kh")
    dep = await _departure(client)
    seat = _free(dep, "STANDARD")[0]
    q = (await _quote(client, guest, dep, ["STANDARD"])).json()

    director = await login(client, "director@pp01.obrs.kh", with_mfa=True)
    trip = (await client.get(f"{API}/trips/{dep['trip_id']}", headers=hdr(director))).json()
    calls = [
        c
        for c in (await client.get(f"{API}/stop-calls?page_size=100", headers=hdr(director))).json()["items"]
        if c["route_id"] == trip["route_id"]
    ]
    middle = next(c for c in calls if c["ordinal"] == 2)
    wrong = await client.post(
        f"{API}/holds/acquire",
        json={
            "trip_id": dep["trip_id"], "quote_id": q["id"],
            "selections": [{"seat_id": seat["seat_id"], "from_call_id": dep["from"], "to_call_id": middle["id"]}],
        },
        headers=hdr(guest),
    )
    assert wrong.status_code == 409 and wrong.json()["error"]["code"] == "QUOTE_SEGMENT_MISMATCH"

    hold = (await _hold(client, guest, dep, q, [seat])).json()
    early = await client.post(f"{API}/holds/{hold['id']}/expire", json={}, headers=hdr(agent))
    assert early.status_code in (403, 409)
    released = await client.post(f"{API}/holds/{hold['id']}/release", json={}, headers=hdr(guest))
    assert released.status_code == 200 and released.json()["status"] == "released"


async def test_exchange_charges_the_real_fare_difference(client: httpx.AsyncClient):
    """FR-090, FR-091, AC-091: the server sets the difference, and the old ticket stands until it is settled."""
    guest = await _guest(client, "mover@example.com")
    dep = await _departure(client)
    bkg = await _reserve(client, guest, dep, _free(dep, "STANDARD"), "mover@example.com")
    assert (await _pay(client, guest, bkg))["outcome"] == "confirmed"
    item = (await _detail(client, guest, bkg["pnr"]))["items"][0]

    dep = await _departure(client)
    vip = _free(dep, "VIP")[0]
    q = (await _quote(client, guest, dep, ["VIP"])).json()
    hold = (await _hold(client, guest, dep, q, [vip])).json()
    ex = await client.post(
        f"{API}/exchanges",
        json={"old_item_id": item["id"], "new_hold_id": hold["id"], "operation_key": "ex-1", "fare_delta": "0.00"},
        headers=hdr(guest),
    )
    assert ex.status_code == 201, ex.text
    ex_id = ex.json()["id"]
    prev = (await client.get(f"{API}/exchanges/{ex_id}/preview", headers=hdr(guest))).json()
    assert prev["fare_delta"] == "4.00" and prev["additional_payment_required"] is True

    unpaid = await client.post(f"{API}/exchanges/{ex_id}/exchange", json={}, headers=hdr(guest))
    assert unpaid.status_code == 409 and unpaid.json()["error"]["code"] == "FARE_DIFFERENCE_UNPAID"
    still = await _detail(client, guest, bkg["pnr"])
    assert still["items"][0]["seat_id"] == item["seat_id"]
    assert [t["status"] for t in still["tickets"]] == ["issued"]

    pi = await client.post(
        f"{API}/payment-intents/initiate", json={"exchange_id": ex_id, "operation_key": "ex-pay"}, headers=hdr(guest)
    )
    assert pi.status_code == 201 and pi.json()["amount"] == "4.00", pi.text
    paid = await client.post(f"{API}/payment-intents/{pi.json()['id']}/sandbox-pay", json={}, headers=hdr(guest))
    assert paid.json()["outcome"] == "exchange_difference_settled"
    done = await client.post(f"{API}/exchanges/{ex_id}/exchange", json={}, headers=hdr(guest))
    assert done.status_code == 200 and done.json()["status"] == "committed", done.text

    after = await _detail(client, guest, bkg["pnr"])
    assert after["items"][0]["seat_id"] == vip["seat_id"] and after["items"][0]["fare"] == "16.00"
    assert sorted(t["status"] for t in after["tickets"]) == ["issued", "superseded"]
    seats = {s["seat_id"]: s["state"] for s in (await _departure(client))["seats"]}
    assert seats[item["seat_id"]] == "free" and seats[vip["seat_id"]] == "sold"


async def test_cash_sale_refund_leaves_the_drawer(client: httpx.AsyncClient):
    """FR-004, FR-112, FR-114, AC-112, AC-116: approval right, one open drawer, and cash refunds lower expected cash."""
    agent = await login(client, "agent@pp01.obrs.kh")
    fin = await login(client, "finance@pp01.obrs.kh", with_mfa=True)
    sup = await login(client, "supervisor@pp01.obrs.kh", with_mfa=True)
    care = await login(client, "support@pp01.obrs.kh")
    shift = next(
        s for s in (await client.get(f"{API}/shifts", headers=hdr(agent))).json()["items"] if s["status"] == "open"
    )
    again = await client.post(
        f"{API}/shifts/open",
        json={"station_id": shift["station_id"], "till_code": "OTHER-TILL", "currency": "USD", "opening_float": "5"},
        headers=hdr(agent),
    )
    assert again.status_code == 409

    dep = await _departure(client)
    seat = _free(dep, "STANDARD")[0]
    sale = await client.post(
        f"{API}/counter-sales/sell",
        json={
            "shift_id": shift["id"], "trip_id": dep["trip_id"], "from_call_id": dep["from"], "to_call_id": dep["to"],
            "selections": [{"seat_id": seat["seat_id"]}],
            "travelers": [{"name_display": "Walk In", "category": "ADULT"}],
        },
        headers=hdr(agent),
    )
    assert sale.status_code in (200, 201), sale.text
    booking_id = sale.json()["booking"]["id"]
    detail = await _detail(client, sup, sale.json()["booking"]["pnr"])

    cancel = await client.post(
        f"{API}/cancellations/{detail['items'][0]['id']}/cancel", json={"reason": "CHANGE"}, headers=hdr(care)
    )
    assert cancel.status_code == 200 and cancel.json()["refundable_amount"] == "10.00", cancel.text

    intents = (await client.get(f"{API}/payment-intents?page_size=100", headers=hdr(fin))).json()["items"]
    intent = next(p for p in intents if p["booking_id"] == booking_id)
    stls = (await client.get(f"{API}/settlements?page_size=100", headers=hdr(fin))).json()["items"]
    stl = next(s for s in stls if s["intent_id"] == intent["id"])
    rf = await client.post(
        f"{API}/refunds/request",
        json={"settlement_id": stl["id"], "cancel_id": cancel.json()["id"], "operation_key": "cash-rf"},
        headers=hdr(care),
    )
    assert rf.status_code == 200, rf.text
    rf_id = rf.json()["id"]

    # Customer care may manage changes but holds no approve right, and a password alone never approves
    assert (await client.post(f"{API}/refunds/{rf_id}/approve", json={}, headers=hdr(care))).status_code == 403
    no_mfa = await login(client, "supervisor@pp01.obrs.kh")
    denied = await client.post(f"{API}/refunds/{rf_id}/approve", json={}, headers=hdr(no_mfa))
    assert denied.status_code == 403 and denied.json()["error"]["code"] == "MFA_REQUIRED"
    assert (await client.post(f"{API}/refunds/{rf_id}/approve", json={}, headers=hdr(sup))).status_code == 200
    paid = await client.post(f"{API}/refunds/{rf_id}/submit", json={}, headers=hdr(fin))
    assert paid.status_code == 200 and paid.json()["status"] == "paid", paid.text

    async with AsyncSessionLocal() as db:
        moves = (
            await db.execute(
                select(CashMovement.movement_type, CashMovement.amount).where(
                    CashMovement.booking_id == uuid.UUID(booking_id)
                )
            )
        ).all()
    assert sorted((t, a.quantize(Decimal("0.01"))) for t, a in moves) == [
        ("PAYOUT", Decimal("10.00")), ("RECEIPT", Decimal("14.00")),
    ]

    # Float 20 + seeded sale 10 + this sale 14 - refund 10
    closed = await client.post(f"{API}/shifts/{shift['id']}/close", json={"counted": "34.00"}, headers=hdr(agent))
    assert closed.status_code == 200 and closed.json()["closing"]["expected"] == "34.00", closed.text
    assert closed.json()["status"] == "closed"
    twice = await client.post(f"{API}/shifts/{shift['id']}/close", json={"counted": "1.00"}, headers=hdr(agent))
    assert twice.status_code == 409


async def test_vehicle_swap_waits_for_displaced_travelers_then_commits(client: httpx.AsyncClient):
    """FR-106, FR-107, FR-108, AC-106, AC-108, WF-09: no silent remap; the swap finishes once everyone is placed."""
    guest = await _guest(client, "displaced@example.com")
    director = await login(client, "director@pp01.obrs.kh", with_mfa=True)
    dep = await _departure(client)
    seat = _free(dep, "STANDARD")[0]
    bkg = await _reserve(client, guest, dep, [seat], "displaced@example.com")
    await _pay(client, guest, bkg)
    item = (await _detail(client, guest, bkg["pnr"]))["items"][0]

    # A replacement coach with every seat of the old one except this traveler's
    async with AsyncSessionLocal() as db:
        trip = (await db.execute(select(Trip).where(Trip.id == uuid.UUID(dep["trip_id"])))).scalar_one()
        old_vehicle_id = trip.vehicle_id
        base = {"tenant_id": trip.tenant_id, "created_by": "test"}
        layout = Layout(**base, operator_id=trip.tenant_id, layout_code="COACH-39", revision=1, published=True)
        db.add(layout)
        await db.flush()
        for s in (await db.execute(select(Seat).where(Seat.layout_id == trip.layout_id))).scalars().all():
            if s.seat_label != seat["seat_label"]:
                db.add(
                    Seat(
                        **base, layout_id=layout.id, seat_label=s.seat_label, deck=s.deck, row_no=s.row_no,
                        col_no=s.col_no, seat_class=s.seat_class, sellable=s.sellable,
                        accessibility_features=s.accessibility_features,
                    )
                )
        vehicle = Vehicle(
            **base, layout_id=layout.id, fleet_no="V39", registration="PP-39", capacity=39, available=True
        )
        db.add(vehicle)
        await db.commit()
        vehicle_id = vehicle.id

    sw = await client.post(
        f"{API}/swaps",
        json={"trip_id": dep["trip_id"], "old_vehicle_id": str(old_vehicle_id), "new_vehicle_id": str(vehicle_id)},
        headers=hdr(director),
    )
    assert sw.status_code == 201, sw.text
    apply_url = f"{API}/swaps/{sw.json()['id']}/apply"
    frozen = await client.post(apply_url, json={}, headers=hdr(director))
    assert frozen.status_code == 200 and frozen.json()["status"] == "frozen", frozen.text
    assert frozen.json()["unmatched_count"] == 1
    case = frozen.json()["reaccommodations"][0]
    assert case["item_id"] == item["id"]
    again = await client.post(apply_url, json={}, headers=hdr(director))
    assert [c["id"] for c in again.json()["reaccommodations"]] == [case["id"]]  # no duplicate case

    # While frozen the departure is not sold
    q = await _quote(client, guest, dep, ["STANDARD"])
    blocked = q if q.status_code != 200 else await _hold(client, guest, dep, q.json(), _free(dep, "STANDARD", 2)[:1])
    assert blocked.status_code == 409, blocked.text

    trips = (await client.get(f"{API}/trips?status=published&page_size=50", headers=hdr(director))).json()["items"]
    other = next(x for x in trips if x["service_code"] == "T03")
    av = (await client.get(f"{API}/trips/{other['id']}/availability")).json()
    alt = {"trip_id": other["id"], "from": av["from_call_id"], "to": av["to_call_id"], "seats": av["seat_list"]}
    alt_seat = _free(alt, "STANDARD")[0]
    alt_quote = await _quote(client, director, alt, ["STANDARD"])
    hold = await _hold(client, director, alt, alt_quote.json(), [alt_seat])
    assert hold.status_code == 201, hold.text
    accepted = await client.post(
        f"{API}/reaccommodations/{case['id']}/accept",
        json={"decision": "accept", "new_hold_id": hold.json()["id"]},
        headers=hdr(director),
    )
    assert accepted.status_code == 200, accepted.text
    moved = await _detail(client, guest, bkg["pnr"])
    assert moved["items"][0]["trip_id"] == other["id"] and moved["items"][0]["seat_id"] == alt_seat["seat_id"]
    assert sorted(x["status"] for x in moved["tickets"]) == ["issued", "superseded"]

    done = await client.post(apply_url, json={}, headers=hdr(director))
    assert done.status_code == 200 and done.json()["status"] == "committed", done.text
    async with AsyncSessionLocal() as db:
        trip = (await db.execute(select(Trip).where(Trip.id == uuid.UUID(dep["trip_id"])))).scalar_one()
        assert trip.vehicle_id == vehicle_id and trip.sales_paused is False
        cells = (
            await db.execute(
                select(LegInventory.state_code, LegInventory.booking_item_id).where(LegInventory.trip_id == trip.id)
            )
        ).all()
        assert len(cells) == 39 * 2  # two legs, and none of the old coach's seats
        sold_items = {i for s, i in cells if s == "sold"}
        live = (
            await db.execute(
                select(BookingItem.id)
                .join(Booking, Booking.id == BookingItem.booking_id)
                .where(
                    BookingItem.trip_id == trip.id, BookingItem.item_state == "active", Booking.status == "confirmed"
                )
            )
        ).scalars().all()
        assert sold_items == set(live) and live


async def test_scanner_belongs_to_its_crew_member_and_boards_at_later_stops(client: httpx.AsyncClient):
    """FR-097, FR-099: the assigned crew member boards travelers until the trip ends, and nobody on a cancelled one."""
    guest = await _guest(client, "rider@example.com")
    crew = await login(client, "crew@pp01.obrs.kh")
    director = await login(client, "director@pp01.obrs.kh", with_mfa=True)
    dep = await _departure(client)
    bkg = await _reserve(client, guest, dep, _free(dep, "STANDARD"), "rider@example.com")
    await _pay(client, guest, bkg)
    credential = (await _detail(client, guest, bkg["pnr"]))["tickets"][0]["snapshot"]["opaque_credential"]

    async def device(code: str, staff_id: str) -> str:
        res = await client.post(
            f"{API}/device-assignments",
            json={
                "trip_id": dep["trip_id"], "device_code": code, "staff_id": staff_id,
                "expires_at": (datetime.now(timezone.utc) + timedelta(hours=6)).isoformat(),
            },
            headers=hdr(director),
        )
        assert res.status_code == 201, res.text
        return res.json()["id"]

    async def scan(device_id: str) -> httpx.Response:
        return await client.post(
            f"{API}/scans/board",
            json={
                "device_assignment_id": device_id, "trip_id": dep["trip_id"], "call_id": dep["from"],
                "opaque_credential": credential,
            },
            headers=hdr(crew),
        )

    async def set_status(value: str) -> None:
        async with AsyncSessionLocal() as db:
            await db.execute(update(Trip).where(Trip.id == uuid.UUID(dep["trip_id"])).values(status=value))
            await db.commit()

    foreign = await scan(await device("SCAN-OTHER", director["user"]["id"]))
    assert foreign.status_code == 403 and foreign.json()["error"]["code"] == "DEVICE_NOT_ASSIGNED"
    own = await device("SCAN-MINE", crew["user"]["id"])
    try:
        await set_status("cancelled")
        assert (await scan(own)).status_code == 409
        await set_status("departed")
        boarded = await scan(own)
        assert boarded.status_code == 200 and boarded.json()["accepted"] is True, boarded.text
    finally:
        await set_status("published")

    # Once someone is on board the coach cannot be swapped, which would issue them a second usable ticket
    async with AsyncSessionLocal() as db:
        current = (await db.execute(select(Trip.vehicle_id).where(Trip.id == uuid.UUID(dep["trip_id"])))).scalar_one()
        # V17 ran this departure until the swap above, so it is free at this time
        spare = (await db.execute(select(Vehicle.id).where(Vehicle.fleet_no == "V17"))).scalar_one()
    sw = await client.post(
        f"{API}/swaps",
        json={"trip_id": dep["trip_id"], "old_vehicle_id": str(current), "new_vehicle_id": str(spare)},
        headers=hdr(director),
    )
    refused = await client.post(f"{API}/swaps/{sw.json()['id']}/apply", json={}, headers=hdr(director))
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "BOARDING_STARTED"


async def test_promotion_ceiling_and_duplicate_capture_open_cases(client: httpx.AsyncClient):
    """FR-038, FR-073, FR-075: captured money that cannot buy travel is kept visible, and no ticket is issued."""
    guest = await _guest(client, "promo@example.com")
    dep = await _departure(client)
    bkg = await _reserve(client, guest, dep, _free(dep, "STANDARD"), "promo@example.com", promo_code="KHMER1")
    async with AsyncSessionLocal() as db:
        promo = (await db.execute(select(Promotion).where(Promotion.promo_code == "KHMER1"))).scalar_one()
        promo.max_uses = promo.redeemed_count
        await db.commit()
    res = await _pay(client, guest, bkg)
    assert res["outcome"] == "late_capture_reconciliation" and res["reason_code"] == "PROMO_CEILING_EXCEEDED"
    async with AsyncSessionLocal() as db:
        assert (
            await db.execute(select(Booking.status).where(Booking.id == uuid.UUID(bkg["id"])))
        ).scalar_one() == "expired"
        live = select(Ticket.item_id).where(Ticket.status == "issued").group_by(Ticket.item_id).having(func.count() > 1)
        assert (await db.execute(live)).all() == []


async def test_cancelled_departure_gives_a_full_refund_path(client: httpx.AsyncClient):
    """FR-104, FR-108, FR-109, AC-109: every traveler gets a case, and declining keeps the whole fare refundable."""
    guest = await _guest(client, "stranded@example.com")
    sup = await login(client, "supervisor@pp01.obrs.kh", with_mfa=True)
    director = await login(client, "director@pp01.obrs.kh", with_mfa=True)
    dep = await _departure(client)
    bkg = await _reserve(client, guest, dep, _free(dep, "STANDARD"), "stranded@example.com")
    await _pay(client, guest, bkg)
    item = (await _detail(client, guest, bkg["pnr"]))["items"][0]

    res = await client.post(
        f"{API}/trips/{dep['trip_id']}/cancel", json={"reason": "Flooded road"}, headers=hdr(director)
    )
    assert res.status_code == 200 and res.json()["reaccommodation_count"] >= 1, res.text
    cases = (await client.get(f"{API}/reaccommodations?page_size=100", headers=hdr(sup))).json()["items"]
    case = next(c for c in cases if c["item_id"] == item["id"])
    assert case["outcome_code"] == "PENDING_REVIEW"

    declined = await client.post(
        f"{API}/reaccommodations/{case['id']}/accept", json={"decision": "decline"}, headers=hdr(sup)
    )
    assert declined.status_code == 200, declined.text
    intents = (await client.get(f"{API}/payment-intents?page_size=100", headers=hdr(director))).json()["items"]
    intent = next(p for p in intents if p["booking_id"] == bkg["id"])
    stls = (await client.get(f"{API}/settlements?page_size=100", headers=hdr(director))).json()["items"]
    stl = next(s for s in stls if s["intent_id"] == intent["id"])
    rf = await client.post(
        f"{API}/refunds/request",
        json={"settlement_id": stl["id"], "cancel_id": declined.json()["cancellation_id"], "operation_key": "flood"},
        headers=hdr(guest),
    )
    assert rf.status_code == 200 and rf.json()["amount"] == item["fare"], rf.text

    # Everyone else is owed the same choice, including the traveler who had already boarded
    for other in cases:
        if other["outcome_code"] == "PENDING_REVIEW" and other["id"] != case["id"]:
            res = await client.post(
                f"{API}/reaccommodations/{other['id']}/accept", json={"decision": "decline"}, headers=hdr(sup)
            )
            assert res.status_code == 200 and res.json()["refund_eligible"] is True, res.text

    gone = (await client.get(f"{API}/trips/search?origin=PP&destination=SR&date={_tomorrow()}&travelers=1")).json()
    assert dep["trip_id"] not in {t["trip_id"] for t in gone["items"]}


async def test_passengers_cannot_reach_staff_data(client: httpx.AsyncClient):
    """SEC-02, SEC-03, BR-AUD-02: signing in is not enough for staff screens, and reports need their own right."""
    pax = await login(client, "passenger@pp01.obrs.kh")
    guest = await _guest(client, "curious@example.com")
    for auth in (pax, guest):
        for method, path, body in (
            ("GET", "/dashboard/summary", None),
            ("GET", "/reports/catalog", None),
            ("POST", "/reports/execute", {"report_code": "RPT-05"}),
            ("GET", "/reports/journal", None),
            ("GET", "/settings/rbac", None),
            ("GET", "/system/health", None),
            ("GET", "/notifications", None),
            ("GET", "/staff", None),
            ("GET", "/audit-events", None),
        ):
            res = await client.request(method, f"{API}{path}", json=body, headers=hdr(auth))
            assert res.status_code == 403, (path, res.status_code)

    crew = await login(client, "crew@pp01.obrs.kh")
    catalog = (await client.get(f"{API}/reports/catalog", headers=hdr(crew))).json()["items"]
    allowed = {r["code"] for r in catalog}
    for code in (f"RPT-{i:02d}" for i in range(1, 16)):
        res = await client.post(f"{API}/reports/execute", json={"report_code": code}, headers=hdr(crew))
        assert res.status_code == (200 if code in allowed else 403), (code, res.text)
    assert len(allowed) < 15


async def test_generic_routes_do_not_bypass_workflows(client: httpx.AsyncClient):
    """Appendix H, SEC-01: status and derived values change only through actions; foreign records are refused."""
    director = await login(client, "director@pp01.obrs.kh", with_mfa=True)
    admin = await login(client, "admin@pp01.obrs.kh", with_mfa=True)
    other = await login(client, "admin@sr02.obrs.kh", operator_code="SR02")
    bkg = (await client.get(f"{API}/bookings", headers=hdr(director))).json()["items"][0]
    for body in ({"status": "completed"}, {"total": "0.01"}):
        res = await client.patch(
            f"{API}/bookings/{bkg['id']}", json={**body, "row_version": bkg["row_version"]}, headers=hdr(director)
        )
        assert res.status_code in (403, 405, 422), res.text

    foreign = (await client.get(f"{API}/stations", headers=hdr(other))).json()["items"][0]
    route = (await client.get(f"{API}/routes", headers=hdr(director))).json()["items"][0]
    cross = await client.post(
        f"{API}/stop-calls",
        json={"route_id": route["id"], "station_id": foreign["id"], "ordinal": 99, "pickup": True, "dropoff": True},
        headers=hdr(director),
    )
    assert cross.status_code in (409, 422), cross.text

    escalate = await client.post(
        f"{API}/staff",
        json={"email": "root@pp01.obrs.kh", "full_name": "Root", "role_code": "SYS", "password": "Obrs@2026!"},
        headers=hdr(admin),
    )
    assert escalate.status_code == 403

    no_code = await client.post(f"{API}/auth/2fa/disable", json={}, headers=hdr(admin))
    assert no_code.status_code in (401, 422)


async def test_imports_validate_everything_and_replay_adds_nothing(client: httpx.AsyncClient):
    """FR-126, FR-127, AC-126, AC-127."""
    director = await login(client, "director@pp01.obrs.kh", with_mfa=True)

    async def stage(kind: str, rows: list) -> dict:
        res = await client.post(
            f"{API}/imports", json={"import_kind": kind, "source_rows": rows}, headers=hdr(director)
        )
        assert res.status_code == 201, res.text
        return (await client.post(f"{API}/imports/{res.json()['id']}/validate", json={}, headers=hdr(director))).json()

    good = {"route_code": "IMP1", "stops": ["PP", "BTB", "SR"], "distances_km": [290, 170]}
    bad = await stage("routes", [good, {"route_code": "IMP2", "stops": ["PP", "NOWHERE"]}])
    assert bad["status"] == "rejected" and bad["validation_report"][0]["row"] == 2
    blocked = await client.post(f"{API}/imports/{bad['id']}/commit", json={}, headers=hdr(director))
    assert blocked.status_code == 409
    assert (await stage("routes", [good, good]))["status"] == "rejected"
    assert (await stage("fleet", [{"fleet_no": "X1", "registration": "X", "layout_code": "NOPE", "capacity": 40}]))[
        "status"
    ] == "rejected"

    for expected in (1, 0):
        ok = await stage("routes", [good])
        assert ok["status"] == "validated", ok
        done = await client.post(f"{API}/imports/{ok['id']}/commit", json={}, headers=hdr(director))
        assert done.status_code == 200 and done.json()["created_count"] == expected, done.text

    fleet = await stage("fleet", [{"fleet_no": "IMP-BUS", "registration": "PP-9Z", "layout_code": "COACH-40", "capacity": 40}])
    assert (await client.post(f"{API}/imports/{fleet['id']}/commit", json={}, headers=hdr(director))).status_code == 200
    day = _tomorrow()
    row = {
        "service_code": "IMPT", "service_date": day, "route_code": "IMP1", "fleet_no": "IMP-BUS",
        "times": [f"{day}T08:00", f"{day}T12:00", f"{day}T15:00"],
    }
    assert (await stage("timetable", [{**row, "times": row["times"][::-1]}]))["status"] == "rejected"
    tt = await stage("timetable", [row])
    done = await client.post(f"{API}/imports/{tt['id']}/commit", json={}, headers=hdr(director))
    assert done.status_code == 200 and done.json()["created_count"] == 1, done.text
    async with AsyncSessionLocal() as db:
        assert (await db.execute(select(func.count(Route.id)).where(Route.route_code == "IMP1"))).scalar_one() == 1


async def test_worker_reports_real_delivery_and_raises_alerts(client: httpx.AsyncClient):
    """FR-124, FR-125, NFR-35, NFR-36."""
    async with AsyncSessionLocal() as db:
        tenant_id = (await db.execute(select(Booking.tenant_id).limit(1))).scalar_one()
        hold = Hold(**await _expired_hold_values(db, tenant_id))
        db.add(hold)
        case = ReconciliationCase(
            tenant_id=tenant_id, created_by="test", doc_number="REC-TEST-1", status="open",
            reason_code="UNMATCHED_PROVIDER_REF", created_at=datetime.now(timezone.utc) - timedelta(minutes=30),
        )
        db.add(case)
        queued = Message(
            tenant_id=tenant_id, created_by="test", purpose_code="SERVICE", channel="email",
            operation_key="worker-test", delivery_state="queued", recipient="x@example.com", body_preview="hi",
        )
        db.add(queued)
        await db.commit()
        hold_id, msg_id = hold.id, queued.id

    first = await run_sweep_iteration()
    assert first["alerts_raised"] == 2 and first["holds_expired"] >= 1 and first["messages_dispatched"] >= 1, first
    async with AsyncSessionLocal() as db:
        assert (await db.execute(select(Hold.status).where(Hold.id == hold_id))).scalar_one() == "expired"
        # No gateway is configured here, so the record says "simulated" and never claims "sent"
        assert (await db.execute(select(Message.delivery_state).where(Message.id == msg_id))).scalar_one() == "simulated"
        alerts = select(func.count(Notification.id)).where(Notification.created_by == "system:monitor")
        assert (await db.execute(alerts)).scalar_one() == 2
    assert (await run_sweep_iteration())["alerts_raised"] == 0  # unread alerts are not repeated


async def _expired_hold_values(db, tenant_id) -> dict:
    """A hold shaped like an existing one, already three minutes past its expiry."""
    src = (await db.execute(select(Hold).where(Hold.tenant_id == tenant_id).limit(1))).scalar_one()
    skip = {"id", "created_at", "updated_at", "row_version", "released_at"}
    values = {c.name: getattr(src, c.name) for c in Hold.__table__.columns if c.name not in skip}
    values.update(
        status="active", doc_number="HLD-TEST-1", expires_at=datetime.now(timezone.utc) - timedelta(minutes=3)
    )
    return values


async def test_provider_callback_replay_is_counted_once(client: httpx.AsyncClient):
    """FR-071, FR-074: an unknown capture is quarantined once, however often the provider repeats it."""
    event = {"provider_event_ref": "ghost-1", "provider_ref": "no-such-intent", "amount": "5.00", "currency": "USD"}
    first, second = await psp_callback(client, event), await psp_callback(client, event)
    assert first.status_code == 200 and second.status_code == 200
    assert second.json()["deduplicated"] is True


async def test_effective_dated_tax_rules_apply_by_service_date(client: httpx.AsyncClient):
    """SRS Section 10: Effective-dated TaxRule history resolves tax_rate_pct by trip service_date."""
    director = await login(client, "director@pp01.obrs.kh", with_mfa=True)
    dep = await _departure(client)
    tom = dep["service_date"]

    # Baseline quote uses seeded 0% VAT-0 rule
    q0 = await _quote(client, director, dep, ["STANDARD"])
    assert q0.status_code == 200, q0.text
    assert Decimal(q0.json()["fare_breakdown"]["tax_rate_pct"]) == Decimal("0.00")

    # Create a 10% effective-dated VAT rule covering tomorrow
    created = await client.post(
        f"{API}/tax-rules",
        json={
            "tax_code": "VAT-10",
            "display_name": "Cambodia Standard VAT 10%",
            "rate_pct": "10.00",
            "effective_from": tom,
            "effective_to": tom,
            "active": True,
        },
        headers=hdr(director),
    )
    assert created.status_code == 201, created.text
    rule_id = created.json()["id"]

    # Quote on tomorrow now applies 10% VAT ($12.00 net -> $1.20 tax + $2.00 fee = $15.20)
    q1 = await _quote(client, director, dep, ["STANDARD"])
    assert q1.status_code == 200, q1.text
    fb1 = q1.json()["fare_breakdown"]
    assert fb1["tax_code"] == "VAT-10"
    assert Decimal(fb1["tax_rate_pct"]) == Decimal("10.00")
    assert Decimal(fb1["tax_total"]) == Decimal("1.20")
    assert Decimal(q1.json()["amount"]) == Decimal("15.20")

    # Deactivate rule so subsequent tests stay on 0% baseline
    upd = await client.put(f"{API}/tax-rules/{rule_id}", json={"active": False}, headers=hdr(director))
    assert upd.status_code == 200 and upd.json()["active"] is False


async def test_exchange_difference_paid_in_cash_at_counter(client: httpx.AsyncClient):
    """FR-091: Counter staff settles a positive exchange fare_delta in cash against an open shift."""
    guest = await _guest(client, "cash-ex@obrs.kh")
    agent = await login(client, "agent@pp01.obrs.kh")
    dep = await _departure(client)
    std_seat = _free(dep, "STANDARD", 1)[0]
    vip_seat = _free(dep, "VIP", 1)[0]

    # Guest books and pays a STANDARD seat ($12) online
    bkg = await _reserve(client, guest, dep, [std_seat], "cash-ex@obrs.kh")
    await _pay(client, guest, bkg)
    ret = (await client.post(f"{API}/bookings/retrieve", json={"pnr": bkg["pnr"]}, headers=hdr(guest))).json()
    item_id = ret["items"][0]["id"]

    # Guest holds a VIP replacement seat ($16 -> +$4.00 difference) and proposes the exchange
    q_vip = (await _quote(client, guest, dep, ["VIP"])).json()
    h_vip = (await _hold(client, guest, dep, q_vip, [vip_seat])).json()
    ex_resp = await client.post(
        f"{API}/exchanges",
        json={"old_item_id": item_id, "new_hold_id": h_vip["id"], "operation_key": f"ex-cash-{item_id}"},
        headers=hdr(guest),
    )
    assert ex_resp.status_code == 201, ex_resp.text
    ex_id = ex_resp.json()["id"]

    prev = (await client.get(f"{API}/exchanges/{ex_id}/preview", headers=hdr(guest))).json()
    assert Decimal(prev["fare_delta"]) == Decimal("4.00")
    assert prev["counter_cash_eligible"] is True

    # Ensure agent has an open USD counter shift at PP (an earlier test may have closed the seeded shift)
    shifts = (await client.get(f"{API}/shifts", headers=hdr(agent))).json()["items"]
    if not any(s["status"] == "open" and s["currency"] == "USD" for s in shifts):
        pp_station_id = agent["assigned_station_ids"][0]
        opened = await client.post(
            f"{API}/shifts/open",
            json={"station_id": pp_station_id, "till_code": "TILL-PP-EX", "currency": "USD", "opening_float": "50.00"},
            headers=hdr(agent),
        )
        assert opened.status_code in (200, 201), opened.text

    # Counter agent settles the +$4.00 difference in cash against their open PP shift
    settled = await client.post(f"{API}/exchanges/{ex_id}/settle-cash", json={}, headers=hdr(agent))
    assert settled.status_code == 200, settled.text
    assert settled.json()["status"] == "secured"
    assert Decimal(settled.json()["settlement"]["amount"]) == Decimal("4.00")

    # Guest commits the secured exchange
    committed = await client.post(f"{API}/exchanges/{ex_id}/exchange", json={}, headers=hdr(guest))
    assert committed.status_code == 200, committed.text
    assert committed.json()["status"] == "committed"
    assert committed.json()["new_ticket"]["snapshot"]["seat_label"] == vip_seat["seat_label"]


async def test_exchange_to_cheaper_seat_opens_credit_refund(client: httpx.AsyncClient):
    """FR-091: Exchanging from VIP ($16) to STANDARD ($12) opens a $4.00 Refund request."""
    director = await login(client, "director@pp01.obrs.kh", with_mfa=True)
    dep = await _departure(client)
    vip_seat = _free(dep, "VIP", 1)[0]
    std_seat = _free(dep, "STANDARD", 1)[0]

    bkg = await _reserve(client, director, dep, [vip_seat], "downgrade@obrs.kh")
    await _pay(client, director, bkg)
    ret = (await client.post(f"{API}/bookings/retrieve", json={"pnr": bkg["pnr"]}, headers=hdr(director))).json()
    item_id = ret["items"][0]["id"]

    q_std = (await _quote(client, director, dep, ["STANDARD"])).json()
    h_std = (await _hold(client, director, dep, q_std, [std_seat])).json()
    ex = (
        await client.post(
            f"{API}/exchanges",
            json={"old_item_id": item_id, "new_hold_id": h_std["id"], "operation_key": f"ex-down-{item_id}"},
            headers=hdr(director),
        )
    ).json()

    prev = (await client.get(f"{API}/exchanges/{ex['id']}/preview", headers=hdr(director))).json()
    assert Decimal(prev["fare_delta"]) == Decimal("-4.00")
    assert Decimal(prev["credit_due"]) == Decimal("4.00")

    committed = await client.post(f"{API}/exchanges/{ex['id']}/exchange", json={}, headers=hdr(director))
    assert committed.status_code == 200, committed.text
    body = committed.json()
    assert body["status"] == "committed"
    assert body["credit_refund"] is not None
    assert body["credit_refund"]["status"] == "requested"
    assert Decimal(body["credit_refund"]["amount"]) == Decimal("4.00")


async def test_live_gateway_adapters_dispatch_when_configured(monkeypatch):
    """INT-01 / INT-02 / FR-083: Verify live SMTP, SMS webhook, and external PSP adapters execute when configured."""
    from app.services import gateway_service

    sent_emails: list[tuple[str, str, str]] = []
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.obrs.test")
    monkeypatch.setattr(gateway_service, "_send_smtp_sync", lambda r, s, b: sent_emails.append((r, s, b)))
    em = await gateway_service.deliver_outbound_message("email", "pax@obrs.kh", "Ticket", "Your QR ticket")
    assert em["mode"] == "smtp_live" and em["delivered"] is True
    assert len(sent_emails) == 1

    class _FakeResp:
        is_success = True
        status_code = 200
        def json(self):
            return {"checkout_url": "https://psp.example.com/pay/123"}

    class _FakeClient:
        def __init__(self, *a, **kw):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *a):
            return False
        async def post(self, url, **kw):
            return _FakeResp()

    monkeypatch.setattr(gateway_service.httpx, "AsyncClient", _FakeClient)
    monkeypatch.setattr(settings, "SMS_WEBHOOK_URL", "https://sms.example.com/send")
    sms = await gateway_service.deliver_outbound_message("sms", "+85512345678", "OTP", "123456")
    assert sms["mode"] == "sms_webhook_live" and sms["delivered"] is True

    monkeypatch.setattr(settings, "PSP_GATEWAY_URL", "https://psp.example.com/sessions")
    psp = await gateway_service.initiate_hosted_psp_session("int-1", "bkg-1", "14.00", "USD")
    assert psp["mode"] == "external_psp" and psp["checkout_url"] == "https://psp.example.com/pay/123"
    gh = gateway_service.check_gateways_health()
    assert gh["psp"]["configured"] is True and gh["email_smtp"]["configured"] is True and gh["sms_webhook"]["configured"] is True


async def test_record_labels_name_links_within_the_callers_rights(client: httpx.AsyncClient):
    """SEC-01, SEC-02: staff screens get names for linked records, but only those the role may see."""
    director = await login(client, "director@pp01.obrs.kh", with_mfa=True)
    crew = await login(client, "crew@pp01.obrs.kh")
    trip = (await client.get(f"{API}/trips?page_size=1", headers=hdr(director))).json()["items"][0]
    call = (await client.get(f"{API}/stop-calls?page_size=1", headers=hdr(director))).json()["items"][0]
    account = (await client.get(f"{API}/accounts?page_size=1", headers=hdr(director))).json()["items"][0]
    refs = {
        "trips": [trip["id"], str(uuid.uuid4())],
        "stop-calls": [call["id"]],
        "accounts": [account["id"]],
        "passwords": ["x"],
    }

    full = await client.post(f"{API}/record-labels", json={"refs": refs}, headers=hdr(director))
    assert full.status_code == 200, full.text
    assert full.json()["trips"] == {trip["id"]: f"{trip['service_code']} · {trip['service_date']}"}
    assert full.json()["stop-calls"][call["id"]].startswith(f"{call['ordinal']}. ")
    assert account["id"] in full.json()["accounts"] and "passwords" not in full.json()

    limited = (await client.post(f"{API}/record-labels", json={"refs": refs}, headers=hdr(crew))).json()
    assert trip["id"] in limited["trips"] and "accounts" not in limited

    guest = await _guest(client, "labels@example.com")
    assert (await client.post(f"{API}/record-labels", json={"refs": refs}, headers=hdr(guest))).status_code == 403
    bad = await client.post(f"{API}/record-labels", json={"refs": {"trips": ["nope"]}}, headers=hdr(director))
    assert bad.status_code == 422


async def test_every_desk_can_pick_a_departure_and_stop(client: httpx.AsyncClient):
    """FR-097: crew and pricing desks need timetable facts their roles cannot list, but no drafts or guests."""
    for email in ("crew@pp01.obrs.kh", "pricing@pp01.obrs.kh"):
        staff = await login(client, email)
        assert (await client.get(f"{API}/trips", headers=hdr(staff))).status_code == 403
        ref = (await client.get(f"{API}/desk-reference", headers=hdr(staff))).json()
        assert ref["stations"] and ref["routes"] and ref["stop_calls"] and ref["trips"]
        assert {t["status"] for t in ref["trips"]} <= {"published", "boarding", "departed"}
    guest = await _guest(client, "reference@example.com")
    assert (await client.get(f"{API}/desk-reference", headers=hdr(guest))).status_code == 403
