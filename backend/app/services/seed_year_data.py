"""Realistic 1-Year Historical Data Generator for ICT BMC OBRS (365 days + 7 days upcoming).

Run inside the backend container:
    python -m app.services.seed_year_data
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import random
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.security import generate_opaque_ticket_token, hash_password, sha256_hex, utc_now
from app.models import (
    Account,
    AuditEvent,
    BoardingEvent,
    Booking,
    BookingEvent,
    BookingItem,
    Calendar,
    Cancellation,
    CashMovement,
    Closing,
    Contact,
    CounterSale,
    Hold,
    HoldItem,
    Incident,
    JournalExport,
    Layout,
    LegInventory,
    Notice,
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
    TicketToken,
    Traveler,
    Trip,
    TripCall,
    Vehicle,
)

TAG = "seed_year_2026"
TZ_PP = timezone(timedelta(hours=7))

TRAVELER_NAMES = [
    ("Sok Vibol / សុខ វិបុល", "sok.vibol@gmail.com", "+85512881101"),
    ("Chan Sophea / ចាន់ សុភា", "chan.sophea@gmail.com", "+85512881102"),
    ("Ly Dara / លី ដារ៉ា", "ly.dara@obrs.kh", "+85517881103"),
    ("Keo Maly / កែវ ម៉ាលី", "keo.maly@gmail.com", "+85511881104"),
    ("Heng Rithy / ហេង រិទ្ធី", "heng.rithy@gmail.com", "+85516881105"),
    ("Nhem Sreyleak / ញ៉ែម ស្រីល័ក្ខ", "nhem.sreyleak@gmail.com", "+85577881106"),
    ("Vong Piseth / វង្ស ពិសិដ្ឋ", "vong.piseth@gmail.com", "+85589881107"),
    ("Khorn Channary / ខន ចាន់ណារី", "khorn.channary@gmail.com", "+85592881108"),
    ("Chhim Bopha / ឈឹម បុប្ផា", "chhim.bopha@gmail.com", "+85512881109"),
    ("Meas Sokha / មាស សុខា", "meas.sokha@gmail.com", "+85515881110"),
    ("Pich Visal / ពេជ្រ វិសាល", "pich.visal@gmail.com", "+85510881111"),
    ("Tep Kanha / ទេព កញ្ញា", "tep.kanha@gmail.com", "+85596881112"),
    ("Sun Makara / ស៊ុន មករា", "sun.makara@gmail.com", "+85593881113"),
    ("Ouk Rachana / អ៊ុក រចនា", "ouk.rachana@gmail.com", "+85581881114"),
    ("Emma Carter", "emma.carter@travelmail.com", "+85599881115"),
    ("Kenji Sato", "kenji.sato@jp-mail.jp", "+85588881116"),
    ("Lucas Martin", "lucas.martin@eurotrip.fr", "+85578881117"),
    ("Min-Ji Park", "minji.park@seoulmail.kr", "+85595881118"),
    ("Somchai Wattana", "somchai.w@bkkmail.th", "+85597881119"),
    ("Nguyen Minh Tuan", "tuan.nguyen@vnmail.vn", "+85586881120"),
]

INCIDENT_TEMPLATES = [
    ("DELAY", 25, "Heavy tropical rainfall along National Road 6 near Kampong Thom; 25-minute precautionary delay."),
    ("DELAY", 15, "Traffic congestion exiting Phnom Penh Chroy Changvar bridge during peak hour."),
    ("DELAY", 35, "Scheduled highway safety inspection checkpoint on Expressway E4."),
    ("VEHICLE_SWAP", 20, "Preventive A/C compressor check at Phnom Penh depot; swapped to standby coach."),
    ("SEAT_BLOCK", 0, "Rear row seat recline latch scheduled for workshop maintenance; seat temporarily blocked."),
]


def _month_season_factor(m: int) -> float:
    """Cambodia intercity bus seasonal demand curve."""
    return {
        1: 1.25,  # High tourist season
        2: 1.20,
        3: 1.05,
        4: 1.40,  # Khmer New Year peak
        5: 0.85,
        6: 0.80,
        7: 0.85,
        8: 0.90,
        9: 1.05,  # Pchum Ben
        10: 1.00,
        11: 1.35,  # Water Festival peak
        12: 1.30,  # Year-end peak
    }.get(m, 1.0)


async def generate_one_year_data(db: AsyncSession) -> dict[str, int]:
    existing = (
        await db.execute(select(func.count(Trip.id)).where(Trip.created_by == TAG))
    ).scalar_one()
    if existing and existing > 0:
        print(f"[seed_year_data] Already seeded ({existing} trips with created_by='{TAG}'). Skipping.")
        return {"skipped": 1, "existing_trips": int(existing)}

    rng = random.Random(20261210)
    now = utc_now()
    today_local = (now + timedelta(hours=7)).date()

    # Load primary tenant PP01 & base master data
    op = (await db.execute(select(Operator).where(Operator.operator_code == "PP01"))).scalar_one()
    tid = op.id

    routes = (await db.execute(select(Route).where(Route.tenant_id == tid))).scalars().all()
    rt_by_code = {r.route_code: r for r in routes}
    rt_pp_sr = rt_by_code["PP01"]
    rt_pp_shv = rt_by_code["PP02"]

    stations = (await db.execute(select(Station).where(Station.tenant_id == tid))).scalars().all()
    st_by_id = {s.id: s for s in stations}
    st_pp = next(s for s in stations if s.code == "PP")

    stop_calls = (await db.execute(select(StopCall).where(StopCall.tenant_id == tid).order_by(StopCall.ordinal.asc()))).scalars().all()
    calls_by_route: dict[uuid.UUID, list[StopCall]] = {}
    for sc in stop_calls:
        calls_by_route.setdefault(sc.route_id, []).append(sc)

    layout = (await db.execute(select(Layout).where(Layout.tenant_id == tid))).scalars().first()
    seats = (
        await db.execute(select(Seat).where(Seat.tenant_id == tid, Seat.layout_id == layout.id).order_by(Seat.seat_label.asc()))
    ).scalars().all()
    vehicles = (await db.execute(select(Vehicle).where(Vehicle.tenant_id == tid))).scalars().all()
    calendars = (await db.execute(select(Calendar).where(Calendar.tenant_id == tid))).scalars().all()
    cal_by_route = {c.route_id: c for c in calendars}
    policy = (await db.execute(select(Policy).where(Policy.tenant_id == tid))).scalars().first()

    staff_rows = (await db.execute(select(Staff).where(Staff.tenant_id == tid))).scalars().all()
    staff_by_role = {s.role_code: s for s in staff_rows}
    agent_staff = staff_by_role["AGENT"]
    crew_staff = staff_by_role["CREW"]
    sup_staff = staff_by_role["SUP"]
    fin_staff = staff_by_role["FIN"]

    # Add 12 realistic registered passenger accounts for richer customer directory
    pw_hash = hash_password("Obrs@2026!")
    existing_emails = set(
        (await db.execute(select(Account.email).where(Account.tenant_id == tid))).scalars().all()
    )
    pax_accounts: list[Account] = (
        await db.execute(select(Account).where(Account.tenant_id == tid))
    ).scalars().all()

    for full_name, email, phone in TRAVELER_NAMES[:12]:
        if email in existing_emails:
            continue
        parts = full_name.split(" / ")
        acct = Account(
            tenant_id=tid,
            created_by=TAG,
            operator_id=tid,
            email=email,
            full_name=parts[0],
            full_name_km=parts[1] if len(parts) > 1 else None,
            phone=phone,
            password_hash=pw_hash,
            locale="km" if len(parts) > 1 else "en",
            verified_at=now - timedelta(days=rng.randint(30, 350)),
        )
        db.add(acct)
        pax_accounts.append(acct)
    await db.flush()

    stats = {
        "trips": 0,
        "bookings": 0,
        "tickets": 0,
        "boarded": 0,
        "refunds": 0,
        "shifts": 0,
        "incidents": 0,
        "journal_rows": 0,
    }

    # Ordered FK-safe flush buffers per batch
    FLUSH_ORDER = [
        "shifts",
        "trips",
        "trip_calls",
        "quotes",
        "holds",
        "hold_items",
        "bookings",
        "contacts",
        "payment_intents",
        "settlements",
        "counter_sales",
        "cash_movements",
        "booking_events",
        "travelers",
        "booking_items",
        "leg_inventory",
        "tickets",
        "ticket_tokens",
        "boarding_events",
        "cancellations",
        "refunds",
        "journal_exports",
        "incidents",
        "notices",
        "closings",
        "audit_events",
    ]
    buf: dict[str, list] = {k: [] for k in FLUSH_ORDER}

    async def flush_batch() -> None:
        for tbl in FLUSH_ORDER:
            if buf[tbl]:
                db.add_all(buf[tbl])
                await db.flush()
                buf[tbl].clear()
        await db.commit()

    # Global monotonic counters for unique document numbers / PNRs / serials
    seq_trip = 1000
    seq_hold = 1000
    seq_bkg = 1000
    seq_pay = 1000
    seq_tkt = 1000
    seq_rfd = 1000
    seq_shf = 1000
    seq_inc = 1000

    # Generate 365 days of historical data + 5 upcoming days (today - 364 ... today + 5)
    start_day = today_local - timedelta(days=364)
    end_day = today_local + timedelta(days=5)
    total_days = (end_day - start_day).days + 1

    for offset in range(total_days):
        svc_date = start_day + timedelta(days=offset)
        is_past = svc_date < today_local
        is_recent_window = (today_local - timedelta(days=6)) <= svc_date <= today_local
        is_upcoming = svc_date > today_local

        season = _month_season_factor(svc_date.month)
        weekend_boost = 1.35 if svc_date.weekday() in (4, 5, 6) else 1.0

        # Open & close a historical Counter Cash Shift every 3 days (plus daily in the last 14 days)
        day_shift: Shift | None = None
        day_shift_receipts = Decimal("0.0000")
        if is_past and (offset % 3 == 0 or (today_local - svc_date).days <= 14):
            seq_shf += 1
            shift_open_ts = datetime.combine(svc_date, time(6, 30), tzinfo=TZ_PP).astimezone(timezone.utc)
            day_shift = Shift(
                id=uuid.uuid4(),
                tenant_id=tid,
                created_by=TAG,
                created_at=shift_open_ts,
                updated_at=shift_open_ts,
                doc_number=f"SHF-{svc_date.year}-{seq_shf:05d}",
                status="closed",
                station_id=st_pp.id,
                cashier_id=agent_staff.id,
                opening_float=Decimal("50.0000"),
                currency="USD",
                till_code="TILL-PP-01",
            )
            buf["shifts"].append(day_shift)
            stats["shifts"] += 1

        # Create 2 daily express trips (PP01 07:30 PP->BTB->SR and PP02 09:30 PP->SHV)
        route_specs = [
            (rt_pp_sr, f"Y1-{svc_date.strftime('%m%d')}", time(7, 30), 330, Decimal("12.0000"), Decimal("16.0000"), vehicles[0]),
            (rt_pp_shv, f"Y2-{svc_date.strftime('%m%d')}", time(9, 30), 180, Decimal("11.0000"), Decimal("15.0000"), vehicles[1 % len(vehicles)]),
        ]

        for route_obj, svc_code, dep_t, dur_mins, std_fare, vip_fare, veh in route_specs:
            seq_trip += 1
            dep_dt = datetime.combine(svc_date, dep_t, tzinfo=TZ_PP).astimezone(timezone.utc)
            arr_dt = dep_dt + timedelta(minutes=dur_mins)
            trip_status = "departed" if is_past else "published"

            trip = Trip(
                id=uuid.uuid4(),
                tenant_id=tid,
                created_by=TAG,
                created_at=dep_dt - timedelta(days=7),
                updated_at=dep_dt,
                doc_number=f"TRP-{svc_date.year}-{seq_trip:05d}",
                status=trip_status,
                route_id=route_obj.id,
                vehicle_id=veh.id,
                calendar_id=cal_by_route.get(route_obj.id).id if cal_by_route.get(route_obj.id) else None,
                service_date=svc_date,
                service_code=svc_code,
                layout_id=layout.id,
                scheduled_start=dep_dt,
                scheduled_end=arr_dt,
                sales_paused=False,
            )
            buf["trips"].append(trip)
            stats["trips"] += 1

            r_calls = calls_by_route[route_obj.id]
            num_legs = max(len(r_calls) - 1, 1)
            for idx_c, sc in enumerate(r_calls):
                frac = idx_c / max(len(r_calls) - 1, 1)
                c_dt = dep_dt + timedelta(minutes=int(dur_mins * frac))
                buf["trip_calls"].append(
                    TripCall(
                        tenant_id=tid,
                        created_by=TAG,
                        created_at=dep_dt - timedelta(days=7),
                        updated_at=dep_dt - timedelta(days=7),
                        pickup_local_date=svc_date,
                        trip_id=trip.id,
                        call_id=sc.id,
                        arrival_at=c_dt,
                        departure_at=c_dt + timedelta(minutes=10 if 0 < idx_c < len(r_calls) - 1 else 0),
                    )
                )

            # Determine how many bookings to generate on this departure
            if is_recent_window:
                n_bookings = rng.randint(4, 7)
            elif is_upcoming:
                n_bookings = rng.randint(3, 6)
            else:
                base_n = max(1, int(round(2.0 * season * weekend_boost)))
                n_bookings = rng.randint(max(1, base_n - 1), base_n + 2)

            # Populate LegInventory for recent & upcoming trips so seat maps and Dashboard Seat-Leg Load Queue work!
            populate_leg_inv = (today_local - timedelta(days=2)) <= svc_date <= end_day
            leg_inv_map: dict[tuple[uuid.UUID, int], LegInventory] = {}
            if populate_leg_inv:
                for s_obj in seats:
                    for leg_no in range(1, num_legs + 1):
                        li = LegInventory(
                            tenant_id=tid,
                            created_by=TAG,
                            trip_id=trip.id,
                            seat_id=s_obj.id,
                            leg_no=leg_no,
                            state_code="free",
                            version=1,
                        )
                        buf["leg_inventory"].append(li)
                        leg_inv_map[(s_obj.id, leg_no)] = li

            seat_cursor = 0
            from_call = r_calls[0]
            to_call = r_calls[-1]
            from_st = st_by_id[from_call.station_id]
            to_st = st_by_id[to_call.station_id]

            for _ in range(n_bookings):
                pax_cnt = rng.choices([1, 2, 3], weights=[55, 35, 10])[0]
                if seat_cursor + pax_cnt > len(seats):
                    break
                chosen_seats = seats[seat_cursor : seat_cursor + pax_cnt]
                seat_cursor += pax_cnt

                is_vip = chosen_seats[0].seat_class == "VIP"
                unit_fare = vip_fare if is_vip else std_fare
                gross_fare = unit_fare * pax_cnt
                booking_fee = Decimal("2.0000")
                promo_disc = Decimal("1.0000") * pax_cnt if rng.random() < 0.18 else Decimal("0.0000")
                total_amt = gross_fare - promo_disc + booking_fee

                # Channel & tender mix
                if day_shift is not None and rng.random() < 0.35:
                    channel = "counter"
                    tender_code = "CASH"
                else:
                    channel = rng.choices(["web", "mobile"], weights=[82, 18])[0]
                    tender_code = rng.choices(["KHQR_BAKONG", "HOSTED_CARD", "ABA_PAY"], weights=[48, 30, 22])[0]

                # Purchase timestamp (for recent_window keep purchased_at on svc_date so 7-day chart is accurate!)
                if is_recent_window:
                    purch_dt = datetime.combine(
                        svc_date, time(rng.randint(7, 20), rng.randint(0, 59)), tzinfo=TZ_PP
                    ).astimezone(timezone.utc)
                    if purch_dt > now:
                        purch_dt = now - timedelta(minutes=rng.randint(5, 180))
                else:
                    purch_dt = dep_dt - timedelta(hours=rng.randint(2, 72))

                seq_hold += 1
                seq_bkg += 1
                seq_pay += 1

                # Quote
                q = Quote(
                    id=uuid.uuid4(),
                    tenant_id=tid,
                    created_by=TAG,
                    created_at=purch_dt,
                    updated_at=purch_dt,
                    trip_id=trip.id,
                    from_call_id=from_call.id,
                    to_call_id=to_call.id,
                    amount=total_amt,
                    currency="USD",
                    expires_at=purch_dt + timedelta(minutes=15),
                    fare_breakdown={
                        "unit_fare": str(unit_fare),
                        "traveler_count": pax_cnt,
                        "gross_fare": str(gross_fare),
                        "discount_total": str(promo_disc),
                        "fees_total": str(booking_fee),
                        "fee_refundable": False,
                        "khr_equivalent": str(int(total_amt * Decimal("4000"))),
                    },
                    snapshot={"service_code": svc_code, "route": route_obj.display_name},
                )
                buf["quotes"].append(q)

                # Hold (consumed)
                h = Hold(
                    id=uuid.uuid4(),
                    tenant_id=tid,
                    created_by=TAG,
                    created_at=purch_dt,
                    updated_at=purch_dt,
                    doc_number=f"HLD-{svc_date.year}-{seq_hold:06d}",
                    status="consumed",
                    trip_id=trip.id,
                    quote_id=q.id,
                    owner_ref=f"staff:{agent_staff.id}" if channel == "counter" else f"pax:seed-{seq_bkg}",
                    owner_kind="counter" if channel == "counter" else "passenger",
                    expires_at=purch_dt + timedelta(minutes=10),
                )
                buf["holds"].append(h)
                for idx_s, s_obj in enumerate(chosen_seats):
                    buf["hold_items"].append(
                        HoldItem(
                            tenant_id=tid,
                            created_by=TAG,
                            created_at=purch_dt,
                            updated_at=purch_dt,
                            hold_id=h.id,
                            seat_id=s_obj.id,
                            from_call_id=from_call.id,
                            to_call_id=to_call.id,
                            traveler_ref=f"T{idx_s + 1}",
                        )
                    )

                # Decide if this booking is later cancelled/refunded (~6% on past/recent days)
                will_refund = (is_past or is_recent_window) and rng.random() < 0.065
                bkg_status = "cancelled" if will_refund else "confirmed"
                pnr_code = f"OB{svc_date.strftime('%y%m')}{seq_bkg:04d}"
                acct_pick = rng.choice(pax_accounts) if channel != "counter" and rng.random() < 0.65 else None
                trv_profile = rng.choice(TRAVELER_NAMES)

                bkg = Booking(
                    id=uuid.uuid4(),
                    tenant_id=tid,
                    created_by=TAG,
                    created_at=purch_dt,
                    updated_at=purch_dt,
                    doc_number=f"BKG-{svc_date.year}-{seq_bkg:06d}",
                    status=bkg_status,
                    origin_service_date=svc_date,
                    hold_id=h.id,
                    quote_id=q.id,
                    pnr=pnr_code,
                    currency="USD",
                    total=total_amt,
                    fee_total=booking_fee,
                    fee_refundable=False,
                    channel=channel,
                    account_id=acct_pick.id if acct_pick else None,
                    policy_id=policy.id,
                    purchased_at=purch_dt,
                )
                buf["bookings"].append(bkg)
                stats["bookings"] += 1

                ct = Contact(
                    tenant_id=tid,
                    created_by=TAG,
                    created_at=purch_dt,
                    updated_at=purch_dt,
                    booking_id=bkg.id,
                    contact_value=trv_profile[2] if channel == "counter" else trv_profile[1],
                    channel="sms" if channel == "counter" else "email",
                    purpose="service",
                    verified_at=purch_dt,
                )
                buf["contacts"].append(ct)

                # PaymentIntent & Settlement
                pi = PaymentIntent(
                    id=uuid.uuid4(),
                    tenant_id=tid,
                    created_by=TAG,
                    created_at=purch_dt,
                    updated_at=purch_dt,
                    doc_number=f"PAY-{svc_date.year}-{seq_pay:06d}",
                    status="captured",
                    booking_id=bkg.id,
                    amount=total_amt,
                    currency="USD",
                    provider_ref=f"PSP-{svc_date.strftime('%Y%m%d')}-{seq_pay:06d}",
                    operation_key=f"year-pay-{seq_pay:06d}",
                    tender_code=tender_code,
                )
                buf["payment_intents"].append(pi)

                stl = Settlement(
                    id=uuid.uuid4(),
                    tenant_id=tid,
                    created_by=TAG,
                    created_at=purch_dt,
                    intent_id=pi.id,
                    amount=total_amt,
                    currency="USD",
                    captured_at=purch_dt,
                    tender_currency="USD",
                    tender_amount=total_amt,
                    rate_snapshot=Decimal("4000.00000000"),
                )
                buf["settlements"].append(stl)

                # Balanced Double-Entry Sale Journal: DR 100 Cash/PSP, CR 230 Deferred Ticket Liability
                ev_sale = f"SALE:{pnr_code}"
                buf["journal_exports"].extend(
                    [
                        JournalExport(
                            tenant_id=tid,
                            created_by=TAG,
                            created_at=purch_dt,
                            updated_at=purch_dt,
                            settlement_id=stl.id,
                            event_ref=ev_sale,
                            debit=total_amt,
                            credit=Decimal("0.0000"),
                            currency="USD",
                            account_code="100",
                            account_name="Cash & PSP Clearing",
                            description=f"Ticket sale {pnr_code} ({tender_code})",
                        ),
                        JournalExport(
                            tenant_id=tid,
                            created_by=TAG,
                            created_at=purch_dt,
                            updated_at=purch_dt,
                            settlement_id=stl.id,
                            event_ref=ev_sale,
                            debit=Decimal("0.0000"),
                            credit=total_amt,
                            currency="USD",
                            account_code="230",
                            account_name="Deferred Ticket Liability",
                            description=f"Ticket sale {pnr_code} ({channel})",
                        ),
                    ]
                )
                stats["journal_rows"] += 2

                # Counter sale & cash movement
                if channel == "counter" and day_shift is not None:
                    day_shift_receipts += total_amt
                    buf["counter_sales"].append(
                        CounterSale(
                            tenant_id=tid,
                            created_by=TAG,
                            created_at=purch_dt,
                            updated_at=purch_dt,
                            booking_id=bkg.id,
                            shift_id=day_shift.id,
                            agent_id=agent_staff.id,
                            tender_type="CASH",
                        )
                    )
                    buf["cash_movements"].append(
                        CashMovement(
                            tenant_id=tid,
                            created_by=TAG,
                            created_at=purch_dt,
                            shift_id=day_shift.id,
                            booking_id=bkg.id,
                            amount=total_amt,
                            movement_type="RECEIPT",
                        )
                    )

                # BookingEvent
                buf["booking_events"].append(
                    BookingEvent(
                        tenant_id=tid,
                        created_by=TAG,
                        created_at=purch_dt,
                        booking_id=bkg.id,
                        event_code="BOOKING_CONFIRMED",
                        actor_ref=f"channel:{channel}",
                        occurred_at=purch_dt,
                        operation_key=f"yr-confirm-{seq_bkg:06d}",
                        delivery_state="sent",
                    )
                )

                # Travelers, BookingItems, Tickets, BoardingEvents
                first_item: BookingItem | None = None
                for idx_t, s_obj in enumerate(chosen_seats):
                    seq_tkt += 1
                    t_prof = trv_profile if idx_t == 0 else rng.choice(TRAVELER_NAMES)
                    trv = Traveler(
                        id=uuid.uuid4(),
                        tenant_id=tid,
                        created_by=TAG,
                        created_at=purch_dt,
                        updated_at=purch_dt,
                        booking_id=bkg.id,
                        name_display=t_prof[0],
                        category="ADULT",
                    )
                    buf["travelers"].append(trv)

                    item = BookingItem(
                        id=uuid.uuid4(),
                        tenant_id=tid,
                        created_by=TAG,
                        created_at=purch_dt,
                        updated_at=purch_dt,
                        booking_id=bkg.id,
                        traveler_id=trv.id,
                        seat_id=s_obj.id,
                        from_call_id=from_call.id,
                        to_call_id=to_call.id,
                        fare=unit_fare,
                        trip_id=trip.id,
                        policy_id=policy.id,
                        item_state="cancelled" if will_refund else "active",
                    )
                    buf["booking_items"].append(item)
                    if first_item is None:
                        first_item = item

                    if populate_leg_inv and not will_refund:
                        for leg_no in range(1, num_legs + 1):
                            li = leg_inv_map.get((s_obj.id, leg_no))
                            if li:
                                li.state_code = "sold"
                                li.hold_id = h.id
                                li.booking_item_id = item.id

                    # Determine ticket status
                    if will_refund:
                        tkt_status = "void"
                    elif is_past:
                        tkt_status = rng.choices(["boarded", "active"], weights=[92, 8])[0]
                    else:
                        tkt_status = "active"

                    serial_no = f"TKT-{svc_date.year}-{seq_tkt:06d}"
                    tkt = Ticket(
                        id=uuid.uuid4(),
                        tenant_id=tid,
                        created_by=TAG,
                        created_at=purch_dt,
                        updated_at=purch_dt,
                        doc_number=serial_no,
                        status=tkt_status,
                        item_id=item.id,
                        serial=serial_no,
                        revision=1,
                        issued_at=purch_dt,
                        snapshot={
                            "pnr": pnr_code,
                            "traveler_name": t_prof[0],
                            "seat_label": s_obj.seat_label,
                            "service_code": svc_code,
                            "from_station_code": from_st.code,
                            "to_station_code": to_st.code,
                            "service_date": svc_date.isoformat(),
                        },
                    )
                    buf["tickets"].append(tkt)
                    stats["tickets"] += 1

                    # Ticket token for upcoming/recent tickets
                    if populate_leg_inv and tkt_status == "active":
                        tok_raw, tok_digest = generate_opaque_ticket_token()
                        buf["ticket_tokens"].append(
                            TicketToken(
                                tenant_id=tid,
                                created_by=TAG,
                                created_at=purch_dt,
                                updated_at=purch_dt,
                                ticket_id=tkt.id,
                                token_digest=tok_digest,
                                valid_until=arr_dt + timedelta(hours=6),
                                active=True,
                                opaque_preview=tok_raw[:24],
                            )
                        )

                    if tkt_status == "boarded":
                        stats["boarded"] += 1
                        buf["boarding_events"].append(
                            BoardingEvent(
                                tenant_id=tid,
                                created_by=TAG,
                                created_at=dep_dt - timedelta(minutes=rng.randint(5, 25)),
                                ticket_id=tkt.id,
                                event_code="BOARDED",
                                actor_id=crew_staff.id,
                                reason_code="GATE_QR_SCAN",
                            )
                        )

                # Revenue recognition for past completed non-refunded trips: DR 230 / CR 410
                if is_past and not will_refund:
                    ev_rev = f"REV:{pnr_code}"
                    buf["journal_exports"].extend(
                        [
                            JournalExport(
                                tenant_id=tid,
                                created_by=TAG,
                                created_at=arr_dt,
                                updated_at=arr_dt,
                                settlement_id=stl.id,
                                event_ref=ev_rev,
                                debit=total_amt,
                                credit=Decimal("0.0000"),
                                currency="USD",
                                account_code="230",
                                account_name="Deferred Ticket Liability",
                                description=f"Recognized revenue on departure {svc_code}",
                            ),
                            JournalExport(
                                tenant_id=tid,
                                created_by=TAG,
                                created_at=arr_dt,
                                updated_at=arr_dt,
                                settlement_id=stl.id,
                                event_ref=ev_rev,
                                debit=Decimal("0.0000"),
                                credit=total_amt,
                                currency="USD",
                                account_code="410",
                                account_name="Passenger Fare Revenue",
                                description=f"Earned fare revenue {pnr_code}",
                            ),
                        ]
                    )
                    stats["journal_rows"] += 2

                # Cancellation + Settled Refund + Balanced Reversal Journal: DR 230 / CR 100
                if will_refund and first_item is not None:
                    seq_rfd += 1
                    penalty = Decimal("2.0000") * pax_cnt
                    refund_amt = max(Decimal("0.0000"), gross_fare - promo_disc - penalty)
                    rfd_ts = min(now - timedelta(minutes=5), purch_dt + timedelta(hours=2))
                    can = Cancellation(
                        id=uuid.uuid4(),
                        tenant_id=tid,
                        created_by=TAG,
                        created_at=rfd_ts,
                        updated_at=rfd_ts,
                        item_id=first_item.id,
                        policy_id=policy.id,
                        reason_code="PASSENGER_REQUEST",
                        requested_at=rfd_ts,
                        penalty=penalty,
                        state_code="committed",
                    )
                    buf["cancellations"].append(can)

                    if refund_amt > 0:
                        rfd = Refund(
                            tenant_id=tid,
                            created_by=TAG,
                            created_at=rfd_ts,
                            updated_at=rfd_ts,
                            doc_number=f"RFD-{svc_date.year}-{seq_rfd:06d}",
                            status="settled",
                            idempotency_digest=sha256_hex(f"yr-rfd-{seq_rfd}"),
                            cancel_id=can.id,
                            settlement_id=stl.id,
                            amount=refund_amt,
                            provider_ref=f"PSP-RFD-{seq_rfd:06d}",
                            operation_key=f"yr-rfd-{seq_rfd:06d}",
                            requested_by=staff_by_role["CARE"].id,
                            approved_by=fin_staff.id,
                            currency="USD",
                        )
                        buf["refunds"].append(rfd)
                        stats["refunds"] += 1

                        ev_rfd = f"REFUND:{pnr_code}"
                        buf["journal_exports"].extend(
                            [
                                JournalExport(
                                    tenant_id=tid,
                                    created_by=TAG,
                                    created_at=rfd_ts,
                                    updated_at=rfd_ts,
                                    settlement_id=stl.id,
                                    event_ref=ev_rfd,
                                    debit=refund_amt,
                                    credit=Decimal("0.0000"),
                                    currency="USD",
                                    account_code="230",
                                    account_name="Deferred Ticket Liability",
                                    description=f"Refund reversal {pnr_code}",
                                ),
                                JournalExport(
                                    tenant_id=tid,
                                    created_by=TAG,
                                    created_at=rfd_ts,
                                    updated_at=rfd_ts,
                                    settlement_id=stl.id,
                                    event_ref=ev_rfd,
                                    debit=Decimal("0.0000"),
                                    credit=refund_amt,
                                    currency="USD",
                                    account_code="100",
                                    account_name="Cash & PSP Clearing",
                                    description=f"Settled refund payout {pnr_code}",
                                ),
                            ]
                        )
                        stats["journal_rows"] += 2

            # Occasional realistic operational incident (~1 every 20 days)
            if is_past and route_obj.id == rt_pp_sr.id and offset % 20 == 7:
                seq_inc += 1
                itype, dmins, note = rng.choice(INCIDENT_TEMPLATES)
                inc = Incident(
                    id=uuid.uuid4(),
                    tenant_id=tid,
                    created_by=TAG,
                    created_at=dep_dt,
                    updated_at=dep_dt,
                    doc_number=f"INC-{svc_date.year}-{seq_inc:05d}",
                    status="resolved",
                    trip_id=trip.id,
                    incident_type=itype,
                    opened_at=dep_dt,
                    note=note,
                    delay_minutes=dmins,
                )
                buf["incidents"].append(inc)
                buf["notices"].append(
                    Notice(
                        tenant_id=tid,
                        created_by=TAG,
                        created_at=dep_dt,
                        updated_at=dep_dt,
                        incident_id=inc.id,
                        audience_code="ACTIVE_TRAVELERS",
                        locale="en",
                        message_text=f"Service {svc_code} update: {note}",
                        revision=1,
                        published=True,
                    )
                )
                stats["incidents"] += 1

        # Close historical shift with realistic closing count & occasional small variance
        if day_shift is not None:
            expected_cash = Decimal("50.0000") + day_shift_receipts
            variance = Decimal("0.0000")
            flagged = False
            if rng.random() < 0.06:
                variance = rng.choice([Decimal("-2.0000"), Decimal("1.0000")])
                flagged = True
            close_ts = datetime.combine(svc_date, time(19, 30), tzinfo=TZ_PP).astimezone(timezone.utc)
            buf["closings"].append(
                Closing(
                    tenant_id=tid,
                    created_by=TAG,
                    created_at=close_ts,
                    updated_at=close_ts,
                    shift_id=day_shift.id,
                    counted=expected_cash + variance,
                    expected=expected_cash,
                    variance=variance,
                    reviewed_by=sup_staff.id,
                    disposition_note="Variance reviewed and approved by station supervisor." if flagged else "Balanced till close.",
                    variance_flagged=flagged,
                )
            )
            buf["audit_events"].append(
                AuditEvent(
                    tenant_id=tid,
                    created_by=TAG,
                    created_at=close_ts,
                    actor_ref=f"staff:{agent_staff.email}",
                    event_type="SHIFT_CLOSED",
                    target_ref=f"shift:{day_shift.doc_number}",
                    occurred_at=close_ts,
                    reason_text=f"Closed till {day_shift.till_code} with expected ${expected_cash:.2f}",
                )
            )

        # Flush & commit every 15 days so memory stays flat and inserts are blazing fast
        if offset % 15 == 14 or offset == total_days - 1:
            await flush_batch()

    print(f"[seed_year_data] Completed 1-year realistic dataset: {stats}")
    return stats


async def main() -> None:
    async with AsyncSessionLocal() as db:
        await generate_one_year_data(db)


if __name__ == "__main__":
    asyncio.run(main())
