"""Idempotent Production & Demo Seeder for ICT BMC OBRS v1.0 (Appendix I & All 12 Roles)."""

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import DEFAULT_RBAC_MATRIX
from app.core.security import compute_totp_code, generate_totp_secret, hash_password, utc_now
from app.models import (
    Account,
    Assignment,
    Calendar,
    Distance,
    FareRule,
    FeeRule,
    Layout,
    Notification,
    Operator,
    Policy,
    Preference,
    Promotion,
    RolePermission,
    Route,
    Seat,
    Shift,
    Staff,
    Station,
    StopCall,
    TaxRule,
    Trip,
    TripCall,
    Vehicle,
)
from app.services.common import next_document_number
from app.services.domain_service import (
    acquire_seat_hold,
    create_pending_booking,
    create_price_quote,
    finalize_booking_confirmation,
    publish_trip_service,
)
from app.models import CashMovement, CounterSale, PaymentIntent, Settlement

DEMO_TOTP_SECRET = "JBSWY3DPEHPK3PXP"  # Deterministic demo base32 TOTP secret for testing & UI hint


def _build_40_seat_coach_grid() -> tuple[list[dict], list[dict]]:
    """FR-019 & FR-020: 10 rows x 5 cols (cols 1,2 = A,B; col 3 = AISLE; cols 4,5 = C,D) + row 0 DRIVER -> 40 sellable seats with leading zeros 01A..10D."""
    cells: list[dict] = [
        {"deck": 1, "row": 0, "col": 1, "kind": "driver", "label": "DRV"},
        {"deck": 1, "row": 0, "col": 3, "kind": "aisle", "label": ""},
    ]
    seats: list[dict] = []
    col_letters = {1: "A", 2: "B", 4: "C", 5: "D"}
    for r in range(1, 11):
        for c in range(1, 6):
            if c == 3:
                cells.append({"deck": 1, "row": r, "col": c, "kind": "aisle", "label": ""})
            else:
                lbl = f"{r:02d}{col_letters[c]}"
                s_class = "VIP" if r <= 2 else "STANDARD"
                acc = ["WHEELCHAIR_ACCESS", "PRIORITY_FRONT"] if r == 1 and c in (1, 2) else []
                cells.append({"deck": 1, "row": r, "col": c, "kind": "seat", "label": lbl, "seat_class": s_class})
                seats.append(
                    {
                        "seat_label": lbl,
                        "deck": 1,
                        "row_no": r,
                        "col_no": c,
                        "seat_class": s_class,
                        "accessibility_features": acc,
                    }
                )
    return cells, seats


async def seed_database(db: AsyncSession) -> None:
    existing_op = (await db.execute(select(Operator).where(Operator.operator_code == "PP01"))).scalar_one_or_none()
    if existing_op:
        return

    now = utc_now()
    pw_hash = hash_password("Obrs@2026!")

    # 1. Primary Operator PP01 (Mekong Express Cambodia) & Secondary Tenant Op2 (SR02 - Angkor Transit for tenant isolation AC-001)
    op1_id = uuid.uuid4()
    op1 = Operator(
        id=op1_id,
        tenant_id=op1_id,
        created_by="seed",
        operator_code="PP01",
        display_name="ICT BMC Mekong Express Lines",
        display_name_km="ក្រុមហ៊ុនរថយន្តក្រុង អាយស៊ីធី ប៊ីអឹមស៊ី មេគង្គអិចប្រេស",
        default_zone="Asia/Phnom_Penh",
        sales_enabled=True,
        base_currency="USD",
        secondary_currency="KHR",
        exchange_rate_khr=Decimal("4000.0000"),
        tax_rate_pct=Decimal("0.0000"),
        hold_ttl_seconds=600,
        phone="+855 23 998 800",
        email="ops@pp01.obrs.kh",
        address="#88 Street 102, Daun Penh, Phnom Penh, Cambodia",
    )
    op2_id = uuid.uuid4()
    op2 = Operator(
        id=op2_id,
        tenant_id=op2_id,
        created_by="seed",
        operator_code="SR02",
        display_name="Angkor Heritage Coach Co.",
        display_name_km="ក្រុមហ៊ុនរថយន្តក្រុង អង្គរហេរីថេក",
        default_zone="Asia/Phnom_Penh",
        sales_enabled=True,
        base_currency="USD",
        secondary_currency="KHR",
        exchange_rate_khr=Decimal("4050.0000"),
        tax_rate_pct=Decimal("0.0000"),
        hold_ttl_seconds=600,
        phone="+855 63 765 400",
        email="ops@sr02.obrs.kh",
        address="National Road 6, Svay Dangkum, Siem Reap, Cambodia",
    )
    db.add_all([op1, op2])
    await db.flush()

    # Seed RBAC Matrix rows for both tenants
    for tid in (op1_id, op2_id):
        for role_code, mod_map in DEFAULT_RBAC_MATRIX.items():
            for mod_code, flags in mod_map.items():
                db.add(
                    RolePermission(
                        tenant_id=tid,
                        created_by="seed",
                        role_code=role_code,
                        module_code=mod_code,
                        flags_json=flags,
                    )
                )

    # 2. Stations for PP01 (Appendix I: Phnom Penh PP, Battambang BTB, Siem Reap SR, Sihanoukville SHV)
    st_pp = Station(
        tenant_id=op1_id,
        created_by="seed",
        code="PP",
        display_name="Phnom Penh Central Terminal",
        display_name_km="ស្ថានីយ៍រថយន្តក្រុងកណ្តាលភ្នំពេញ",
        boarding_address="Gate A, #88 Sisowath Quay, Daun Penh, Phnom Penh",
        boarding_address_km="ច្រក A ផ្ទះលេខ ៨៨ តីរវិថីព្រះស៊ីសុវត្ថិ រាជធានីភ្នំពេញ",
        zone="Asia/Phnom_Penh",
        latitude=Decimal("11.5730"),
        longitude=Decimal("104.9260"),
    )
    st_btb = Station(
        tenant_id=op1_id,
        created_by="seed",
        code="BTB",
        display_name="Battambang Riverside Station",
        display_name_km="ស្ថានីយ៍រថយន្តក្រុងបាត់ដំបង",
        boarding_address="Bay 2, Street 3, Krong Battambang",
        boarding_address_km="ចំណតទី ២ ផ្លូវលេខ ៣ ក្រុងបាត់ដំបង",
        zone="Asia/Phnom_Penh",
        latitude=Decimal("13.0957"),
        longitude=Decimal("103.2022"),
    )
    st_sr = Station(
        tenant_id=op1_id,
        created_by="seed",
        code="SR",
        display_name="Siem Reap Angkor Terminal",
        display_name_km="ស្ថានីយ៍រថយន្តក្រុងសៀមរាបអង្គរ",
        boarding_address="Platform 1, National Road 6, Krong Siem Reap",
        boarding_address_km="វេទិកាទី ១ ផ្លូវជាតិលេខ ៦ ក្រុងសៀមរាប",
        zone="Asia/Phnom_Penh",
        latitude=Decimal("13.3633"),
        longitude=Decimal("103.8564"),
    )
    st_shv = Station(
        tenant_id=op1_id,
        created_by="seed",
        code="SHV",
        display_name="Sihanoukville Coastal Terminal",
        display_name_km="ស្ថានីយ៍រថយន្តក្រុងព្រះសីហនុ",
        boarding_address="Ekareach Street, Sangkat Buon, Preah Sihanouk",
        boarding_address_km="វិថីឯករាជ្យ សង្កាត់ទី៤ ក្រុងព្រះសីហនុ",
        zone="Asia/Phnom_Penh",
        latitude=Decimal("10.6275"),
        longitude=Decimal("103.5221"),
    )
    db.add_all([st_pp, st_btb, st_sr, st_shv])

    # Tenant 2 station & route with same route_code PP01 to prove tenant isolation (AC-001)
    st_op2 = Station(
        tenant_id=op2_id,
        created_by="seed",
        code="SR",
        display_name="Angkor North Depot",
        display_name_km="ចំណតអង្គរខាងជើង",
        boarding_address="Charles de Gaulle Blvd, Siem Reap",
        zone="Asia/Phnom_Penh",
        latitude=Decimal("13.3800"),
        longitude=Decimal("103.8600"),
    )
    db.add(st_op2)
    await db.flush()

    db.add(
        Route(
            tenant_id=op2_id,
            created_by="seed",
            operator_id=op2_id,
            route_code="PP01",
            display_name="SR02 Isolated Route PP01",
            revision=1,
            active=True,
        )
    )

    # 3. Staff accounts across all SRS roles (password: Obrs@2026!)
    staff_specs = [
        ("director@pp01.obrs.kh", "Chantha Sok", "សុខ ចន្ថា", "SYS", True, st_pp.id),
        ("admin@pp01.obrs.kh", "Vannak Chea", "ជា វណ្ណៈ", "ADM", True, st_pp.id),
        ("planner@pp01.obrs.kh", "Sopheak Lim", "លឹម សុភ័ក្រ", "PLAN", False, st_pp.id),
        ("pricing@pp01.obrs.kh", "Bopha Meas", "មាស បុប្ផា", "PRICE", False, st_pp.id),
        ("dispatch@pp01.obrs.kh", "Rithy Nhem", "ញ៉ែម រិទ្ធី", "DISP", False, st_pp.id),
        ("support@pp01.obrs.kh", "Kalyana Pich", "ពេជ្រ កល្យាណ", "CARE", False, st_pp.id),
        ("agent@pp01.obrs.kh", "Daraheng Keo", "កែវ តារាហេង", "AGENT", False, st_pp.id),
        ("finance@pp01.obrs.kh", "Sreyneang Ouk", "អ៊ុក ស្រីនាង", "FIN", True, st_pp.id),
        ("crew@pp01.obrs.kh", "Visal Chhim", "ឈឹម វិសាល", "CREW", False, st_pp.id),
        ("auditor@pp01.obrs.kh", "Piseth Hang", "ហង្ស ពិសិដ្ឋ", "AUD", False, st_pp.id),
        ("supervisor@pp01.obrs.kh", "Narith Sam", "សំ ណារិទ្ធ", "SUP", True, st_pp.id),
    ]
    staff_by_role: dict[str, Staff] = {}
    for email, name_en, name_km, role, mfa_on, def_st in staff_specs:
        stf = Staff(
            tenant_id=op1_id,
            created_by="seed",
            operator_id=op1_id,
            email=email,
            full_name=name_en,
            full_name_km=name_km,
            phone="+855 12 888 100",
            role_code=role,
            enabled=True,
            password_hash=pw_hash,
            totp_secret=DEMO_TOTP_SECRET if mfa_on else generate_totp_secret(),
            totp_enabled=mfa_on,
            default_station_id=def_st,
        )
        db.add(stf)
        staff_by_role[role] = stf

    op2_admin = Staff(
        tenant_id=op2_id,
        created_by="seed",
        operator_id=op2_id,
        email="admin@sr02.obrs.kh",
        full_name="SR02 Operator Admin",
        role_code="SYS",
        enabled=True,
        password_hash=pw_hash,
        totp_secret=DEMO_TOTP_SECRET,
        totp_enabled=False,
        default_station_id=st_op2.id,
    )
    db.add(op2_admin)
    await db.flush()

    # Active station assignments (PP station assigned to AGENT, SUP, SYS, CREW, FIN)
    valid_from = now - timedelta(days=30)
    valid_until = now + timedelta(days=365)
    for rcode in ("SYS", "ADM", "AGENT", "SUP", "FIN", "CREW", "DISP"):
        db.add(
            Assignment(
                tenant_id=op1_id,
                created_by="seed",
                staff_id=staff_by_role[rcode].id,
                station_id=st_pp.id,
                scope_code="COUNTER_AND_GATE",
                valid_from=valid_from,
                valid_until=valid_until,
            )
        )
    # Give SUP and SYS access to BTB and SR too (while AGENT only has PP -> proving AC-005!)
    for rcode in ("SYS", "SUP"):
        for extra_st in (st_btb, st_sr, st_shv):
            db.add(
                Assignment(
                    tenant_id=op1_id,
                    created_by="seed",
                    staff_id=staff_by_role[rcode].id,
                    station_id=extra_st.id,
                    scope_code="SUPERVISOR_ALL",
                    valid_from=valid_from,
                    valid_until=valid_until,
                )
            )

    # 4. Route PP01 (PP -> BTB -> SR) & Route PP02 (PP -> SHV)
    rt_pp_sr = Route(
        tenant_id=op1_id,
        created_by="seed",
        operator_id=op1_id,
        route_code="PP01",
        display_name="Phnom Penh → Battambang → Siem Reap Express",
        revision=1,
        active=True,
    )
    rt_pp_shv = Route(
        tenant_id=op1_id,
        created_by="seed",
        operator_id=op1_id,
        route_code="PP02",
        display_name="Phnom Penh → Sihanoukville Expressway",
        revision=1,
        active=True,
    )
    # The way back, so a round trip can be sold
    rt_sr_pp = Route(
        tenant_id=op1_id,
        created_by="seed",
        operator_id=op1_id,
        route_code="PP03",
        display_name="Siem Reap → Phnom Penh Express",
        revision=1,
        active=True,
    )
    db.add_all([rt_pp_sr, rt_pp_shv, rt_sr_pp])
    await db.flush()

    sc1 = StopCall(tenant_id=op1_id, created_by="seed", route_id=rt_pp_sr.id, station_id=st_pp.id, ordinal=1, pickup=True, dropoff=False)
    sc2 = StopCall(tenant_id=op1_id, created_by="seed", route_id=rt_pp_sr.id, station_id=st_btb.id, ordinal=2, pickup=True, dropoff=True)
    sc3 = StopCall(tenant_id=op1_id, created_by="seed", route_id=rt_pp_sr.id, station_id=st_sr.id, ordinal=3, pickup=False, dropoff=True)

    sc2_1 = StopCall(tenant_id=op1_id, created_by="seed", route_id=rt_pp_shv.id, station_id=st_pp.id, ordinal=1, pickup=True, dropoff=False)
    sc2_2 = StopCall(tenant_id=op1_id, created_by="seed", route_id=rt_pp_shv.id, station_id=st_shv.id, ordinal=2, pickup=False, dropoff=True)
    sc3_1 = StopCall(tenant_id=op1_id, created_by="seed", route_id=rt_sr_pp.id, station_id=st_sr.id, ordinal=1, pickup=True, dropoff=False)
    sc3_2 = StopCall(tenant_id=op1_id, created_by="seed", route_id=rt_sr_pp.id, station_id=st_pp.id, ordinal=2, pickup=False, dropoff=True)
    db.add_all([sc1, sc2, sc3, sc2_1, sc2_2, sc3_1, sc3_2])
    await db.flush()

    db.add_all(
        [
            Distance(tenant_id=op1_id, created_by="seed", start_call_id=sc1.id, end_call_id=sc2.id, distance_km=Decimal("291.0000")),
            Distance(tenant_id=op1_id, created_by="seed", start_call_id=sc2.id, end_call_id=sc3.id, distance_km=Decimal("172.0000")),
            Distance(tenant_id=op1_id, created_by="seed", start_call_id=sc2_1.id, end_call_id=sc2_2.id, distance_km=Decimal("187.0000")),
            Distance(tenant_id=op1_id, created_by="seed", start_call_id=sc3_1.id, end_call_id=sc3_2.id, distance_km=Decimal("317.00")),
        ]
    )

    # 5. Layout (40-seat coach) & Fleet Vehicles (V17, V18, V22)
    cells_40, seats_40 = _build_40_seat_coach_grid()
    lay_40 = Layout(
        tenant_id=op1_id,
        created_by="seed",
        operator_id=op1_id,
        layout_code="COACH-40",
        display_name="40-Seat Executive Intercity Coach (2+2)",
        revision=1,
        published=True,
        layout_cells=cells_40,
    )
    db.add(lay_40)
    await db.flush()

    seat_by_label: dict[str, Seat] = {}
    for s_meta in seats_40:
        s_obj = Seat(
            tenant_id=op1_id,
            created_by="seed",
            layout_id=lay_40.id,
            seat_label=s_meta["seat_label"],
            deck=s_meta["deck"],
            row_no=s_meta["row_no"],
            col_no=s_meta["col_no"],
            seat_class=s_meta["seat_class"],
            sellable=True,
            accessibility_features=s_meta["accessibility_features"],
        )
        db.add(s_obj)
        seat_by_label[s_meta["seat_label"]] = s_obj

    v17 = Vehicle(tenant_id=op1_id, created_by="seed", layout_id=lay_40.id, fleet_no="V17", registration="PP-3A-1701", capacity=40, available=True)
    v18 = Vehicle(tenant_id=op1_id, created_by="seed", layout_id=lay_40.id, fleet_no="V18", registration="PP-3A-1802", capacity=40, available=True)
    v19 = Vehicle(tenant_id=op1_id, created_by="seed", layout_id=lay_40.id, fleet_no="V19", registration="PP-3A-1903", capacity=40, available=True)
    db.add_all([v17, v18, v19])
    await db.flush()

    # 6. Calendars & Published Trips (today + tomorrow + day after, including T01 fixture)
    today_local = (now + timedelta(hours=7)).date()
    svc_tomorrow = today_local + timedelta(days=1)
    cal = Calendar(
        tenant_id=op1_id,
        created_by="seed",
        route_id=rt_pp_sr.id,
        weekdays="MON,TUE,WED,THU,FRI,SAT,SUN",
        valid_from=today_local - timedelta(days=5),
        valid_to=today_local + timedelta(days=60),
        departure_local_time="08:00",
    )
    cal2 = Calendar(
        tenant_id=op1_id,
        created_by="seed",
        route_id=rt_pp_shv.id,
        weekdays="MON,TUE,WED,THU,FRI,SAT,SUN",
        valid_from=today_local - timedelta(days=5),
        valid_to=today_local + timedelta(days=60),
        departure_local_time="09:30",
    )
    cal3 = Calendar(
        tenant_id=op1_id,
        created_by="seed",
        route_id=rt_sr_pp.id,
        weekdays="MON,TUE,WED,THU,FRI,SAT,SUN",
        valid_from=today_local - timedelta(days=5),
        valid_to=today_local + timedelta(days=60),
        departure_local_time="08:00",
    )
    db.add_all([cal, cal2, cal3])
    await db.flush()

    # Fares, Promotions, Fee Rules, Policy (Appendix I exact fixture numbers: $12 fare, $1 promo, $2 per-booking fee, $2 cancel penalty)
    db.add_all(
        [
            FareRule(tenant_id=op1_id, created_by="seed", route_id=rt_pp_sr.id, seat_class="STANDARD", fare=Decimal("12.0000"), currency="USD", valid_from=today_local - timedelta(days=30), start_call_id=sc1.id, end_call_id=sc3.id, priority=10),
            FareRule(tenant_id=op1_id, created_by="seed", route_id=rt_pp_sr.id, seat_class="VIP", fare=Decimal("16.0000"), currency="USD", valid_from=today_local - timedelta(days=30), start_call_id=sc1.id, end_call_id=sc3.id, priority=10),
            FareRule(tenant_id=op1_id, created_by="seed", route_id=rt_pp_sr.id, seat_class="STANDARD", fare=Decimal("8.0000"), currency="USD", valid_from=today_local - timedelta(days=30), start_call_id=sc1.id, end_call_id=sc2.id, priority=10),
            FareRule(tenant_id=op1_id, created_by="seed", route_id=rt_pp_sr.id, seat_class="STANDARD", fare=Decimal("6.0000"), currency="USD", valid_from=today_local - timedelta(days=30), start_call_id=sc2.id, end_call_id=sc3.id, priority=10),
            FareRule(tenant_id=op1_id, created_by="seed", route_id=rt_pp_shv.id, seat_class="STANDARD", fare=Decimal("11.0000"), currency="USD", valid_from=today_local - timedelta(days=30), start_call_id=sc2_1.id, end_call_id=sc2_2.id, priority=10),
            FareRule(tenant_id=op1_id, created_by="seed", route_id=rt_pp_shv.id, seat_class="VIP", fare=Decimal("15.0000"), currency="USD", valid_from=today_local - timedelta(days=30), start_call_id=sc2_1.id, end_call_id=sc2_2.id, priority=10),
            FareRule(tenant_id=op1_id, created_by="seed", route_id=rt_sr_pp.id, seat_class="STANDARD", fare=Decimal("12.0000"), currency="USD", valid_from=today_local - timedelta(days=30), start_call_id=sc3_1.id, end_call_id=sc3_2.id, priority=10),
            FareRule(tenant_id=op1_id, created_by="seed", route_id=rt_sr_pp.id, seat_class="VIP", fare=Decimal("16.0000"), currency="USD", valid_from=today_local - timedelta(days=30), start_call_id=sc3_1.id, end_call_id=sc3_2.id, priority=10),
        ]
    )
    db.add(
        Promotion(
            tenant_id=op1_id,
            created_by="seed",
            promo_code="KHMER1",
            discount=Decimal("1.0000"),
            max_uses=500,
            valid_to=now + timedelta(days=90),
            redeemed_count=0,
            currency="USD",
        )
    )
    db.add(
        FeeRule(
            tenant_id=op1_id,
            created_by="seed",
            operator_id=op1_id,
            fee=Decimal("2.0000"),
            fee_basis="per_booking",
            refundable=False,
            currency="USD",
            active=True,
        )
    )
    db.add(
        TaxRule(
            tenant_id=op1_id,
            created_by="seed",
            operator_id=op1_id,
            tax_code="VAT-0",
            display_name="Cambodia Passenger Transport VAT Exempt (Baseline)",
            rate_pct=Decimal("0.0000"),
            effective_from=date(2025, 1, 1),
            effective_to=None,
            active=True,
        )
    )
    pol1 = Policy(
        tenant_id=op1_id,
        created_by="seed",
        operator_id=op1_id,
        version=1,
        cutoff_minutes=60,
        penalty=Decimal("2.0000"),
        currency="USD",
    )
    db.add(pol1)
    await db.flush()

    # Create & publish Trips: T01 (tomorrow 08:00 ICT), T02 (today 15:00 ICT), T03 (tomorrow 09:30 ICT to SHV)
    ict = timezone(timedelta(hours=7))

    async def _make_published_trip(
        svc_code: str,
        svc_date: date,
        route_obj: Route,
        veh_obj: Vehicle,
        cal_obj: Calendar,
        call_specs: list[tuple[StopCall, datetime, datetime]],
    ) -> Trip:
        t_doc = await next_document_number(db, op1_id, "TRP", svc_date.year)
        tr = Trip(
            tenant_id=op1_id,
            created_by="seed",
            doc_number=t_doc,
            status="draft",
            route_id=route_obj.id,
            vehicle_id=veh_obj.id,
            calendar_id=cal_obj.id,
            service_date=svc_date,
            service_code=svc_code,
            layout_id=lay_40.id,
            scheduled_start=call_specs[0][1].astimezone(timezone.utc),
            scheduled_end=call_specs[-1][2].astimezone(timezone.utc),
        )
        db.add(tr)
        await db.flush()
        for sc_obj, arr_dt, dep_dt in call_specs:
            db.add(
                TripCall(
                    tenant_id=op1_id,
                    created_by="seed",
                    trip_id=tr.id,
                    call_id=sc_obj.id,
                    pickup_local_date=dep_dt.astimezone(ict).date(),
                    arrival_at=arr_dt.astimezone(timezone.utc),
                    departure_at=dep_dt.astimezone(timezone.utc),
                )
            )
        await db.flush()
        return await publish_trip_service(db, op1_id, "seed", tr)

    t01_start = datetime.combine(svc_tomorrow, time(8, 0), tzinfo=ict)
    t01 = await _make_published_trip(
        "T01",
        svc_tomorrow,
        rt_pp_sr,
        v17,
        cal,
        [
            (sc1, t01_start, t01_start),
            (sc2, t01_start + timedelta(hours=4), t01_start + timedelta(hours=4, minutes=15)),
            (sc3, t01_start + timedelta(hours=6, minutes=45), t01_start + timedelta(hours=6, minutes=45)),
        ],
    )

    t02_start = datetime.combine(today_local, time(16, 30), tzinfo=ict)
    t02 = await _make_published_trip(
        "T02",
        today_local,
        rt_pp_sr,
        v18,
        cal,
        [
            (sc1, t02_start, t02_start),
            (sc2, t02_start + timedelta(hours=4), t02_start + timedelta(hours=4, minutes=15)),
            (sc3, t02_start + timedelta(hours=6, minutes=45), t02_start + timedelta(hours=6, minutes=45)),
        ],
    )

    t03_start = datetime.combine(svc_tomorrow, time(9, 30), tzinfo=ict)
    await _make_published_trip(
        "T03",
        svc_tomorrow,
        rt_pp_shv,
        v19,
        cal2,
        [
            (sc2_1, t03_start, t03_start),
            (sc2_2, t03_start + timedelta(hours=2, minutes=45), t03_start + timedelta(hours=2, minutes=45)),
        ],
    )

    # T04: Siem Reap back to Phnom Penh the day after T01 arrives, with the same coach
    t04_start = datetime.combine(svc_tomorrow + timedelta(days=1), time(8, 0), tzinfo=ict)
    await _make_published_trip(
        "T04",
        svc_tomorrow + timedelta(days=1),
        rt_sr_pp,
        v17,
        cal3,
        [
            (sc3_1, t04_start, t04_start),
            (sc3_2, t04_start + timedelta(hours=6), t04_start + timedelta(hours=6)),
        ],
    )

    # 7. Passenger Account & Sample Confirmed Booking (Appendix I: Sok Dara & Chan Lina on 04A & 04B, USD 24)
    pax_acct = Account(
        tenant_id=op1_id,
        created_by="seed",
        operator_id=op1_id,
        email="passenger@pp01.obrs.kh",
        full_name="Sok Dara",
        full_name_km="សុខ តារា",
        phone="+855 12 345 678",
        password_hash=pw_hash,
        locale="en",
        verified_at=now,
    )
    db.add(pax_acct)
    await db.flush()

    db.add_all(
        [
            Preference(tenant_id=op1_id, created_by="seed", account_id=pax_acct.id, purpose="service", channel="email", allowed=True, changed_at=now),
            Preference(tenant_id=op1_id, created_by="seed", account_id=pax_acct.id, purpose="promotional", channel="email", allowed=True, changed_at=now),
        ]
    )

    q_sample = await create_price_quote(
        db,
        op1_id,
        "seed",
        trip_id=t01.id,
        from_call_id=sc1.id,
        to_call_id=sc3.id,
        traveler_count=2,
        seat_class="STANDARD",
        currency="USD",
        promo_code="KHMER1",
        now=now,
    )
    h_sample = await acquire_seat_hold(
        db,
        op1_id,
        "seed",
        owner_ref=f"pax:{pax_acct.id}",
        owner_kind="passenger",
        trip_id=t01.id,
        quote_id=q_sample.id,
        selections=[
            {"seat_id": str(seat_by_label["04A"].id), "traveler_ref": "T1"},
            {"seat_id": str(seat_by_label["04B"].id), "traveler_ref": "T2"},
        ],
        now=now,
    )
    b_sample = await create_pending_booking(
        db,
        op1_id,
        "seed",
        hold_id=h_sample.id,
        travelers_input=[
            {"name_display": "Sok Dara / សុខ តារា", "category": "ADULT"},
            {"name_display": "Chan Lina / ចាន់ លីណា", "category": "ADULT"},
        ],
        contact_input={"contact_value": "passenger@pp01.obrs.kh", "channel": "email", "purpose": "service"},
        channel="web",
        account_id=pax_acct.id,
        policy_id=pol1.id,
        now=now,
    )
    pi_doc = await next_document_number(db, op1_id, "PAY", now.year)
    pi = PaymentIntent(
        tenant_id=op1_id,
        created_by="seed",
        doc_number=pi_doc,
        status="captured",
        booking_id=b_sample.id,
        amount=b_sample.total,
        currency="USD",
        provider_ref="PSP-SEED-0001",
        operation_key="seed-pay-0001",
        tender_code="HOSTED_CARD",
    )
    db.add(pi)
    await db.flush()

    stl = Settlement(
        tenant_id=op1_id,
        created_by="seed",
        intent_id=pi.id,
        amount=b_sample.total,
        currency="USD",
        captured_at=now,
        tender_currency="USD",
        tender_amount=b_sample.total,
        rate_snapshot=Decimal("4000.00000000"),
    )
    db.add(stl)
    await db.flush()

    await finalize_booking_confirmation(db, op1_id, "seed", b_sample, stl, "seed-confirm-0001", now=now)

    # 8. Open Counter Cash Shift for AGENT at PP + 1 Counter Sale on T02
    sh_doc = await next_document_number(db, op1_id, "SHF", now.year)
    open_shift = Shift(
        tenant_id=op1_id,
        created_by="seed",
        doc_number=sh_doc,
        status="open",
        station_id=st_pp.id,
        cashier_id=staff_by_role["AGENT"].id,
        opening_float=Decimal("20.0000"),
        currency="USD",
        till_code="TILL-PP-01",
    )
    db.add(open_shift)
    await db.flush()

    # A first start in the evening must still work: this ticket was sold before the bus left
    sold_at = min(now, t02_start - timedelta(hours=1))
    q_counter = await create_price_quote(
        db,
        op1_id,
        "seed",
        trip_id=t02.id,
        from_call_id=sc1.id,
        to_call_id=sc2.id,
        traveler_count=1,
        seat_class="STANDARD",
        currency="USD",
        now=sold_at,
    )
    h_counter = await acquire_seat_hold(
        db,
        op1_id,
        "seed",
        owner_ref=f"staff:{staff_by_role['AGENT'].id}",
        owner_kind="counter",
        trip_id=t02.id,
        quote_id=q_counter.id,
        selections=[{"seat_id": str(seat_by_label["03A"].id), "traveler_ref": "T1"}],
        now=sold_at,
    )
    b_counter = await create_pending_booking(
        db,
        op1_id,
        "seed",
        hold_id=h_counter.id,
        travelers_input=[{"name_display": "Pov Sovann / ពៅ សុវណ្ណ", "category": "ADULT"}],
        contact_input={"contact_value": "+85517992211", "channel": "sms", "purpose": "service"},
        channel="counter",
        policy_id=pol1.id,
        now=sold_at,
    )
    pi_c_doc = await next_document_number(db, op1_id, "PAY", now.year)
    pi_c = PaymentIntent(
        tenant_id=op1_id,
        created_by="seed",
        doc_number=pi_c_doc,
        status="captured",
        booking_id=b_counter.id,
        amount=b_counter.total,
        currency="USD",
        provider_ref=f"CASH-{open_shift.doc_number}-01",
        operation_key="seed-cash-0001",
        tender_code="CASH",
    )
    db.add(pi_c)
    await db.flush()
    stl_c = Settlement(
        tenant_id=op1_id,
        created_by="seed",
        intent_id=pi_c.id,
        amount=b_counter.total,
        currency="USD",
        captured_at=sold_at,
        tender_currency="USD",
        tender_amount=b_counter.total,
        rate_snapshot=Decimal("4000.00000000"),
    )
    db.add(stl_c)
    db.add(
        CounterSale(
            tenant_id=op1_id,
            created_by="seed",
            booking_id=b_counter.id,
            shift_id=open_shift.id,
            agent_id=staff_by_role["AGENT"].id,
            tender_type="CASH",
        )
    )
    db.add(
        CashMovement(
            tenant_id=op1_id,
            created_by="seed",
            shift_id=open_shift.id,
            booking_id=b_counter.id,
            amount=b_counter.total,
            movement_type="RECEIPT",
        )
    )
    await db.flush()
    await finalize_booking_confirmation(db, op1_id, "seed", b_counter, stl_c, "seed-confirm-0002", now=sold_at)

    # 9. Operational Notifications for Header Bell
    db.add_all(
        [
            Notification(
                tenant_id=op1_id,
                created_by="seed",
                title="Service T01 Published & Open for Sale",
                title_km="ជើងរថយន្ត T01 ត្រូវបានផ្សព្វផ្សាយ និងបើកលក់សំបុត្រ",
                body=f"Departure T01 ({svc_tomorrow.isoformat()} 08:00) PP → BTB → SR has 38 seats remaining.",
                body_km="ជើងរថយន្ត T01 ភ្នំពេញ → បាត់ដំបង → សៀមរាប មានកៅអីទំនេរចំនួន ៣៨។",
                severity="success",
                link_url="/ops/trips",
            ),
            Notification(
                tenant_id=op1_id,
                created_by="seed",
                title="Counter Till TILL-PP-01 Active",
                title_km="បញ្ជរបេឡា TILL-PP-01 កំពុងដំណើរការ",
                body="USD cash shift opened with $20.00 float at Phnom Penh Central Terminal.",
                body_km="វេនបេឡាប្រាក់ដុល្លារបានបើកជាមួយសាច់ប្រាក់ដើមគ្រា $20.00។",
                severity="info",
                link_url="/ops/shifts",
            ),
        ]
    )

    await db.commit()
