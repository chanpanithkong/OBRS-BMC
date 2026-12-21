"""Authentication, MFA, Guest Challenge, and M01 IAM Action Endpoints (API-IAM-005, 010, 019..023, API-CUS-005)."""

from datetime import datetime, timedelta
import re
import secrets
from typing import Any
import uuid

from fastapi import APIRouter, BackgroundTasks, Body, Depends, Request
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import (
    PrincipalContext,
    get_current_principal,
    load_role_permissions,
    require_permission,
    resolve_public_tenant_id,
)
from app.core.exceptions import ApiException, bad_request, conflict, forbidden, not_found, too_many_requests, unauthorized, unprocessable
from app.core.rbac import MODULES, ROLE_DEFINITIONS
from app.core.security import (
    compute_totp_code,
    create_access_token,
    create_refresh_token,
    decode_token,
    ensure_utc,
    generate_totp_secret,
    get_totp_provisioning_uri,
    hash_password,
    sha256_hex,
    utc_now,
    verify_password,
    verify_totp_code,
)
from app.models import (
    Account,
    Assignment,
    AuditEvent,
    Booking,
    Contact,
    GuestChallenge,
    Operator,
    Preference,
    Session,
    Staff,
    Station,
)
from app.services.common import assert_row_version, record_audit_event, serialize_model
from app.services.gateway_service import deliver_outbound_message

router = APIRouter()

PASSWORD_RESET = "password_reset"
SIGN_IN = "sign_in"
CODE_LIMIT = 5  # codes per contact in 15 minutes: with 5 tries each, guessing one is hopeless


async def _issue_session_tokens(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    request: Request,
    *,
    staff: Staff | None = None,
    passenger: Account | None = None,
    checkout_ref: uuid.UUID | None = None,
    guest_booking_id: uuid.UUID | None = None,
    scope_code: str = "full",
    mfa_verified: bool = False,
) -> dict[str, Any]:
    # FR-007: Enforce single-principal exclusivity
    if sum([staff is not None, passenger is not None, (checkout_ref is not None or guest_booking_id is not None)]) != 1:
        raise unprocessable("PRINCIPAL_CONFLICT", "Session must bind exactly one principal")

    now = utc_now()
    sess_id = uuid.uuid4()
    family_id = uuid.uuid4().hex
    refresh_raw, refresh_digest, refresh_exp = create_refresh_token(str(sess_id), family_id, str(tenant_id))

    claims: dict[str, Any] = {
        "sid": str(sess_id),
        "tid": str(tenant_id),
        "scope": scope_code,
        "mfa": mfa_verified,
    }
    if staff:
        claims["staff_id"] = str(staff.id)
        claims["role"] = staff.role_code
        actor = f"staff:{staff.email}"
    elif passenger:
        claims["passenger_id"] = str(passenger.id)
        claims["role"] = "PAX"
        actor = f"pax:{passenger.login_name}"
    else:
        claims["role"] = "PAX"
        if checkout_ref:
            claims["checkout_ref"] = str(checkout_ref)
        if guest_booking_id:
            claims["guest_booking_id"] = str(guest_booking_id)
        actor = f"guest:{sess_id}"

    access_raw, access_exp = create_access_token(claims)
    sess = Session(
        id=sess_id,
        tenant_id=tenant_id,
        created_by=actor,
        staff_id=staff.id if staff else None,
        passenger_id=passenger.id if passenger else None,
        checkout_ref=checkout_ref,
        guest_booking_id=guest_booking_id,
        scope_code=scope_code,
        token_digest=sha256_hex(access_raw),
        refresh_token_digest=refresh_digest,
        family_id=family_id,
        mfa_verified=mfa_verified,
        ip_address=request.client.host if request.client else "127.0.0.1",
        user_agent=(request.headers.get("user-agent") or "web")[:200],
        expires_at=refresh_exp,
    )
    db.add(sess)
    await db.flush()
    return {
        "access_token": access_raw,
        "refresh_token": refresh_raw,
        "token_type": "bearer",
        "session_id": str(sess.id),
        "tenant_id": str(tenant_id),
        "expires_at": access_exp.isoformat(),
        "mfa_verified": mfa_verified,
        "scope_code": scope_code,
    }


@router.post("/auth/login")
async def auth_login(
    request: Request,
    payload: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-IAM-021: Scoped staff or passenger authentication with lockout & optional TOTP 2FA."""
    email = str(payload.get("email") or "").strip().lower()
    password = str(payload.get("password") or "")
    operator_code = str(payload.get("operator_code") or "PP01").strip().upper()
    totp_code = payload.get("totp_code")
    principal_kind = str(payload.get("principal_type") or "auto").lower()

    # FR-007: Reject explicit multi-principal attempt
    if payload.get("staff_id") and payload.get("passenger_id"):
        raise unprocessable("PRINCIPAL_CONFLICT", "Cannot claim both staff and passenger principal in one session")

    op = (await db.execute(select(Operator).where(Operator.operator_code == operator_code))).scalar_one_or_none()
    if not op:
        raise unauthorized("INVALID_CREDENTIALS", "Unknown operator or invalid credentials")

    now = utc_now()

    if principal_kind in ("auto", "staff"):
        staff = (
            await db.execute(
                select(Staff).where(Staff.tenant_id == op.id, Staff.email == email)
            )
        ).scalar_one_or_none()
        if staff:
            if not staff.enabled:
                raise forbidden("ACCOUNT_DISABLED", "Staff account is disabled")
            if staff.locked_until and (ensure_utc(staff.locked_until) or now) > now:
                raise forbidden("ACCOUNT_LOCKED", "Account temporarily locked due to failed sign-in attempts")
            if not verify_password(password, staff.password_hash):
                staff.failed_attempts += 1
                if staff.failed_attempts >= settings.MAX_LOGIN_ATTEMPTS:
                    staff.locked_until = now + timedelta(minutes=settings.LOCKOUT_MINUTES)
                await record_audit_event(
                    db, op.id, f"staff:{email}", "LOGIN_FAILED", f"staff:{staff.id}", "Invalid password"
                )
                await db.commit()
                raise unauthorized("INVALID_CREDENTIALS", "Invalid email or password")

            mfa_ok = False
            if staff.totp_enabled:
                if totp_code:
                    if not verify_totp_code(staff.totp_secret, str(totp_code)):
                        raise unauthorized("INVALID_TOTP", "Invalid 6-digit authenticator code")
                    mfa_ok = True
                elif payload.get("require_mfa"):
                    return {
                        "mfa_required": True,
                        "email": staff.email,
                        "operator_code": op.operator_code,
                    }
            else:
                mfa_ok = False

            staff.failed_attempts = 0
            staff.locked_until = None
            staff.last_login_at = now

            tokens = await _issue_session_tokens(
                db, op.id, request, staff=staff, scope_code="staff", mfa_verified=mfa_ok
            )
            perms = await load_role_permissions(db, op.id, staff.role_code)
            stations = (
                await db.execute(select(Station).where(Station.tenant_id == op.id).order_by(Station.code.asc()))
            ).scalars().all()
            assignments = (
                await db.execute(
                    select(Assignment).where(
                        Assignment.tenant_id == op.id,
                        Assignment.staff_id == staff.id,
                    )
                )
            ).scalars().all()
            assigned_ids = [
                str(a.station_id)
                for a in assignments
                if (ensure_utc(a.valid_from) or now) <= now < (ensure_utc(a.valid_until) or now)
            ]
            await record_audit_event(
                db, op.id, f"staff:{staff.email}", "LOGIN_SUCCESS", f"session:{tokens['session_id']}"
            )
            await db.commit()
            return {
                **tokens,
                "principal_type": "staff",
                "user": serialize_model(staff),
                "operator": serialize_model(op),
                "permissions": perms,
                "stations": [serialize_model(s) for s in stations],
                "assigned_station_ids": assigned_ids,
            }

    # Check passenger account
    acct = (
        await db.execute(select(Account).where(Account.tenant_id == op.id, Account.email == email))
    ).scalar_one_or_none()
    if acct and verify_password(password, acct.password_hash):
        res = await _passenger_sign_in(db, op, request, acct)
        await db.commit()
        return res

    raise unauthorized("INVALID_CREDENTIALS", "Invalid credentials")


def _passenger_user(acct: Account) -> dict[str, Any]:
    return {**serialize_model(acct), "role_code": "PAX", "has_password": acct.password_hash is not None}


async def _passenger_sign_in(db: AsyncSession, op: Operator, request: Request, acct: Account) -> dict[str, Any]:
    tokens = await _issue_session_tokens(db, op.id, request, passenger=acct, scope_code="passenger")
    stations = (
        await db.execute(select(Station).where(Station.tenant_id == op.id).order_by(Station.code.asc()))
    ).scalars().all()
    return {
        **tokens,
        "principal_type": "passenger",
        "user": _passenger_user(acct),
        "operator": serialize_model(op),
        "permissions": await load_role_permissions(db, op.id, "PAX"),
        "stations": [serialize_model(s) for s in stations],
        "assigned_station_ids": [],
    }


def _sign_in_contact(value: str) -> tuple[str, str]:
    """The contact as it is stored, and its channel. A number without a country code is Cambodian."""
    value = value.strip()
    if "@" in value:
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise unprocessable("INVALID_CONTACT", "Please enter a valid email address.")
        return value.lower(), "email"
    number = re.sub(r"[\s().-]", "", value)
    if number.startswith("00"):
        number = f"+{number[2:]}"
    elif number.startswith("0"):
        number = f"+855{number[1:]}"
    if number.startswith("+8550"):
        number = f"+855{number[5:]}"
    if not re.fullmatch(r"\+[1-9][0-9]{7,14}", number):
        raise unprocessable("INVALID_CONTACT", "Please enter a valid phone number (at least 8 digits).")
    return number, "sms"


async def _check_code_limit(db: AsyncSession, tenant_id: uuid.UUID, contact: str, action: str) -> None:
    recent = (
        await db.execute(
            select(func.count(GuestChallenge.id)).where(
                GuestChallenge.tenant_id == tenant_id,
                GuestChallenge.contact_value == contact,
                GuestChallenge.purpose_action == action,
                GuestChallenge.created_at > utc_now() - timedelta(minutes=15),
            )
        )
    ).scalar_one()
    if recent >= CODE_LIMIT:
        raise too_many_requests("CODE_RATE_LIMITED", "Too many codes requested; try again in 15 minutes")


@router.post("/auth/passenger/code")
async def auth_passenger_code(
    payload: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Send a sign-in code. New and known contacts get the same answer (SEC-27); the account is opened on verify."""
    tenant_id = await resolve_public_tenant_id(db, None, payload.get("operator_code"))
    contact, channel = _sign_in_contact(str(payload.get("contact") or ""))
    await _check_code_limit(db, tenant_id, contact, SIGN_IN)
    code = f"{secrets.randbelow(900000) + 100000}"
    ch = GuestChallenge(
        tenant_id=tenant_id,
        created_by="public:sign_in",
        contact_value=contact,
        channel=channel,
        purpose_action=SIGN_IN,
        code_digest=sha256_hex(code),
        expires_at=utc_now() + timedelta(minutes=10),
    )
    db.add(ch)
    await db.commit()
    delivery = await deliver_outbound_message(
        channel=channel,
        recipient=contact,
        subject="ICT BMC Express sign-in code",
        body=f"Your ICT BMC Express sign-in code is {code}. It is valid for 10 minutes. Do not share it with anyone.",
    )
    if not delivery.get("delivered"):
        raise ApiException(503, "CODE_NOT_SENT", "The code could not be sent. Try again later.")
    res: dict[str, Any] = {
        "challenge_id": str(ch.id),
        "contact": contact,
        "channel": channel,
        "expires_at": ch.expires_at.isoformat(),
    }
    if settings.ENVIRONMENT != "production":
        res["challenge_code_preview"] = code
    return res


@router.post("/auth/passenger/verify")
async def auth_passenger_verify(
    request: Request,
    payload: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Sign in with the code; the first time, this opens the passenger's account."""
    tenant_id = await resolve_public_tenant_id(db, None, payload.get("operator_code"))
    try:
        challenge_id = uuid.UUID(str(payload.get("challenge_id")))
    except ValueError:
        raise unprocessable("CHALLENGE_REQUIRED", "Ask for a code first")
    now = utc_now()
    ch = (
        await db.execute(
            select(GuestChallenge)
            .where(
                GuestChallenge.id == challenge_id,
                GuestChallenge.tenant_id == tenant_id,
                GuestChallenge.purpose_action == SIGN_IN,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if not ch or ch.consumed_at is not None or (ensure_utc(ch.expires_at) or now) <= now:
        raise unauthorized("CHALLENGE_EXPIRED", "This code has expired; ask for a new one")
    if ch.attempts >= 5:
        raise too_many_requests("CHALLENGE_RATE_LIMITED", "Too many wrong codes; ask for a new one")
    ch.attempts += 1
    if not secrets.compare_digest(ch.code_digest, sha256_hex(str(payload.get("code") or "").strip())):
        await db.commit()
        raise unauthorized("INVALID_CHALLENGE_CODE", "Incorrect verification code")
    ch.consumed_at = now

    by_email = ch.channel == "email"
    # A phone number opens an account only where its owner confirmed it, never where somebody typed it on a form
    owner = (
        Account.email == ch.contact_value
        if by_email
        else (Account.phone == ch.contact_value) & Account.phone_verified_at.is_not(None)
    )
    find = select(Account).where(Account.tenant_id == tenant_id, owner)
    acct = (await db.execute(find)).scalar_one_or_none()
    created = acct is None
    if acct is None:
        locale = str(payload.get("locale") or "")
        acct = Account(
            tenant_id=tenant_id,
            operator_id=tenant_id,
            created_by="public:sign_in",
            email=ch.contact_value if by_email else None,
            phone=None if by_email else ch.contact_value,
            phone_verified_at=None if by_email else now,
            locale=locale if locale in ("en", "km", "zh") else settings.DEFAULT_LOCALE,
            verified_at=now,
        )
        try:
            async with db.begin_nested():
                db.add(acct)
        except IntegrityError:
            # The same person confirmed two codes at once
            acct, created = (await db.execute(find)).scalar_one(), False
    if created:
        for purpose in ("service", "promotional"):
            db.add(
                Preference(
                    tenant_id=tenant_id, created_by="public:sign_in", account_id=acct.id, purpose=purpose,
                    channel=ch.channel, allowed=purpose == "service", changed_at=now,
                )
            )
    elif acct.verified_at is None:
        acct.verified_at = now

    op = (await db.execute(select(Operator).where(Operator.id == tenant_id))).scalar_one()
    res = await _passenger_sign_in(db, op, request, acct)
    await record_audit_event(
        db, tenant_id, f"account:{acct.id}", "ACCOUNT_OPENED" if created else "LOGIN_SUCCESS",
        f"account:{acct.id}", f"Confirmed by {ch.channel} code",
    )
    await db.commit()
    return {**res, "created": created}


@router.get("/auth/demo-totp")
async def get_demo_totp_hint() -> dict[str, str]:
    """Convenience helper for local UAT evaluation of MFA-enabled demo staff roles; absent in production."""
    if settings.ENVIRONMENT == "production":
        raise not_found("NOT_FOUND", "Not found")
    from app.services.seed import DEMO_TOTP_SECRET
    return {"current_code": compute_totp_code(DEMO_TOTP_SECRET)}


@router.post("/auth/challenge")
async def auth_challenge(
    request: Request,
    payload: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-IAM-022 (FR-060, SEC-08): Issue or verify short-lived guest checkout or booking retrieval challenge."""
    operator_code = str(payload.get("operator_code") or "PP01").strip().upper()
    tenant_id = await resolve_public_tenant_id(db, None, operator_code)
    contact_value = str(payload.get("contact_value") or "").strip()
    channel = str(payload.get("channel") or ("email" if "@" in contact_value else "sms"))
    action = str(payload.get("action") or "checkout").strip().lower()
    pnr = str(payload.get("pnr") or "").strip().upper() or None
    challenge_id = payload.get("challenge_id")
    code = payload.get("code")
    now = utc_now()
    if action in (PASSWORD_RESET, SIGN_IN):
        raise unprocessable("INVALID_ACTION", "This code has its own page")

    # Step 2: Verify submitted challenge code
    if challenge_id and code:
        ch = (
            await db.execute(
                select(GuestChallenge).where(
                    GuestChallenge.id == uuid.UUID(str(challenge_id)),
                    GuestChallenge.tenant_id == tenant_id,
                )
            )
        ).scalar_one_or_none()
        # A password or sign-in code must never open a guest session
        if (
            not ch
            or ch.purpose_action in (PASSWORD_RESET, SIGN_IN)
            or ch.consumed_at is not None
            or (ensure_utc(ch.expires_at) or now) <= now
        ):
            raise unauthorized("CHALLENGE_EXPIRED", "Challenge expired or already used")
        if ch.attempts >= 5:
            raise too_many_requests("CHALLENGE_RATE_LIMITED", "Maximum verification attempts exceeded")
        ch.attempts += 1
        if ch.code_digest != sha256_hex(str(code).strip()):
            await db.commit()
            raise unauthorized("INVALID_CHALLENGE_CODE", "Incorrect verification code")

        ch.consumed_at = now
        if ch.booking_id:
            tokens = await _issue_session_tokens(
                db,
                tenant_id,
                request,
                guest_booking_id=ch.booking_id,
                scope_code=f"guest:{ch.purpose_action}:{ch.pnr}",
            )
        else:
            c_ref = uuid.uuid4()
            tokens = await _issue_session_tokens(
                db,
                tenant_id,
                request,
                checkout_ref=c_ref,
                scope_code=f"guest:checkout:{ch.contact_value}",
            )
            tokens["checkout_ref"] = str(c_ref)
        await db.commit()
        return {"verified": True, "action": ch.purpose_action, "pnr": ch.pnr, **tokens}

    # Step 1: Request new challenge
    if not contact_value:
        raise unprocessable("CONTACT_REQUIRED", "contact_value is required")

    target_booking_id: uuid.UUID | None = None
    if pnr:
        bkg = (
            await db.execute(select(Booking).where(Booking.tenant_id == tenant_id, Booking.pnr == pnr))
        ).scalar_one_or_none()
        if bkg:
            ct = (
                await db.execute(select(Contact).where(Contact.booking_id == bkg.id))
            ).scalars().first()
            acct = (
                await db.execute(select(Account).where(Account.id == bkg.account_id))
            ).scalar_one_or_none() if bkg.account_id else None
            matches_ct = ct and ct.contact_value.strip().lower() == contact_value.lower()
            matches_acct = acct and acct.email.strip().lower() == contact_value.lower()
            if matches_ct or matches_acct:
                target_booking_id = bkg.id
        # SEC-27 / Section 18: Do not disclose booking existence if contact mismatches
        if target_booking_id is None and action != "checkout":
            # Issue unlinked challenge that cannot verify any booking
            pass

    otp_plain = f"{secrets.randbelow(900000) + 100000}"
    ch = GuestChallenge(
        tenant_id=tenant_id,
        created_by="public:challenge",
        contact_value=contact_value,
        channel=channel,
        purpose_action=action,
        booking_id=target_booking_id,
        pnr=pnr,
        code_digest=sha256_hex(otp_plain),
        expires_at=now + timedelta(minutes=10),
    )
    db.add(ch)
    await db.commit()
    delivery = await deliver_outbound_message(
        channel=channel,
        recipient=contact_value,
        subject="ICT BMC OBRS Verification Code",
        body=f"Your ICT BMC OBRS 6-digit verification code is: {otp_plain} (valid for 10 minutes).",
    )
    resp: dict[str, Any] = {
        "challenge_id": str(ch.id),
        "status": "challenge_sent",
        "delivery_mode": delivery.get("mode", "simulated_outbox"),
        "expires_at": ch.expires_at.isoformat(),
        "action": action,
    }
    if settings.ENVIRONMENT != "production":
        # Expose challenge code in dev/test sandbox for frictionless UAT & automated AC-060 tests
        resp["challenge_code_preview"] = otp_plain if (action == "checkout" or target_booking_id) else "000000"
    return resp


@router.post("/auth/refresh")
async def auth_refresh(
    payload: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-IAM-023 (FR-008, AC-008, SEC-09): Rotate refresh token; revoke entire family on replay."""
    raw_refresh = str(payload.get("refresh_token") or "").strip()
    if not raw_refresh:
        raise unauthorized("MISSING_REFRESH_TOKEN", "refresh_token is required")
    try:
        claims = decode_token(raw_refresh)
    except ValueError:
        raise unauthorized("INVALID_REFRESH_TOKEN", "Invalid or expired refresh token")
    if claims.get("typ") != "refresh":
        raise unauthorized("INVALID_TOKEN_TYPE", "Expected refresh token")

    sid = uuid.UUID(str(claims["sid"]))
    tid = uuid.UUID(str(claims["tid"]))
    fam = str(claims["fam"])
    provided_digest = sha256_hex(raw_refresh)
    now = utc_now()

    sess = (
        await db.execute(select(Session).where(Session.id == sid, Session.tenant_id == tid).with_for_update())
    ).scalar_one_or_none()
    if not sess or sess.revoked_at is not None or (ensure_utc(sess.expires_at) or now) <= now:
        raise unauthorized("SESSION_INVALID", "Session is revoked or expired")

    # Detect replay of previously rotated refresh token -> revoke whole family! (AC-008, SEC-09)
    if sess.refresh_token_digest != provided_digest:
        await db.execute(
            update(Session)
            .where(Session.tenant_id == tid, Session.family_id == fam)
            .values(revoked_at=now)
        )
        await record_audit_event(
            db, tid, f"session:{sid}", "REFRESH_TOKEN_REPLAY_REVOKED", f"family:{fam}", "Token replay detected"
        )
        await db.commit()
        raise unauthorized("REFRESH_REPLAY_DETECTED", "Replayed refresh token; token family revoked")

    new_refresh_raw, new_refresh_digest, new_refresh_exp = create_refresh_token(str(sess.id), fam, str(tid))
    access_claims: dict[str, Any] = {
        "sid": str(sess.id),
        "tid": str(tid),
        "scope": sess.scope_code,
        "mfa": sess.mfa_verified,
    }
    if sess.staff_id:
        staff = (await db.execute(select(Staff).where(Staff.id == sess.staff_id))).scalar_one_or_none()
        if not staff or not staff.enabled:
            sess.revoked_at = now
            await db.commit()
            raise forbidden("ACCOUNT_DISABLED", "Staff account is disabled")
        access_claims["staff_id"] = str(staff.id)
        access_claims["role"] = staff.role_code
    elif sess.passenger_id:
        access_claims["passenger_id"] = str(sess.passenger_id)
        access_claims["role"] = "PAX"
    else:
        access_claims["role"] = "PAX"
        if sess.checkout_ref:
            access_claims["checkout_ref"] = str(sess.checkout_ref)
        if sess.guest_booking_id:
            access_claims["guest_booking_id"] = str(sess.guest_booking_id)

    new_access_raw, new_access_exp = create_access_token(access_claims)
    sess.previous_refresh_digest = sess.refresh_token_digest
    sess.refresh_token_digest = new_refresh_digest
    sess.token_digest = sha256_hex(new_access_raw)
    sess.expires_at = new_refresh_exp
    sess.row_version += 1
    await db.commit()
    return {
        "access_token": new_access_raw,
        "refresh_token": new_refresh_raw,
        "token_type": "bearer",
        "session_id": str(sess.id),
        "expires_at": new_access_exp.isoformat(),
    }


@router.get("/auth/me")
async def auth_me(
    ctx: PrincipalContext = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    op = (await db.execute(select(Operator).where(Operator.id == ctx.tenant_id))).scalar_one()
    stations = (
        await db.execute(select(Station).where(Station.tenant_id == ctx.tenant_id).order_by(Station.code.asc()))
    ).scalars().all()
    user_data: dict[str, Any]
    if ctx.staff:
        user_data = serialize_model(ctx.staff)
    elif ctx.passenger:
        user_data = _passenger_user(ctx.passenger)
    else:
        user_data = {"id": str(ctx.session_id), "email": "guest@obrs.kh", "role_code": "PAX", "full_name": "Verified Guest"}
    return {
        "principal_type": ctx.principal_type,
        "role_code": ctx.role_code,
        "mfa_verified": ctx.mfa_verified,
        "session_id": str(ctx.session_id),
        "user": user_data,
        "operator": serialize_model(op),
        "permissions": ctx.permissions,
        "stations": [serialize_model(s) for s in stations],
        "assigned_station_ids": [str(s) for s in ctx.assigned_station_ids],
        "active_station_id": str(ctx.active_station_id) if ctx.active_station_id else None,
        "modules": MODULES,
        "roles": ROLE_DEFINITIONS,
    }


@router.post("/auth/logout")
async def auth_logout_current(
    ctx: PrincipalContext = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if ctx.session_id:
        sess = (await db.execute(select(Session).where(Session.id == ctx.session_id))).scalar_one_or_none()
        if sess:
            sess.revoked_at = utc_now()
            await db.commit()
    return {"status": "logged_out"}


@router.get("/auth/sessions")
async def auth_my_sessions(
    ctx: PrincipalContext = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    q = select(Session).where(Session.tenant_id == ctx.tenant_id).order_by(Session.created_at.desc()).limit(30)
    if ctx.staff:
        q = q.where(Session.staff_id == ctx.staff.id)
    elif ctx.passenger:
        q = q.where(Session.passenger_id == ctx.passenger.id)
    else:
        q = q.where(Session.id == ctx.session_id)
    rows = (await db.execute(q)).scalars().all()
    audits = (
        await db.execute(
            select(AuditEvent)
            .where(AuditEvent.tenant_id == ctx.tenant_id, AuditEvent.actor_ref == ctx.actor_ref)
            .order_by(AuditEvent.occurred_at.desc())
            .limit(30)
        )
    ).scalars().all()
    return {
        "current_session_id": str(ctx.session_id),
        "items": [serialize_model(s) for s in rows],
        "login_history": [serialize_model(a) for a in audits],
    }


@router.post("/auth/password")
async def auth_change_password(
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    current_pw = str(payload.get("current_password") or "")
    new_pw = str(payload.get("new_password") or "")
    if len(new_pw) < 8:
        raise bad_request("WEAK_PASSWORD", "New password must be at least 8 characters")
    target = ctx.staff or ctx.passenger
    if not target:
        raise forbidden("GUEST_NO_PASSWORD", "Guest sessions do not have a stored password")
    if not verify_password(current_pw, target.password_hash):
        raise unauthorized("INVALID_CURRENT_PASSWORD", "Current password is incorrect")
    target.password_hash = hash_password(new_pw)
    target.row_version += 1
    await record_audit_event(db, ctx.tenant_id, ctx.actor_ref, "PASSWORD_CHANGED", ctx.actor_ref)
    await db.commit()
    return {"status": "updated"}


async def _reset_target(db: AsyncSession, tenant_id: uuid.UUID, kind: str, email: str) -> Staff | Account | None:
    if kind == "staff":
        return (
            await db.execute(
                select(Staff).where(Staff.tenant_id == tenant_id, Staff.email == email, Staff.enabled.is_(True))
            )
        ).scalar_one_or_none()
    return (
        await db.execute(select(Account).where(Account.tenant_id == tenant_id, Account.email == email))
    ).scalar_one_or_none()


@router.post("/auth/password/forgot")
async def auth_forgot_password(
    background: BackgroundTasks,
    payload: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Send a one-time reset code. The answer is the same whether or not the e-mail has an account (SEC-27)."""
    operator_code = str(payload.get("operator_code") or "PP01").strip().upper()
    tenant_id = await resolve_public_tenant_id(db, None, operator_code)
    email = str(payload.get("email") or "").strip().lower()
    kind = "staff" if str(payload.get("principal_type") or "").lower() == "staff" else "passenger"
    if "@" not in email:
        raise unprocessable("EMAIL_REQUIRED", "Enter the e-mail address of your account")
    now = utc_now()
    await _check_code_limit(db, tenant_id, email, PASSWORD_RESET)

    target = await _reset_target(db, tenant_id, kind, email)
    code = f"{secrets.randbelow(900000) + 100000}"
    ch = GuestChallenge(
        tenant_id=tenant_id,
        created_by=f"public:{PASSWORD_RESET}:{kind}",
        contact_value=email,
        channel="email",
        purpose_action=PASSWORD_RESET,
        code_digest=sha256_hex(code),
        expires_at=now + timedelta(minutes=10),
    )
    db.add(ch)
    await db.commit()
    if target:
        # Sent after the response, so its timing does not reveal that the account exists
        background.add_task(
            deliver_outbound_message,
            channel="email",
            recipient=email,
            subject="ICT BMC OBRS password reset",
            body=f"Your password reset code is {code}. It is valid for 10 minutes. "
            "If you did not ask for it, ignore this message; your password has not changed.",
        )
    res: dict[str, Any] = {
        "challenge_id": str(ch.id),
        "status": "code_sent_if_account_exists",
        "expires_at": ch.expires_at.isoformat(),
    }
    if settings.ENVIRONMENT != "production" and target:
        res["challenge_code_preview"] = code
    return res


@router.post("/auth/password/reset")
async def auth_reset_password(
    payload: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Set a new password with the e-mailed code, end every session and lift a lockout. 2FA stays as it was."""
    operator_code = str(payload.get("operator_code") or "PP01").strip().upper()
    tenant_id = await resolve_public_tenant_id(db, None, operator_code)
    new_pw = str(payload.get("new_password") or "")
    if len(new_pw) < 8:
        raise bad_request("WEAK_PASSWORD", "New password must be at least 8 characters")
    try:
        challenge_id = uuid.UUID(str(payload.get("challenge_id")))
    except ValueError:
        raise unprocessable("CHALLENGE_REQUIRED", "Ask for a reset code first")
    now = utc_now()
    ch = (
        await db.execute(
            select(GuestChallenge)
            .where(
                GuestChallenge.id == challenge_id,
                GuestChallenge.tenant_id == tenant_id,
                GuestChallenge.purpose_action == PASSWORD_RESET,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if not ch or ch.consumed_at is not None or (ensure_utc(ch.expires_at) or now) <= now:
        raise unauthorized("CHALLENGE_EXPIRED", "This code has expired; ask for a new one")
    if ch.attempts >= 5:
        raise too_many_requests("CHALLENGE_RATE_LIMITED", "Too many wrong codes; ask for a new one")
    ch.attempts += 1
    target = await _reset_target(db, tenant_id, ch.created_by.rsplit(":", 1)[-1], ch.contact_value)
    if target is None or not secrets.compare_digest(
        ch.code_digest, sha256_hex(str(payload.get("code") or "").strip())
    ):
        await db.commit()
        raise unauthorized("INVALID_CHALLENGE_CODE", "Incorrect verification code")

    ch.consumed_at = now
    target.password_hash = hash_password(new_pw)
    target.row_version += 1
    is_staff_account = isinstance(target, Staff)
    if is_staff_account:
        target.failed_attempts = 0
        target.locked_until = None
    owner = Session.staff_id if is_staff_account else Session.passenger_id
    await db.execute(
        update(Session)
        .where(Session.tenant_id == tenant_id, owner == target.id, Session.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    ref = f"{'staff' if is_staff_account else 'account'}:{target.id}"
    await record_audit_event(db, tenant_id, ref, "PASSWORD_RESET", ref, "Reset with an e-mailed code")
    await db.commit()
    return {"status": "updated"}


@router.post("/auth/2fa/setup")
async def auth_2fa_setup(
    ctx: PrincipalContext = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if not ctx.staff:
        raise forbidden("STAFF_ONLY", "TOTP 2FA setup applies to staff accounts")
    # AC-004: never hand an enrolled secret to a password-only session; it would let the password alone
    # satisfy the second factor. Re-enrolment requires disabling 2FA with a current code first.
    if ctx.staff.totp_enabled:
        raise conflict("MFA_ALREADY_ENABLED", "Disable two-factor authentication before enrolling a new device")
    secret = generate_totp_secret()
    ctx.staff.totp_secret = secret
    await db.commit()
    return {
        "secret": secret,
        "otpauth_uri": get_totp_provisioning_uri(secret, ctx.staff.email),
        "totp_enabled": ctx.staff.totp_enabled,
    }


@router.post("/auth/2fa/enable")
async def auth_2fa_enable(
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if not ctx.staff or not ctx.staff.totp_secret:
        raise bad_request("TOTP_NOT_INITIALIZED", "Run 2FA setup first")
    if ctx.staff.totp_enabled:
        raise conflict("MFA_ALREADY_ENABLED", "Two-factor authentication is already enabled")
    code = str(payload.get("code") or "")
    if not verify_totp_code(ctx.staff.totp_secret, code):
        raise unauthorized("INVALID_TOTP", "Invalid 6-digit authenticator code")
    ctx.staff.totp_enabled = True
    if ctx.session_id:
        sess = (await db.execute(select(Session).where(Session.id == ctx.session_id))).scalar_one_or_none()
        if sess:
            sess.mfa_verified = True
    await record_audit_event(db, ctx.tenant_id, ctx.actor_ref, "MFA_ENABLED", f"staff:{ctx.staff.id}")
    await db.commit()
    return {"totp_enabled": True, "mfa_verified": True}


@router.post("/auth/2fa/verify")
async def auth_2fa_stepup(
    payload: dict[str, Any] = Body(...),
    ctx: PrincipalContext = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Step-up MFA verification on an active staff session (FR-004, SEC-07)."""
    if not ctx.staff or not ctx.staff.totp_secret or not ctx.staff.totp_enabled:
        raise bad_request("TOTP_NOT_CONFIGURED", "Staff TOTP secret is not configured")
    if not verify_totp_code(ctx.staff.totp_secret, str(payload.get("code") or "")):
        raise unauthorized("INVALID_TOTP", "Invalid 6-digit TOTP code")
    sess = (await db.execute(select(Session).where(Session.id == ctx.session_id))).scalar_one()
    sess.mfa_verified = True
    await db.commit()
    return {"mfa_verified": True}


@router.post("/auth/2fa/disable")
async def auth_2fa_disable(
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if not ctx.staff:
        raise forbidden("STAFF_ONLY", "Staff account required")
    if ctx.staff.totp_enabled and not verify_totp_code(ctx.staff.totp_secret, str(payload.get("code") or "")):
        raise unauthorized("INVALID_TOTP", "Enter the current 6-digit authenticator code to disable 2FA")
    ctx.staff.totp_enabled = False
    ctx.staff.totp_secret = None
    sess = (await db.execute(select(Session).where(Session.id == ctx.session_id))).scalar_one_or_none()
    if sess:
        sess.mfa_verified = False
    await record_audit_event(db, ctx.tenant_id, ctx.actor_ref, "MFA_DISABLED", f"staff:{ctx.staff.id}")
    await db.commit()
    return {"totp_enabled": False}


# --- SRS M01 & M07 Action Endpoints ---
@router.post("/operators/{id}/suspend")
async def suspend_operator(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("iam.operators:M", require_mfa=True)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-IAM-005 (FR-002, AC-002): Suspend or resume new sales independently of existing travel."""
    op = (
        await db.execute(select(Operator).where(Operator.id == id, Operator.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not op:
        raise not_found("OPERATOR_NOT_FOUND", "Operator not found")
    assert_row_version(op, payload.get("row_version"))
    sales_enabled = bool(payload["sales_enabled"]) if "sales_enabled" in payload else False
    op.sales_enabled = sales_enabled
    op.row_version += 1
    await record_audit_event(
        db,
        ctx.tenant_id,
        ctx.actor_ref,
        "OPERATOR_SALES_TOGGLED",
        f"operator:{op.id}",
        str(payload.get("reason") or ("Resumed sales" if sales_enabled else "Suspended new sales")),
    )
    await db.commit()
    return serialize_model(op)


@router.post("/staff/{id}/disable")
async def disable_staff(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("iam.staff:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-IAM-010 (FR-003, AC-003): Disable staff account & revoke active sessions immediately."""
    stf = (
        await db.execute(select(Staff).where(Staff.id == id, Staff.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not stf:
        raise not_found("STAFF_NOT_FOUND", "Staff member not found")
    assert_row_version(stf, payload.get("row_version"))
    enabled_val = bool(payload["enabled"]) if "enabled" in payload else False
    stf.enabled = enabled_val
    stf.row_version += 1
    if not enabled_val:
        await db.execute(
            update(Session)
            .where(Session.tenant_id == ctx.tenant_id, Session.staff_id == stf.id, Session.revoked_at.is_(None))
            .values(revoked_at=utc_now())
        )
    await record_audit_event(
        db, ctx.tenant_id, ctx.actor_ref, "STAFF_DISABLED", f"staff:{stf.id}", str(payload.get("reason") or "")
    )
    await db.commit()
    return serialize_model(stf)


@router.post("/sessions/{id}/rotate")
async def rotate_session(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("iam.sessions:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-IAM-019 (FR-007, FR-008): Rotate session credentials."""
    sess = (
        await db.execute(select(Session).where(Session.id == id, Session.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not sess:
        raise not_found("SESSION_NOT_FOUND", "Session not found")
    if sess.revoked_at is not None:
        raise conflict("INVALID_STATE", "Cannot rotate a revoked session")
    assert_row_version(sess, payload.get("row_version"))
    fam = sess.family_id or uuid.uuid4().hex
    _raw, new_digest, new_exp = create_refresh_token(str(sess.id), fam, str(ctx.tenant_id))
    sess.previous_refresh_digest = sess.refresh_token_digest
    sess.refresh_token_digest = new_digest
    sess.expires_at = new_exp
    sess.row_version += 1
    await db.commit()
    return serialize_model(sess)


@router.post("/sessions/{id}/logout")
async def logout_session_by_id(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-IAM-020: Revoke an active session (own session or IAM admin)."""
    sess = (
        await db.execute(select(Session).where(Session.id == id, Session.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not sess:
        raise not_found("SESSION_NOT_FOUND", "Session not found")
    is_own = (
        sess.id == ctx.session_id
        or (ctx.staff and sess.staff_id == ctx.staff.id)
        or (ctx.passenger and sess.passenger_id == ctx.passenger.id)
    )
    can_manage_iam = bool(ctx.permissions.get("IAM", {}).get("manage")) or ctx.role_code == "SYS"
    if not is_own and not can_manage_iam:
        raise forbidden("FORBIDDEN", "Cannot revoke another principal's session")
    sess.revoked_at = utc_now()
    sess.row_version += 1
    await db.commit()
    return serialize_model(sess)


@router.post("/accounts/{id}/verify")
async def verify_passenger_account(
    id: uuid.UUID,
    payload: dict[str, Any] = Body(default={}),
    ctx: PrincipalContext = Depends(require_permission("cus.accounts:M")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """API-CUS-005 (FR-052, AC-052): Verify passenger account contact ownership."""
    acct = (
        await db.execute(select(Account).where(Account.id == id, Account.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if not acct:
        raise not_found("ACCOUNT_NOT_FOUND", "Passenger account not found")
    assert_row_version(acct, payload.get("row_version"))
    acct.verified_at = utc_now()
    if acct.email is None:
        acct.phone_verified_at = acct.verified_at
    acct.row_version += 1
    await record_audit_event(db, ctx.tenant_id, ctx.actor_ref, "ACCOUNT_VERIFIED", f"account:{acct.id}")
    await db.commit()
    return serialize_model(acct)
