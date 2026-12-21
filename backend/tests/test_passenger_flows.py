"""What passengers and desks do end to end: cancel, change, travel both ways, be moved, and reset a password."""

from datetime import timedelta
from decimal import Decimal
import uuid

import httpx
import pytest
from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.create_operator import create_operator
from app.models import Account, Booking, Hold, LegInventory, Notification, Trip, TripCall
from app.services.domain_service import publish_trip_service
from conftest import hdr, login
from test_srs_controls import API, _departure, _detail, _free, _guest, _hold, _pay, _quote, _reserve


async def _leg(client: httpx.AsyncClient, trip: dict) -> dict:
    res = await client.get(f"{API}/trips/{trip['id']}/availability")
    assert res.status_code == 200, res.text
    av = res.json()
    return {"trip_id": trip["id"], "from": av["from_call_id"], "to": av["to_call_id"], "seats": av["seat_list"]}


async def _clone(code: str, days: int, new_code: str) -> dict:
    """Publish another departure like a seeded one, so each test has trips of its own."""
    async with AsyncSessionLocal() as db:
        base = (await db.execute(select(Trip).where(Trip.service_code == code))).scalar_one()
        calls = (await db.execute(select(TripCall).where(TripCall.trip_id == base.id))).scalars().all()
        shift = timedelta(days=days)
        trip = Trip(
            tenant_id=base.tenant_id, created_by="test", doc_number=f"TRP-{new_code}", status="draft",
            route_id=base.route_id, vehicle_id=base.vehicle_id, calendar_id=base.calendar_id,
            service_date=base.service_date + shift, service_code=new_code, layout_id=base.layout_id,
            scheduled_start=base.scheduled_start + shift, scheduled_end=base.scheduled_end + shift,
        )
        db.add(trip)
        await db.flush()
        for c in calls:
            db.add(
                TripCall(
                    tenant_id=base.tenant_id, created_by="test", trip_id=trip.id, call_id=c.call_id,
                    pickup_local_date=c.pickup_local_date + shift, arrival_at=c.arrival_at + shift,
                    departure_at=c.departure_at + shift,
                )
            )
        await db.flush()
        await publish_trip_service(db, base.tenant_id, "test", trip)
        await db.commit()
        return {"id": str(trip.id), "route_id": str(trip.route_id)}


async def _published(client: httpx.AsyncClient, auth: dict) -> list[dict]:
    rows = (await client.get(f"{API}/trips?status=published&page_size=200", headers=hdr(auth))).json()["items"]
    return sorted(rows, key=lambda t: t["scheduled_start"])


async def test_passenger_cancellation_opens_one_refund_for_review(client: httpx.AsyncClient):
    """FR-092, FR-093, SEC-05: a passenger who cancels gets a refund request, a message, and staff are told."""
    guest = await _guest(client, "goodbye@example.com")
    dep = await _departure(client)
    bkg = await _reserve(client, guest, dep, _free(dep, "STANDARD", 2), "goodbye@example.com")
    await _pay(client, guest, bkg)
    item = (await _detail(client, guest, bkg["pnr"]))["items"][0]

    async with AsyncSessionLocal() as db:
        before = (
            await db.execute(
                select(func.count(Notification.id)).where(Notification.title == "Refund waiting for approval")
            )
        ).scalar_one()
    first = await client.post(
        f"{API}/cancellations/{item['id']}/cancel", json={"reason": "ILLNESS", "operation_key": "bye"}, headers=hdr(guest)
    )
    assert first.status_code == 200, first.text
    assert [r["amount"] for r in first.json()["refunds"]] == [first.json()["refundable_amount"]] == ["10.00"]
    again = await client.post(
        f"{API}/cancellations/{item['id']}/cancel", json={"reason": "ILLNESS", "operation_key": "bye"}, headers=hdr(guest)
    )
    assert again.status_code == 200 and again.json()["refunds"] == first.json()["refunds"]
    seen = await _detail(client, guest, bkg["pnr"])
    assert [(r["status"], r["amount"]) for r in seen["refunds"]] == [("requested", "10.00")]
    async with AsyncSessionLocal() as db:
        after = (
            await db.execute(
                select(func.count(Notification.id)).where(
                    Notification.title == "Refund waiting for approval", Notification.recipient_staff_id.is_not(None)
                )
            )
        ).scalar_one()
    assert after > before


async def test_exchange_stays_on_the_journey_that_was_sold(client: httpx.AsyncClient):
    """FR-090, FR-091: only the same two stops are offered, and a hold on another route is refused."""
    director = await login(client, "director@pp01.obrs.kh", with_mfa=True)
    guest = await _guest(client, "elsewhere@example.com")
    stranger = await _guest(client, "stranger@example.com")
    dep = await _departure(client)
    bkg = await _reserve(client, guest, dep, _free(dep, "STANDARD"), "elsewhere@example.com")
    await _pay(client, guest, bkg)
    item = (await _detail(client, guest, bkg["pnr"]))["items"][0]

    trips = {t["id"]: t for t in await _published(client, director)}
    home = trips[dep["trip_id"]]["route_id"]
    offered = await client.get(f"{API}/booking-items/{item['id']}/departures", headers=hdr(guest))
    assert offered.status_code == 200 and offered.json()["items"], offered.text
    for option in offered.json()["items"]:
        assert trips[option["trip_id"]]["route_id"] == home
        assert item["seat_id"] not in {s["seat_id"] for s in option["seats"]} or not option["is_current"]
        for seat in option["seats"]:
            assert Decimal(seat["fare_delta"]) == Decimal(seat["fare"]) - Decimal(item["fare"])
    hidden = await client.get(f"{API}/booking-items/{item['id']}/departures", headers=hdr(stranger))
    assert hidden.status_code == 404

    other = await _leg(client, next(t for t in trips.values() if t["route_id"] != home))
    q = await _quote(client, guest, other, ["STANDARD"])
    hold = await _hold(client, guest, other, q.json(), _free(other, "STANDARD"))
    assert hold.status_code == 201, hold.text
    refused = await client.post(
        f"{API}/exchanges",
        json={"old_item_id": item["id"], "new_hold_id": hold.json()["id"], "operation_key": "ex-away"},
        headers=hdr(guest),
    )
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "DIFFERENT_JOURNEY", refused.text


async def test_supervisor_moves_a_stranded_traveler_in_one_step(client: httpx.AsyncClient):
    """FR-108, AC-108: the reviewer picks an offered seat; it is secured and the ticket reissued together."""
    director = await login(client, "director@pp01.obrs.kh", with_mfa=True)
    sup = await login(client, "supervisor@pp01.obrs.kh", with_mfa=True)
    guest = await _guest(client, "moveme@example.com")
    dep = await _leg(client, await _clone("T01", 5, "X05"))
    await _clone("T01", 6, "X06")
    bkg = await _reserve(client, guest, dep, _free(dep, "STANDARD", 2), "moveme@example.com")
    await _pay(client, guest, bkg)
    items = (await _detail(client, guest, bkg["pnr"]))["items"]
    cancelled = await client.post(f"{API}/trips/{dep['trip_id']}/cancel", json={"reason": "Breakdown"}, headers=hdr(director))
    assert cancelled.status_code == 200, cancelled.text
    cases = (await client.get(f"{API}/reaccommodations?page_size=200", headers=hdr(sup))).json()["items"]
    by_item = {c["item_id"]: c for c in cases if c["outcome_code"] == "PENDING_REVIEW"}

    # A dispatcher has no access to changes, but answers these cases too
    disp = await login(client, "dispatch@pp01.obrs.kh")
    offer = (await client.get(f"{API}/reaccommodations/{by_item[items[0]['id']]['id']}/departures", headers=hdr(disp))).json()
    assert offer["pnr"] == bkg["pnr"] and offer["contact"] == "moveme@example.com" and offer["traveler_name"]
    options = offer["items"]
    assert options == (await client.get(f"{API}/booking-items/{items[0]['id']}/departures", headers=hdr(sup))).json()["items"]
    private = await client.get(f"{API}/reaccommodations/{by_item[items[0]['id']]['id']}/departures", headers=hdr(guest))
    assert private.status_code in (401, 403)
    assert options and dep["trip_id"] not in {o["trip_id"] for o in options}
    seat = options[0]["seats"][0]
    body = {"decision": "accept", "trip_id": options[0]["trip_id"], "seat_id": seat["seat_id"]}
    moved = await client.post(f"{API}/reaccommodations/{by_item[items[0]['id']]['id']}/accept", json=body, headers=hdr(sup))
    assert moved.status_code == 200 and moved.json()["outcome_code"] == "ACCEPTED_CONFIRMED", moved.text
    # The same seat cannot be given away twice, and the refusal leaves the second case open
    taken = await client.post(f"{API}/reaccommodations/{by_item[items[1]['id']]['id']}/accept", json=body, headers=hdr(sup))
    assert taken.status_code == 409 and taken.json()["error"]["code"] == "SEAT_NOT_AVAILABLE", taken.text

    # The other traveler answers by themselves: cancelling a withdrawn trip costs nothing and closes the case
    own = await client.post(f"{API}/cancellations/{items[1]['id']}/cancel", json={"reason": "TRIP"}, headers=hdr(guest))
    assert own.status_code == 200 and own.json()["refundable_amount"] == items[1]["fare"], own.text
    closed = (await client.get(f"{API}/reaccommodations/{by_item[items[1]['id']]['id']}", headers=hdr(sup))).json()
    assert closed["outcome_code"] == "DECLINED_REFUND_ELIGIBLE"
    after = {i["id"]: i for i in (await _detail(client, guest, bkg["pnr"]))["items"]}
    assert after[items[0]["id"]]["trip_id"] == options[0]["trip_id"]
    assert after[items[0]["id"]]["fare"] == items[0]["fare"]


async def test_round_trip_is_one_booking_and_one_payment(client: httpx.AsyncClient):
    """One PNR and one payment buy both legs; each leg is still changed on its own, and they expire together."""
    director = await login(client, "director@pp01.obrs.kh", with_mfa=True)
    guest = await _guest(client, "bothways@example.com")
    there, home = await _clone("T01", 10, "X10"), await _clone("T04", 10, "X11")
    out, back = await _leg(client, there), await _leg(client, home)

    async def held(leg: dict, count: int = 2) -> dict:
        seats = _free(leg, "STANDARD", count)
        q = await _quote(client, guest, leg, ["STANDARD"] * count)
        assert q.status_code == 200, q.text
        h = await _hold(client, guest, leg, q.json(), seats)
        assert h.status_code == 201, h.text
        return {**h.json(), "amount": Decimal(q.json()["amount"])}

    first, second = await held(out), await held(back)
    people = [{"name_display": "Sok Dara", "category": "ADULT"}, {"name_display": "Chan Lina", "category": "ADULT"}]
    contact = {"contact_value": "bothways@example.com", "channel": "email"}
    wrong_way = await client.post(
        f"{API}/bookings",
        json={"hold_id": second["id"], "return_hold_id": first["id"], "travelers": people, "contact": contact},
        headers=hdr(guest),
    )
    assert wrong_way.status_code == 409 and wrong_way.json()["error"]["code"] == "RETURN_BEFORE_ARRIVAL"
    made = await client.post(
        f"{API}/bookings",
        json={"hold_id": first["id"], "return_hold_id": second["id"], "travelers": people, "contact": contact},
        headers=hdr(guest),
    )
    assert made.status_code == 201, made.text
    bkg = made.json()
    assert Decimal(bkg["total"]) == first["amount"] + second["amount"]
    paid = await _pay(client, guest, bkg)
    assert paid["outcome"] == "confirmed" and Decimal(paid["intent"]["amount"]) == Decimal(bkg["total"])

    detail = await _detail(client, guest, bkg["pnr"])
    assert len(detail["items"]) == 4 and len({i["traveler_id"] for i in detail["items"]}) == 2
    assert [i["trip_id"] for i in detail["items"]].count(out["trip_id"]) == 2
    assert len({t["serial"] for t in detail["tickets"]}) == 4
    async with AsyncSessionLocal() as db:
        unowned = await db.execute(
            select(func.count(LegInventory.id)).where(
                LegInventory.state_code == "sold",
                LegInventory.booking_item_id.in_([uuid.UUID(i["id"]) for i in detail["items"]]),
            )
        )
        assert unowned.scalar_one() >= 4

    # Giving up one leg leaves the other three entitlements alone
    leg = next(i for i in detail["items"] if i["trip_id"] == back["trip_id"])
    gone = await client.post(f"{API}/cancellations/{leg['id']}/cancel", json={"reason": "PLANS"}, headers=hdr(guest))
    assert gone.status_code == 200 and gone.json()["booking_status"] == "confirmed", gone.text
    states = [i["item_state"] for i in (await _detail(client, guest, bkg["pnr"]))["items"]]
    assert sorted(states) == ["active", "active", "active", "cancelled"]

    # An unpaid round trip that loses one hold frees the other leg too
    guest = guest2 = await _guest(client, "toolate@example.com")
    a, b = await held(await _leg(client, there), 1), await held(await _leg(client, home), 1)
    unpaid = await client.post(
        f"{API}/bookings",
        json={"hold_id": a["id"], "return_hold_id": b["id"], "travelers": people[:1], "contact": contact},
        headers=hdr(guest2),
    )
    assert unpaid.status_code == 201, unpaid.text
    freed = await client.post(f"{API}/holds/{b['id']}/release", json={}, headers=hdr(director))
    assert freed.status_code == 200, freed.text
    async with AsyncSessionLocal() as db:
        status = (await db.execute(select(Hold.status).where(Hold.id == uuid.UUID(a["id"])))).scalar_one()
        booking = (await db.execute(select(Booking.status).where(Booking.id == uuid.UUID(unpaid.json()["id"])))).scalar_one()
    assert (status, booking) == ("released", "expired")


async def test_forgotten_password_is_reset_with_an_emailed_code(client: httpx.AsyncClient):
    """SEC-08, SEC-27: the code works once and only here, old sessions end, and unknown e-mails get the same answer."""
    email, new_pw = "passenger@pp01.obrs.kh", "Brand-New-2026"
    old = await login(client, email)
    unknown = await client.post(f"{API}/auth/password/forgot", json={"email": "nobody@example.com"})
    asked = await client.post(f"{API}/auth/password/forgot", json={"email": email})
    assert unknown.status_code == asked.status_code == 200
    assert unknown.json()["status"] == asked.json()["status"] and "challenge_code_preview" not in unknown.json()
    body = {"challenge_id": asked.json()["challenge_id"], "code": asked.json()["challenge_code_preview"]}

    as_guest = await client.post(f"{API}/auth/challenge", json=body)
    assert as_guest.status_code == 401
    weak = await client.post(f"{API}/auth/password/reset", json={**body, "new_password": "short"})
    wrong = await client.post(f"{API}/auth/password/reset", json={**body, "code": "000000", "new_password": new_pw})
    assert weak.status_code == 400 and wrong.status_code == 401
    done = await client.post(f"{API}/auth/password/reset", json={**body, "new_password": new_pw})
    assert done.status_code == 200, done.text
    twice = await client.post(f"{API}/auth/password/reset", json={**body, "new_password": "Another-2026"})
    assert twice.status_code == 401
    assert (await client.get(f"{API}/auth/me", headers=hdr(old))).status_code == 401
    assert (await client.post(f"{API}/auth/login", json={"email": email, "password": "Obrs@2026!"})).status_code == 401
    assert (await login(client, email, new_pw))["principal_type"] == "passenger"

    # A staff e-mail is only reachable through the staff form, and 2FA still applies afterwards
    sup = "supervisor@pp01.obrs.kh"
    assert "challenge_code_preview" not in (await client.post(f"{API}/auth/password/forgot", json={"email": sup})).json()
    ask = (await client.post(f"{API}/auth/password/forgot", json={"email": sup, "principal_type": "staff"})).json()
    ok = await client.post(
        f"{API}/auth/password/reset",
        json={"challenge_id": ask["challenge_id"], "code": ask["challenge_code_preview"], "new_password": new_pw},
    )
    assert ok.status_code == 200, ok.text
    back = await client.post(f"{API}/auth/login", json={"email": sup, "password": new_pw, "require_mfa": True})
    assert back.json().get("mfa_required") is True
    for _ in range(5):
        last = await client.post(f"{API}/auth/password/forgot", json={"email": "nobody@example.com"})
    assert last.status_code == 429


async def test_a_new_installation_gets_its_first_administrator(client: httpx.AsyncClient):
    """Production starts without demo accounts: one command makes the company and somebody who can sign in."""
    async with AsyncSessionLocal() as db:
        password = await create_operator(db, "new1", "New Bus Co.", "Owner@Example.com", "Sok Owner")
        with pytest.raises(ValueError):
            await create_operator(db, "NEW1", "New Bus Co.", "owner@example.com", "Sok Owner")
    codes = [o["operator_code"] for o in (await client.get(f"{API}/public/operators")).json()["items"]]
    assert "NEW1" in codes
    res = await client.post(
        f"{API}/auth/login", json={"operator_code": "NEW1", "email": "owner@example.com", "password": password}
    )
    assert res.status_code == 200 and res.json()["principal_type"] == "staff", res.text
    stations = await client.get(f"{API}/stations", headers=hdr(res.json()))
    assert stations.status_code == 200 and stations.json()["items"] == []


async def test_counter_takes_the_difference_and_hands_over_the_new_ticket(client: httpx.AsyncClient):
    """FR-091: the agent finds the waiting change by PNR; one step records the cash and reissues the ticket once."""
    guest = await _guest(client, "paycash@example.com")
    agent = await login(client, "agent@pp01.obrs.kh")
    dep = await _leg(client, await _clone("T01", 15, "X15"))
    vip = _free(dep, "VIP")
    bkg = await _reserve(client, guest, dep, _free(dep, "STANDARD"), "paycash@example.com")
    await _pay(client, guest, bkg)
    item = (await _detail(client, guest, bkg["pnr"]))["items"][0]
    hold = (await _hold(client, guest, dep, (await _quote(client, guest, dep, ["VIP"])).json(), vip)).json()
    change = await client.post(
        f"{API}/exchanges",
        json={"old_item_id": item["id"], "new_hold_id": hold["id"], "operation_key": "ex-counter"},
        headers=hdr(guest),
    )
    assert change.status_code == 201, change.text
    waiting = (await _detail(client, agent, bkg["pnr"]))["unpaid_changes"]
    assert [(w["exchange_id"], w["item_id"]) for w in waiting] == [(change.json()["id"], item["id"])]
    assert Decimal(waiting[0]["amount_due"]) > 0

    shifts = (await client.get(f"{API}/shifts", headers=hdr(agent))).json()["items"]
    mine = next((s for s in shifts if s["status"] == "open" and s["currency"] == "USD"), None)
    if not mine:
        opened = await client.post(
            f"{API}/shifts/open",
            json={"station_id": agent["assigned_station_ids"][0], "till_code": "TILL-X", "currency": "USD", "opening_float": "50.00"},
            headers=hdr(agent),
        )
        assert opened.status_code in (200, 201), opened.text
        mine = opened.json()
    url, body = f"{API}/exchanges/{waiting[0]['exchange_id']}/settle-cash", {"shift_id": mine["id"], "finish": True}
    done = await client.post(url, json=body, headers={**hdr(agent), "Idempotency-Key": "desk-1"})
    assert done.status_code == 200 and done.json()["committed"]["status"] == "committed", done.text
    again = await client.post(url, json=body, headers={**hdr(agent), "Idempotency-Key": "desk-1"})
    assert again.status_code == 200, again.text
    after = await _detail(client, agent, bkg["pnr"])
    assert after["unpaid_changes"] == []
    assert [i["seat_id"] for i in after["items"] if i["item_state"] == "active"] == [vip[0]["seat_id"]]


async def _code(client: httpx.AsyncClient, contact: str) -> dict:
    res = await client.post(f"{API}/auth/passenger/code", json={"contact": contact})
    assert res.status_code == 200, res.text
    return res.json()


async def _sign_in(client: httpx.AsyncClient, contact: str) -> dict:
    sent = await _code(client, contact)
    res = await client.post(
        f"{API}/auth/passenger/verify",
        json={"challenge_id": sent["challenge_id"], "code": sent["challenge_code_preview"], "locale": "km"},
    )
    assert res.status_code == 200, res.text
    return res.json()


async def test_a_phone_code_opens_one_account_and_finds_it_again(client: httpx.AsyncClient):
    first = await _sign_in(client, "012 999 111")
    user = first["user"]
    assert first["created"] and first["principal_type"] == "passenger"
    assert (user["phone"], user["email"], user["locale"], user["has_password"]) == ("+85512999111", None, "km", False)

    named = await client.patch(
        f"{API}/accounts/{user['id']}", json={"full_name": "Sok Nita", "row_version": user["row_version"]},
        headers=hdr(first),
    )
    assert named.status_code == 200, named.text
    again = await _sign_in(client, "+855 (0)12-999-111")
    assert not again["created"] and again["user"]["id"] == user["id"] and again["user"]["full_name"] == "Sok Nita"
    me = (await client.get(f"{API}/auth/me", headers=hdr(again))).json()
    assert me["user"]["phone"] == "+85512999111" and me["user"]["has_password"] is False

    # The number is how this person signs in, so the form cannot change it or mark one as confirmed
    for change in ({"phone": "+85512999222"}, {"phone_verified_at": "2026-12-20T00:00:00Z"}):
        res = await client.patch(
            f"{API}/accounts/{user['id']}", json={**change, "row_version": me["user"]["row_version"]}, headers=hdr(again)
        )
        assert res.status_code in (403, 422), res.text


async def test_a_phone_account_books_with_its_own_number(client: httpx.AsyncClient):
    pax = await _sign_in(client, "+85512999333")
    dep = await _departure(client)
    bkg = await _reserve(client, pax, dep, _free(dep, "STANDARD", 1), "+85512999333")
    await _pay(client, pax, bkg)
    assert (await _detail(client, pax, bkg["pnr"]))["status"] in ("confirmed", "ticketed")
    mine = (await client.get(f"{API}/bookings", headers=hdr(pax))).json()["items"]
    assert [b["pnr"] for b in mine] == [bkg["pnr"]]


async def test_an_email_code_opens_the_existing_account_only_for_its_owner(client: httpx.AsyncClient):
    auth = await _sign_in(client, "Passenger@PP01.obrs.kh")
    assert not auth["created"] and auth["user"]["full_name"] == "Sok Dara" and auth["user"]["has_password"]

    # Somebody else's account carries this number without proof: its real owner must not land in there
    async with AsyncSessionLocal() as db:
        seeded = (await db.execute(select(Account).where(Account.email == "passenger@pp01.obrs.kh"))).scalar_one()
        seeded.phone = "+85512345678"
        await db.commit()
    other = await _sign_in(client, "012345678")
    assert other["created"] and other["user"]["id"] != auth["user"]["id"]


async def test_sign_in_codes_cannot_be_guessed_reused_or_swapped(client: httpx.AsyncClient):
    sent = await _code(client, "codes@example.com")
    body = {"challenge_id": sent["challenge_id"], "code": sent["challenge_code_preview"]}
    assert (await client.post(f"{API}/auth/challenge", json=body)).status_code == 401
    for _ in range(5):
        wrong = await client.post(f"{API}/auth/passenger/verify", json={**body, "code": "000000"})
        assert wrong.status_code == 401
    assert (await client.post(f"{API}/auth/passenger/verify", json=body)).status_code == 429

    sent = await _code(client, "codes@example.com")
    body = {"challenge_id": sent["challenge_id"], "code": sent["challenge_code_preview"]}
    assert (await client.post(f"{API}/auth/passenger/verify", json=body)).status_code == 200
    assert (await client.post(f"{API}/auth/passenger/verify", json=body)).status_code == 401

    guest = (
        await client.post(f"{API}/auth/challenge", json={"contact_value": "codes@example.com", "action": "checkout"})
    ).json()
    body = {"challenge_id": guest["challenge_id"], "code": guest["challenge_code_preview"]}
    assert (await client.post(f"{API}/auth/passenger/verify", json=body)).status_code == 401

    for _ in range(3):
        await _code(client, "codes@example.com")
    blocked = await client.post(f"{API}/auth/passenger/code", json={"contact": "codes@example.com"})
    assert blocked.status_code == 429
    for wrong_contact in ("", "nobody", "a@b", "12"):
        res = await client.post(f"{API}/auth/passenger/code", json={"contact": wrong_contact})
        assert res.status_code == 422, wrong_contact
