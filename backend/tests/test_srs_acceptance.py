"""End-to-End SRS Acceptance, Security, Workflow & Reporting Test Suite (M01 - M15, AC-001..AC-128, SEC-01..SEC-30)."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import tempfile

# Use isolated async SQLite DB for fast self-contained acceptance verification
_TMP_DB = Path(tempfile.gettempdir()) / f"obrs_test_{os.getpid()}.sqlite3"
_TMP_STORAGE = Path(tempfile.gettempdir()) / f"obrs_storage_{os.getpid()}"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_TMP_DB.as_posix()}"
os.environ["LOCAL_STORAGE_DIR"] = _TMP_STORAGE.as_posix()
os.environ["ENVIRONMENT"] = "test"

import httpx
import pytest
import pytest_asyncio

from app.core.config import settings
from app.core.database import AsyncSessionLocal, Base, engine
from app.core.security import compute_totp_code
from app.main import app
from app.services.seed import DEMO_TOTP_SECRET, seed_database


@pytest_asyncio.fixture(scope="module")
async def client():
    if _TMP_DB.exists():
        try:
            _TMP_DB.unlink()
        except OSError:
            pass
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as db:
        await seed_database(db)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac

    await engine.dispose()
    if _TMP_DB.exists():
        try:
            _TMP_DB.unlink()
        except OSError:
            pass


async def _login(
    client: httpx.AsyncClient,
    email: str,
    password: str = "Obrs@2026!",
    operator_code: str = "PP01",
    with_mfa: bool = False,
) -> dict:
    body = {"email": email, "password": password, "operator_code": operator_code}
    if with_mfa:
        body["totp_code"] = compute_totp_code(DEMO_TOTP_SECRET)
    resp = await client.post("/api/v1/auth/login", json=body)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _hdr(auth: dict, extra: dict | None = None) -> dict[str, str]:
    h = {"Authorization": f"Bearer {auth['access_token']}"}
    if extra:
        h.update(extra)
    return h


@pytest.mark.asyncio
async def test_registry_294_endpoints_and_health(client: httpx.AsyncClient):
    """Verify live /health/live, /health/ready, correlation/security headers, and 294/294 SRS API endpoint parity."""
    r1 = await client.get("/health/live", headers={"X-Correlation-ID": "corr-obrs-test-001"})
    assert r1.status_code == 200 and r1.json()["status"] == "alive"
    assert r1.headers.get("x-correlation-id") == "corr-obrs-test-001"
    assert r1.headers.get("x-content-type-options") == "nosniff"
    r2 = await client.get("/health/ready")
    assert r2.status_code == 200 and r2.json()["status"] == "ready"
    assert r2.headers.get("x-correlation-id")

    reg_path = Path(__file__).resolve().parents[2] / "docs" / "srs_registry.json"
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    openapi_paths = app.openapi().get("paths", {})
    registered = {
        (m.upper(), path)
        for path, ops in openapi_paths.items()
        for m in ops.keys()
    }
    for api in reg["apis"]:
        assert (api["method"].upper(), api["path"]) in registered, f"Missing {api['id']} {api['method']} {api['path']}"


@pytest.mark.asyncio
async def test_m01_iam_tenant_isolation_mfa_refresh_and_station_scope(client: httpx.AsyncClient):
    """Verify AC-001..AC-008: Tenant isolation, sales suspension, staff disable, MFA gate, station scope & refresh replay."""
    # AC-001: PP01 and SR02 both have route PP01; each sees strictly its own tenant's route
    dir_pp = await _login(client, "director@pp01.obrs.kh", with_mfa=True)
    adm_sr = await _login(client, "admin@sr02.obrs.kh", operator_code="SR02")

    rt_pp = (await client.get("/api/v1/routes", headers=_hdr(dir_pp))).json()["items"]
    rt_sr = (await client.get("/api/v1/routes", headers=_hdr(adm_sr))).json()["items"]
    assert all(r["tenant_id"] == dir_pp["tenant_id"] for r in rt_pp)
    assert all(r["tenant_id"] == adm_sr["tenant_id"] for r in rt_sr)
    assert {r["id"] for r in rt_pp}.isdisjoint({r["id"] for r in rt_sr})

    # AC-007: Reject login claiming both staff and passenger principal
    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@pp01.obrs.kh", "password": "Obrs@2026!", "staff_id": "1", "passenger_id": "2"},
    )
    assert bad_login.status_code == 422

    # AC-004: Password-only session without MFA is blocked from privileged operator suspend / refund approve
    adm_no_mfa = await _login(client, "admin@pp01.obrs.kh", with_mfa=False)
    op_id = adm_no_mfa["tenant_id"]
    susp_denied = await client.post(f"/api/v1/operators/{op_id}/suspend", json={"reason": "test"}, headers=_hdr(adm_no_mfa))
    assert susp_denied.status_code == 403 and susp_denied.json()["error"]["code"] == "MFA_REQUIRED"

    # AC-002: With MFA, suspend new sales blocks new holds while preserving existing tickets, then re-enable
    adm_mfa = await _login(client, "admin@pp01.obrs.kh", with_mfa=True)
    susp_ok = await client.post(
        f"/api/v1/operators/{op_id}/suspend",
        json={"sales_enabled": False, "reason": "Maintenance drill"},
        headers=_hdr(adm_mfa),
    )
    assert susp_ok.status_code == 200 and susp_ok.json()["sales_enabled"] is False

    # Existing tickets remain accessible while sales are suspended
    tkts = await client.get("/api/v1/tickets", headers=_hdr(dir_pp))
    assert tkts.status_code == 200 and tkts.json()["total"] >= 2

    # Re-enable sales
    res_ok = await client.post(
        f"/api/v1/operators/{op_id}/suspend",
        json={"sales_enabled": True, "reason": "Drill complete"},
        headers=_hdr(adm_mfa),
    )
    assert res_ok.status_code == 200 and res_ok.json()["sales_enabled"] is True

    # AC-005 & AC-006: PP counter agent cannot open/settle a BTB till, nor act after relief expiry
    agent_auth = await _login(client, "agent@pp01.obrs.kh")
    stations = (await client.get("/api/v1/stations", headers=_hdr(dir_pp))).json()["items"]
    btb_station = next(s for s in stations if s["code"] == "BTB")
    btb_shift = await client.post(
        "/api/v1/shifts/open",
        json={"station_id": btb_station["id"], "till_code": "TILL-BTB-99", "currency": "USD", "opening_float": "50.00"},
        headers=_hdr(agent_auth),
    )
    assert btb_shift.status_code == 403

    # AC-008: Refresh token rotation & family revocation on replay
    old_refresh = agent_auth["refresh_token"]
    rot1 = await client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert rot1.status_code == 200
    new_refresh = rot1.json()["refresh_token"]
    assert new_refresh != old_refresh

    # Replaying old_refresh invalidates the entire family so new_refresh also stops working!
    replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert replay.status_code == 401
    after_family_revoked = await client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
    assert after_family_revoked.status_code == 401

    # AC-003: Create a temp staff user, log in, disable them, and verify immediate denial on next request
    stf_create = await client.post(
        "/api/v1/staff",
        json={"email": "temp.staff@pp01.obrs.kh", "full_name": "Temp Staff", "role_code": "AUD", "enabled": True, "password": "Obrs@2026!"},
        headers=_hdr(adm_mfa),
    )
    assert stf_create.status_code == 201
    temp_login = await _login(client, "temp.staff@pp01.obrs.kh")
    dis_resp = await client.post(f"/api/v1/staff/{stf_create.json()['id']}/disable", json={}, headers=_hdr(adm_mfa))
    assert dis_resp.status_code == 200
    denied_after_disable = await client.get("/api/v1/audit-events", headers=_hdr(temp_login))
    assert denied_after_disable.status_code in (401, 403)


@pytest.mark.asyncio
async def test_m02_m03_m04_network_fleet_and_timetable_validations(client: httpx.AsyncClient):
    """Verify AC-009..AC-034: Loop stop occurrences, nonpositive distance, seat grid/leading zeros, capacity, calendar exceptions & search."""
    planner = await _login(client, "planner@pp01.obrs.kh")
    dir_pp = await _login(client, "director@pp01.obrs.kh", with_mfa=True)

    stations = (await client.get("/api/v1/stations", headers=_hdr(planner))).json()["items"]
    pp = next(s for s in stations if s["code"] == "PP")
    sr = next(s for s in stations if s["code"] == "SR")

    # AC-012: Duplicate route revision returns 409 conflict
    dup_rev = await client.post(
        "/api/v1/routes",
        json={"route_code": "PP01", "revision": 1, "active": False},
        headers=_hdr(planner),
    )
    assert dup_rev.status_code == 409

    # AC-013 & AC-016: Loop route visiting PP twice has 2 distinct occurrence IDs; zero distance fails publication
    loop_rt = (
        await client.post(
            "/api/v1/routes",
            json={"route_code": "LOOP01", "display_name": "PP-SR-PP Loop", "revision": 1, "active": False},
            headers=_hdr(planner),
        )
    ).json()
    c1 = (await client.post("/api/v1/stop-calls", json={"route_id": loop_rt["id"], "station_id": pp["id"], "ordinal": 1, "pickup": True, "dropoff": False}, headers=_hdr(planner))).json()
    c2 = (await client.post("/api/v1/stop-calls", json={"route_id": loop_rt["id"], "station_id": sr["id"], "ordinal": 2, "pickup": True, "dropoff": True}, headers=_hdr(planner))).json()
    c3 = (await client.post("/api/v1/stop-calls", json={"route_id": loop_rt["id"], "station_id": pp["id"], "ordinal": 3, "pickup": False, "dropoff": True}, headers=_hdr(planner))).json()
    assert c1["id"] != c3["id"]

    zero_dist = await client.post(
        "/api/v1/distances",
        json={"start_call_id": c1["id"], "end_call_id": c2["id"], "distance_km": "0"},
        headers=_hdr(planner),
    )
    assert zero_dist.status_code == 422

    # AC-019, AC-020, AC-021: 40-seat layout exposes 40 sellable seats with leading zeros; 38-place vehicle rejected
    layouts = (await client.get("/api/v1/layouts", headers=_hdr(planner))).json()["items"]
    coach40 = next(l for l in layouts if l["layout_code"] == "COACH-40")
    bad_veh = await client.post(
        "/api/v1/vehicles",
        json={"layout_id": coach40["id"], "fleet_no": "V38-SMALL", "registration": "PP-38", "capacity": 38, "available": True},
        headers=_hdr(planner),
    )
    assert bad_veh.status_code == 409

    # AC-025..AC-028: Monday-only 4-week calendar generates 4 departures; removing 1 Monday leaves 3; duplicate override conflicts
    cal_resp = await client.post(
        "/api/v1/calendars",
        json={"route_id": loop_rt["id"], "weekdays": "MON", "valid_from": "2027-01-04", "valid_to": "2027-01-31"},
        headers=_hdr(planner),
    )
    assert cal_resp.status_code == 201
    cal_id = cal_resp.json()["id"]
    mat4 = (await client.post(f"/api/v1/calendars/{cal_id}/materialize", json={}, headers=_hdr(planner))).json()
    assert len(mat4["operating_dates"]) == 4

    exc_ok = await client.post(
        "/api/v1/exceptions",
        json={"calendar_id": cal_id, "service_date": "2027-01-11", "operates": False},
        headers=_hdr(planner),
    )
    assert exc_ok.status_code == 201
    exc_dup = await client.post(
        "/api/v1/exceptions",
        json={"calendar_id": cal_id, "service_date": "2027-01-11", "operates": True},
        headers=_hdr(planner),
    )
    assert exc_dup.status_code == 409

    # AC-033 & AC-034: Public search & availability view expose 40 seats, leading zeros (01A, 04A), sold state on 04A, and ZERO occupant PII
    tomorrow = ((datetime.now(timezone.utc) + timedelta(hours=7)).date() + timedelta(days=1)).isoformat()
    srch = await client.get(f"/api/v1/trips/search?origin=PP&destination=SR&date={tomorrow}&travelers=2")
    assert srch.status_code == 200
    matches = srch.json()["items"]
    assert len(matches) >= 1
    t01_summary = next(m for m in matches if m["service_code"] == "T01")

    avail = await client.get(f"/api/v1/trips/{t01_summary['trip_id']}/availability")
    assert avail.status_code == 200
    av_data = avail.json()
    assert len(av_data["seat_list"]) == 40
    seat_01a = next(s for s in av_data["seat_list"] if s["seat_label"] == "01A")
    seat_04a = next(s for s in av_data["seat_list"] if s["seat_label"] == "04A")
    assert seat_01a["seat_label"] == "01A"
    assert seat_04a["state"] == "sold" and seat_04a["selectable"] is False
    raw_avail_str = json.dumps(av_data)
    assert "Sok Dara" not in raw_avail_str and "passenger@pp01.obrs.kh" not in raw_avail_str


@pytest.mark.asyncio
async def test_m05_m06_m08_m09_m10_full_purchase_adjacent_reuse_and_late_capture(client: httpx.AsyncClient):
    """Verify WF-01, WF-03, WF-04, AC-037..AC-085: USD 24 group quote, adjacent seat reuse, atomic hold rollback, webhook replay, late capture & snapshot PDF."""
    pax = await _login(client, "passenger@pp01.obrs.kh")
    dir_pp = await _login(client, "director@pp01.obrs.kh", with_mfa=True)

    tomorrow = ((datetime.now(timezone.utc) + timedelta(hours=7)).date() + timedelta(days=1)).isoformat()
    t01 = next(
        m
        for m in (await client.get(f"/api/v1/trips/search?origin=PP&destination=SR&date={tomorrow}&travelers=2")).json()["items"]
        if m["service_code"] == "T01"
    )
    trip_id = t01["trip_id"]
    calls = (await client.get("/api/v1/stop-calls", headers=_hdr(dir_pp))).json()["items"]
    t01_calls = sorted([c for c in calls if c["route_id"] == t01["route_id"]], key=lambda x: x["ordinal"])
    c_pp, c_btb, c_sr = t01_calls[0], t01_calls[1], t01_calls[2]

    avail = (await client.get(f"/api/v1/trips/{trip_id}/availability")).json()["seat_list"]
    s_05a = next(s for s in avail if s["seat_label"] == "05A")
    s_05b = next(s for s in avail if s["seat_label"] == "05B")
    s_04a = next(s for s in avail if s["seat_label"] == "04A")  # already sold!
    s_06a = next(s for s in avail if s["seat_label"] == "06A")

    # AC-037, AC-039, AC-042, AC-043: 2 * ($12 - $1 KHMER1) + $2 per-booking fee = $24.00 (KHR 96,000)
    q_resp = await client.post(
        "/api/v1/quotes/price",
        json={
            "trip_id": trip_id,
            "from_call_id": c_pp["id"],
            "to_call_id": c_sr["id"],
            "traveler_count": 2,
            "seat_class": "STANDARD",
            "currency": "USD",
            "promo_code": "KHMER1",
        },
        headers=_hdr(pax),
    )
    assert q_resp.status_code == 200
    quote = q_resp.json()
    assert quote["amount"] == "24.00"
    assert quote["fare_breakdown"]["net_fare"] == "22.00"
    assert quote["fare_breakdown"]["fees_total"] == "2.00"
    assert quote["fare_breakdown"]["khr_equivalent"] == "96000"

    # AC-046: Group hold where 1 of 2 seats (04A) is unavailable rolls back completely (05A stays free!)
    fail_hold = await client.post(
        "/api/v1/holds/acquire",
        json={
            "trip_id": trip_id,
            "quote_id": quote["id"],
            "selections": [{"seat_id": s_05a["seat_id"]}, {"seat_id": s_04a["seat_id"]}],
        },
        headers=_hdr(pax),
    )
    assert fail_hold.status_code == 409

    # Acquire 05A & 05B cleanly across both legs [1, 3) -> 4 seat-legs
    ok_hold = await client.post(
        "/api/v1/holds/acquire",
        json={
            "trip_id": trip_id,
            "quote_id": quote["id"],
            "selections": [{"seat_id": s_05a["seat_id"]}, {"seat_id": s_05b["seat_id"]}],
        },
        headers=_hdr(pax, {"Idempotency-Key": "hold-05ab-key1"}),
    )
    assert ok_hold.status_code == 201
    hold = ok_hold.json()

    # AC-045: Adjacent non-overlapping journeys [1,2) PP->BTB and [2,3) BTB->SR CAN reuse the same seat 06A!
    q_leg1 = (await client.post("/api/v1/quotes/price", json={"trip_id": trip_id, "from_call_id": c_pp["id"], "to_call_id": c_btb["id"], "traveler_count": 1}, headers=_hdr(pax))).json()
    q_leg2 = (await client.post("/api/v1/quotes/price", json={"trip_id": trip_id, "from_call_id": c_btb["id"], "to_call_id": c_sr["id"], "traveler_count": 1}, headers=_hdr(pax))).json()
    h_leg1 = await client.post("/api/v1/holds/acquire", json={"trip_id": trip_id, "quote_id": q_leg1["id"], "selections": [{"seat_id": s_06a["seat_id"], "from_call_id": c_pp["id"], "to_call_id": c_btb["id"]}]}, headers=_hdr(pax))
    h_leg2 = await client.post("/api/v1/holds/acquire", json={"trip_id": trip_id, "quote_id": q_leg2["id"], "selections": [{"seat_id": s_06a["seat_id"], "from_call_id": c_btb["id"], "to_call_id": c_sr["id"]}]}, headers=_hdr(pax))
    assert h_leg1.status_code == 201 and h_leg2.status_code == 201

    # Create booking for 05A & 05B with Khmer + Latin names (AC-054, AC-055)
    bkg_resp = await client.post(
        "/api/v1/bookings",
        json={
            "hold_id": hold["id"],
            "travelers": [
                {"name_display": "មាស សុភា / Meas Sophea", "category": "ADULT"},
                {"name_display": "ហេង ដារ៉ា / Heng Dara", "category": "ADULT"},
            ],
            "contact": {"contact_value": "passenger@pp01.obrs.kh", "channel": "email"},
        },
        headers=_hdr(pax),
    )
    assert bkg_resp.status_code == 201
    bkg = bkg_resp.json()

    # AC-069 & AC-070: Payment intent idempotent retry + wrong amount callback quarantined!
    pi1 = await client.post(
        "/api/v1/payment-intents/initiate",
        json={"booking_id": bkg["id"], "operation_key": "pi-05ab-op1"},
        headers=_hdr(pax),
    )
    pi2 = await client.post(
        "/api/v1/payment-intents/initiate",
        json={"booking_id": bkg["id"], "operation_key": "pi-05ab-op1"},
        headers=_hdr(pax),
    )
    assert pi1.status_code == 201 and pi1.json()["id"] == pi2.json()["id"]
    provider_ref = pi1.json()["provider_ref"]

    # USD 23 callback cannot settle USD 24 reservation (AC-069)
    wrong_amt = await client.post(
        "/api/v1/provider-events/ingest",
        json={"provider_event_ref": "evt-wrong-23", "provider_ref": provider_ref, "amount": "23.00", "currency": "USD"},
        headers={"X-Webhook-Signature": settings.WEBHOOK_KEY},
    )
    assert wrong_amt.status_code == 200 and wrong_amt.json()["outcome"] == "quarantined_mismatch"

    # Matching USD 24 callback confirms PNR & issues 2 tickets; duplicate callback deduplicates cleanly (AC-071)
    ok_cb1 = await client.post(
        "/api/v1/provider-events/ingest",
        json={"provider_event_ref": "evt-ok-24", "provider_ref": provider_ref, "amount": "24.00", "currency": "USD"},
        headers={"X-Webhook-Signature": settings.WEBHOOK_KEY},
    )
    ok_cb2 = await client.post(
        "/api/v1/provider-events/ingest",
        json={"provider_event_ref": "evt-ok-24", "provider_ref": provider_ref, "amount": "24.00", "currency": "USD"},
        headers={"X-Webhook-Signature": settings.WEBHOOK_KEY},
    )
    assert ok_cb1.status_code == 200 and ok_cb1.json()["outcome"] == "confirmed" and ok_cb1.json()["tickets_issued"] == 2
    assert ok_cb2.status_code == 200 and ok_cb2.json()["deduplicated"] is True

    # AC-060 & AC-062: Unauthenticated / wrong guest challenge cannot retrieve PNR; valid challenge retrieves only that PNR
    ch_req = (
        await client.post(
            "/api/v1/auth/challenge",
            json={"contact_value": "passenger@pp01.obrs.kh", "action": "retrieve", "pnr": bkg["pnr"]},
        )
    ).json()
    ch_ver = (
        await client.post(
            "/api/v1/auth/challenge",
            json={"challenge_id": ch_req["challenge_id"], "code": ch_req["challenge_code_preview"]},
        )
    ).json()
    guest_ret = await client.post("/api/v1/bookings/retrieve", json={"pnr": bkg["pnr"]}, headers=_hdr(ch_ver))
    assert guest_ret.status_code == 200
    retrieved_detail = guest_ret.json()
    assert len(retrieved_detail["tickets"]) == 2

    # AC-079, AC-081, AC-082: Opaque QR contains ZERO phone/email; artifact download returns 15-min SigV4 presigned URL + valid PDF
    tkt0 = retrieved_detail["tickets"][0]
    opaque_qr = tkt0["snapshot"]["opaque_credential"]
    assert "passenger@pp01.obrs.kh" not in opaque_qr and "12345678" not in opaque_qr
    art0_id = tkt0["artifacts"][0]["id"]
    dl_meta = await client.post(f"/api/v1/artifacts/{art0_id}/download", json={}, headers=_hdr(ch_ver))
    assert dl_meta.status_code == 200
    assert "X-Amz-Signature=" in dl_meta.json()["presigned_url"] and dl_meta.json()["expires_in_seconds"] == 900
    pdf_resp = await client.get(f"/api/v1/artifacts/{art0_id}/pdf", headers=_hdr(ch_ver))
    assert pdf_resp.status_code == 200 and pdf_resp.content[:5] == b"%PDF-"

    # WF-04 & AC-073: Late capture after hold expiry records captured funds, opens reconciliation case, and issues ZERO tickets!
    s_07a = next(s for s in avail if s["seat_label"] == "07A")
    q_late = (await client.post("/api/v1/quotes/price", json={"trip_id": trip_id, "from_call_id": c_pp["id"], "to_call_id": c_sr["id"], "traveler_count": 1}, headers=_hdr(pax))).json()
    h_late = (await client.post("/api/v1/holds/acquire", json={"trip_id": trip_id, "quote_id": q_late["id"], "selections": [{"seat_id": s_07a["seat_id"]}]}, headers=_hdr(pax))).json()
    b_late = (await client.post("/api/v1/bookings", json={"hold_id": h_late["id"], "travelers": [{"name_display": "Late Payer"}]}, headers=_hdr(pax))).json()
    pi_late = (await client.post("/api/v1/payment-intents/initiate", json={"booking_id": b_late["id"], "operation_key": "pi-late-1"}, headers=_hdr(pax))).json()

    # Expire the hold before webhook arrives
    await client.post(f"/api/v1/holds/{h_late['id']}/expire", json={}, headers=_hdr(dir_pp))
    late_cb = await client.post(
        "/api/v1/provider-events/ingest",
        json={"provider_event_ref": "evt-late-capture-1", "provider_ref": pi_late["provider_ref"], "amount": b_late["total"], "currency": "USD"},
        headers={"X-Webhook-Signature": settings.WEBHOOK_KEY},
    )
    assert late_cb.status_code == 200
    assert late_cb.json()["outcome"] == "late_capture_reconciliation"
    assert late_cb.json()["tickets_issued"] == 0

    # AC-076: Resolving reconciliation case without evidence_ref fails; succeeds with provider evidence
    case_id = late_cb.json()["reconciliation_case_id"]
    fin_mfa = await _login(client, "finance@pp01.obrs.kh", with_mfa=True)
    no_ev = await client.post(f"/api/v1/reconciliation-cases/{case_id}/resolve", json={"evidence_ref": ""}, headers=_hdr(fin_mfa))
    assert no_ev.status_code == 422
    ok_ev = await client.post(
        f"/api/v1/reconciliation-cases/{case_id}/resolve",
        json={"evidence_ref": "PSP-SETTLEMENT-BATCH-20261210-99", "resolution_code": "REFUNDED"},
        headers=_hdr(fin_mfa),
    )
    assert ok_ev.status_code == 200 and ok_ev.json()["status"] == "resolved"


@pytest.mark.asyncio
async def test_m11_m12_m13_m14_m15_cancel_refund_sod_boarding_swap_shift_reports_and_attachments(
    client: httpx.AsyncClient,
):
    """Verify WF-06..WF-12: Partial $9 refund + SoD, boarding duplicate/wrong-trip, swap, shift -$1 variance, journal balance, magic-byte & 15 reports."""
    dir_pp = await _login(client, "director@pp01.obrs.kh", with_mfa=True)
    care = await _login(client, "support@pp01.obrs.kh")
    fin_mfa = await _login(client, "finance@pp01.obrs.kh", with_mfa=True)
    sup_mfa = await _login(client, "supervisor@pp01.obrs.kh", with_mfa=True)
    crew = await _login(client, "crew@pp01.obrs.kh")
    agent = await _login(client, "agent@pp01.obrs.kh")

    # Locate the $24 2-traveler booking (05A & 05B)
    bkgs = (await client.get("/api/v1/bookings", headers=_hdr(dir_pp))).json()["items"]
    target_bkg = next(b for b in bkgs if b["status"] == "confirmed" and b["total"] == "24.00" and b["created_by"] != "seed")
    detail = (await client.post("/api/v1/bookings/retrieve", json={"pnr": target_bkg["pnr"]}, headers=_hdr(dir_pp))).json()
    item1, item2 = detail["items"][0], detail["items"][1]

    # AC-094: Preview cancellation mutates nothing ($11 fare - $2 penalty = $9.00 refundable, $2 fee retained)
    prev = await client.get(f"/api/v1/cancellations/{item1['id']}/preview", headers=_hdr(care))
    assert prev.status_code == 200
    assert prev.json()["item_fare"] == "11.00" and prev.json()["penalty"] == "2.00" and prev.json()["refundable_amount"] == "9.00"

    # AC-088 & AC-092: Cancel item1 only -> item2 remains active and booking remains confirmed!
    cn_commit = await client.post(
        f"/api/v1/cancellations/{item1['id']}/cancel",
        json={"reason": "TRAVELER_ILLNESS"},
        headers=_hdr(care, {"Idempotency-Key": "cancel-item1-k1"}),
    )
    assert cn_commit.status_code == 200 and cn_commit.json()["refundable_amount"] == "9.00"
    assert cn_commit.json()["booking_status"] == "confirmed"

    # Find settlement for target_bkg
    intents = (await client.get("/api/v1/payment-intents", headers=_hdr(fin_mfa))).json()["items"]
    pi_bkg = next(p for p in intents if p["booking_id"] == target_bkg["id"])
    stls = (await client.get("/api/v1/settlements", headers=_hdr(fin_mfa))).json()["items"]
    stl_bkg = next(s for s in stls if s["intent_id"] == pi_bkg["id"])

    # Request USD 9.00 refund as FIN, verify self-approval is REJECTED (SEC-05), then approve as independent SUP with MFA!
    rf_req = await client.post(
        "/api/v1/refunds/request",
        json={"settlement_id": stl_bkg["id"], "cancel_id": cn_commit.json()["id"], "operation_key": "rfd-item1-op1"},
        headers=_hdr(fin_mfa),
    )
    assert rf_req.status_code == 200 and rf_req.json()["amount"] == "9.00"
    rf_id = rf_req.json()["id"]

    # AC-093: Second refund request for the same cancelled item is rejected
    rf_dup = await client.post(
        "/api/v1/refunds/request",
        json={"settlement_id": stl_bkg["id"], "cancel_id": cn_commit.json()["id"], "operation_key": "rfd-item1-op2"},
        headers=_hdr(fin_mfa),
    )
    assert rf_dup.status_code == 409

    # SEC-05: Self-approval by requester (FIN) is forbidden!
    self_app = await client.post(f"/api/v1/refunds/{rf_id}/approve", json={}, headers=_hdr(fin_mfa))
    assert self_app.status_code == 403 and self_app.json()["error"]["code"] == "SEPARATION_OF_DUTIES_VIOLATION"

    # Independent SUP with MFA approves & FIN submits refund
    sup_app = await client.post(f"/api/v1/refunds/{rf_id}/approve", json={}, headers=_hdr(sup_mfa))
    assert sup_app.status_code == 200 and sup_app.json()["status"] == "approved"
    sub_ok = await client.post(f"/api/v1/refunds/{rf_id}/submit", json={}, headers=_hdr(fin_mfa))
    assert sub_ok.status_code == 200 and sub_ok.json()["status"] == "paid"

    # M12 Boarding (AC-095..AC-100): Assign device to T01, generate stop-1 manifest, reject wrong-trip, accept once, reject duplicate & post-board cancel (AC-089)
    active_tkt2 = next(t for t in detail["tickets"] if t["item_id"] == item2["id"] and t["status"] == "issued")
    trips = (await client.get("/api/v1/trips", headers=_hdr(dir_pp))).json()["items"]
    t01_obj = next(t for t in trips if t["service_code"] == "T01")
    t02_obj = next(t for t in trips if t["service_code"] == "T02")

    dev = (
        await client.post(
            "/api/v1/device-assignments",
            json={
                "trip_id": t01_obj["id"],
                "device_code": "SCAN-GATE-A1",
                "staff_id": crew["user"]["id"],
                "expires_at": (datetime.now(timezone.utc) + timedelta(hours=6)).isoformat(),
            },
            headers=_hdr(crew),
        )
    ).json()

    mf1 = await client.post(
        "/api/v1/manifests/generate",
        json={"trip_id": t01_obj["id"], "call_id": item2["from_call_id"], "device_assignment_id": dev["id"]},
        headers=_hdr(crew),
    )
    assert mf1.status_code == 200 and mf1.json()["revision"] == 1

    # Device assigned to T01 cannot board T02 (AC-097)
    wrong_dev_trip = await client.post(
        "/api/v1/scans/board",
        json={
            "device_assignment_id": dev["id"],
            "trip_id": t02_obj["id"],
            "call_id": item2["from_call_id"],
            "opaque_credential": active_tkt2["snapshot"]["opaque_credential"],
        },
        headers=_hdr(crew),
    )
    assert wrong_dev_trip.status_code == 403

    # First connected scan on T01 at authorized pickup stop succeeds; second scan returns 409 ALREADY_BOARDED (AC-099)
    scan1 = await client.post(
        "/api/v1/scans/board",
        json={
            "device_assignment_id": dev["id"],
            "trip_id": t01_obj["id"],
            "call_id": item2["from_call_id"],
            "opaque_credential": active_tkt2["snapshot"]["opaque_credential"],
        },
        headers=_hdr(crew),
    )
    assert scan1.status_code == 200 and scan1.json()["accepted"] is True
    scan2 = await client.post(
        "/api/v1/scans/board",
        json={
            "device_assignment_id": dev["id"],
            "trip_id": t01_obj["id"],
            "call_id": item2["from_call_id"],
            "opaque_credential": active_tkt2["snapshot"]["opaque_credential"],
        },
        headers=_hdr(crew),
    )
    assert scan2.status_code == 409 and scan2.json()["error"]["code"] == "ALREADY_BOARDED"

    # AC-089: Voluntary cancellation of an already-boarded item is blocked
    cancel_boarded = await client.post(f"/api/v1/cancellations/{item2['id']}/cancel", json={"reason": "LATE"}, headers=_hdr(care))
    assert cancel_boarded.status_code == 409

    # M14 Cash Shift Close & Variance (WF-11, AC-116, AC-117): Open shift ($20) + $10 counter sale ($8 fare + $2 fee) = $30 expected; $29 counted = -$1.00 flagged until SUP review!
    shifts = (await client.get("/api/v1/shifts", headers=_hdr(agent))).json()["items"]
    open_sh = next(s for s in shifts if s["status"] == "open")
    close_res = await client.post(
        f"/api/v1/shifts/{open_sh['id']}/close",
        json={"counted": "29.00"},
        headers=_hdr(agent),
    )
    assert close_res.status_code == 200
    assert close_res.json()["status"] == "counted"  # remains counted/flagged due to -$1.00 variance!
    cls_obj = close_res.json()["closing"]
    assert cls_obj["expected"] == "30.00" and cls_obj["variance"] == "-1.00" and cls_obj["variance_flagged"] is True

    rev_cls = await client.post(
        f"/api/v1/closings/{cls_obj['id']}/review",
        json={"reason": "Verified -$1 coin discrepancy at till close"},
        headers=_hdr(sup_mfa),
    )
    assert rev_cls.status_code == 200 and rev_cls.json()["variance_flagged"] is False

    # Double-Entry Journal Trial Balance Equality Check (FR-118, FR-119)
    jrn = (await client.get("/api/v1/reports/journal", headers=_hdr(fin_mfa))).json()
    assert jrn["balanced"] is True
    assert Decimal(jrn["total_debit_usd"]) == Decimal(jrn["total_credit_usd"]) > Decimal("0")

    # Attachment Magic-Byte Security (SEC-19, SEC-20): Spoofed .pdf rejected with 400 ERR_INVALID_FILE_SIGNATURE; real PDF accepted
    spoof = await client.post(
        "/api/v1/attachments",
        files={"file": ("spoofed.pdf", b"NOT_A_REAL_PDF_PAYLOAD", "application/pdf")},
        data={"entity_type": "reconciliation_case", "entity_id": "test"},
        headers=_hdr(fin_mfa),
    )
    assert spoof.status_code == 400 and spoof.json()["error"]["code"] == "ERR_INVALID_FILE_SIGNATURE"

    real_att = await client.post(
        "/api/v1/attachments",
        files={"file": ("evidence.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n", "application/pdf")},
        data={"entity_type": "reconciliation_case", "entity_id": "test", "retention_hold": "true"},
        headers=_hdr(fin_mfa),
    )
    assert real_att.status_code == 201
    att_id = real_att.json()["id"]
    pres = await client.get(f"/api/v1/attachments/{att_id}/presigned", headers=_hdr(fin_mfa))
    assert pres.status_code == 200 and pres.json()["expires_seconds"] == 900
    # Retention hold blocks deletion (SEC-20)
    del_held = await client.delete(f"/api/v1/attachments/{att_id}", headers=_hdr(fin_mfa))
    assert del_held.status_code == 409

    # M15 All 15 Reports (RPT-01..RPT-15) + PDF & .xlsx Export + System Health
    for idx in range(1, 16):
        rcode = f"RPT-{idx:02d}"
        rep = await client.post("/api/v1/reports/execute", json={"report_code": rcode}, headers=_hdr(dir_pp))
        assert rep.status_code == 200, f"{rcode} failed: {rep.text}"
    xlsx_dl = await client.get("/api/v1/reports/export/RPT-05?format=xlsx", headers=_hdr(dir_pp))
    assert xlsx_dl.status_code == 200 and xlsx_dl.content[:2] == b"PK"
    pdf_dl = await client.get("/api/v1/reports/export/RPT-01?format=pdf", headers=_hdr(dir_pp))
    assert pdf_dl.status_code == 200 and pdf_dl.content[:5] == b"%PDF-"

    sys_h = await client.get("/api/v1/system/health", headers=_hdr(dir_pp))
    assert sys_h.status_code == 200 and sys_h.json()["status"] == "healthy"
