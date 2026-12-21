from dataclasses import dataclass, field
from datetime import datetime
import uuid
from fastapi import Depends, Header, Request
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import forbidden, unauthorized, unprocessable
from app.core.rbac import DEFAULT_RBAC_MATRIX, PASSENGER_SELF_SERVICE, parse_permission_code
from app.core.security import decode_token, ensure_utc, sha256_hex, utc_now
from app.models import Account, Assignment, Operator, RolePermission, Session, Staff


@dataclass
class PrincipalContext:
    tenant_id: uuid.UUID
    principal_type: str  # "staff" | "passenger" | "guest"
    actor_ref: str
    role_code: str
    session_id: uuid.UUID | None = None
    staff: Staff | None = None
    passenger: Account | None = None
    checkout_ref: uuid.UUID | None = None
    guest_booking_id: uuid.UUID | None = None
    scope_code: str = "full"
    mfa_verified: bool = False
    active_station_id: uuid.UUID | None = None
    assigned_station_ids: list[uuid.UUID] = field(default_factory=list)
    permissions: dict[str, dict[str, bool]] = field(default_factory=dict)


async def apply_rls_tenant(db: AsyncSession, tenant_id: uuid.UUID) -> None:
    """SEC-01: Bind PostgreSQL transaction-local RLS tenant variable (no-op on SQLite)."""
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        await db.execute(
            text("SELECT set_config('app.current_tenant_id', :tid, true)"),
            {"tid": str(tenant_id)},
        )


async def load_role_permissions(
    db: AsyncSession, tenant_id: uuid.UUID, role_code: str
) -> dict[str, dict[str, bool]]:
    base = {
        mod: dict(flags)
        for mod, flags in DEFAULT_RBAC_MATRIX.get(role_code, {}).items()
    }
    rows = (
        await db.execute(
            select(RolePermission).where(
                RolePermission.tenant_id == tenant_id,
                RolePermission.role_code == role_code,
            )
        )
    ).scalars().all()
    for r in rows:
        if isinstance(r.flags_json, dict):
            merged = dict(base.get(r.module_code, {}))
            merged.update({k: bool(v) for k, v in r.flags_json.items()})
            base[r.module_code] = merged
    return base


async def get_optional_principal(
    request: Request,
    db: AsyncSession = Depends(get_db),
    authorization: str | None = Header(default=None),
    x_station_id: str | None = Header(default=None, alias="X-Station-Id"),
    x_now_override: str | None = Header(default=None, alias="X-Test-Now"),
) -> PrincipalContext | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    raw_token = authorization.split(" ", 1)[1].strip()
    if not raw_token:
        return None

    try:
        claims = decode_token(raw_token)
    except ValueError:
        raise unauthorized("INVALID_TOKEN", "Invalid or expired access token")

    if claims.get("typ") != "access":
        raise unauthorized("INVALID_TOKEN_TYPE", "Expected access token")

    # FR-007 / AC-007: Bind exactly one signed-in principal to each session
    has_staff = bool(claims.get("staff_id"))
    has_pax = bool(claims.get("passenger_id"))
    has_guest = bool(claims.get("checkout_ref") or claims.get("guest_booking_id"))
    if sum([has_staff, has_pax, has_guest]) != 1:
        raise unauthorized("PRINCIPAL_CONFLICT", "Session must bind exactly one principal")

    now = utc_now()
    # The clock override exists for automated tests only; anywhere else it would let a caller revive
    # expired holds, sessions and station assignments.
    if x_now_override and settings.ENVIRONMENT == "test":
        try:
            now = ensure_utc(datetime.fromisoformat(x_now_override.replace("Z", "+00:00"))) or now
        except ValueError:
            pass
    request.state.effective_now = now

    sid_str = claims.get("sid")
    tid_str = claims.get("tid")
    if not sid_str or not tid_str:
        raise unauthorized("INVALID_SESSION", "Missing session or tenant claim")

    tenant_id = uuid.UUID(str(tid_str))
    session_id = uuid.UUID(str(sid_str))
    await apply_rls_tenant(db, tenant_id)

    sess = (
        await db.execute(
            select(Session).where(Session.id == session_id, Session.tenant_id == tenant_id)
        )
    ).scalar_one_or_none()
    if not sess:
        raise unauthorized("SESSION_NOT_FOUND", "Session no longer exists")
    if sess.revoked_at is not None:
        raise unauthorized("SESSION_REVOKED", "Session has been revoked")
    if (ensure_utc(sess.expires_at) or now) <= now:
        raise unauthorized("SESSION_EXPIRED", "Session has expired")

    # Double-check DB session row principal exclusivity (FR-007)
    db_has_staff = sess.staff_id is not None
    db_has_pax = sess.passenger_id is not None
    db_has_guest = sess.checkout_ref is not None or sess.guest_booking_id is not None
    if sum([db_has_staff, db_has_pax, db_has_guest]) != 1:
        raise unauthorized("PRINCIPAL_CONFLICT", "Corrupt multi-principal session rejected")

    if db_has_staff:
        staff = (
            await db.execute(
                select(Staff).where(Staff.id == sess.staff_id, Staff.tenant_id == tenant_id)
            )
        ).scalar_one_or_none()
        # FR-003 / AC-003: Revoke access immediately when staff account is disabled
        if not staff or not staff.enabled:
            raise forbidden("ACCOUNT_DISABLED", "Staff account is disabled")

        # Load active station assignments (FR-005, FR-006)
        assignments = (
            await db.execute(
                select(Assignment).where(
                    Assignment.tenant_id == tenant_id,
                    Assignment.staff_id == staff.id,
                )
            )
        ).scalars().all()
        active_stations = [
            a.station_id
            for a in assignments
            if (ensure_utc(a.valid_from) or now) <= now < (ensure_utc(a.valid_until) or now)
        ]

        chosen_station: uuid.UUID | None = None
        if x_station_id:
            try:
                chosen_station = uuid.UUID(x_station_id)
            except ValueError:
                chosen_station = None
        if not chosen_station:
            chosen_station = active_stations[0] if active_stations else staff.default_station_id

        perms = await load_role_permissions(db, tenant_id, staff.role_code)
        return PrincipalContext(
            tenant_id=tenant_id,
            principal_type="staff",
            actor_ref=f"staff:{staff.email}",
            role_code=staff.role_code,
            session_id=sess.id,
            staff=staff,
            scope_code=sess.scope_code,
            mfa_verified=bool(sess.mfa_verified),
            active_station_id=chosen_station,
            assigned_station_ids=active_stations,
            permissions=perms,
        )

    if db_has_pax:
        acct = (
            await db.execute(
                select(Account).where(Account.id == sess.passenger_id, Account.tenant_id == tenant_id)
            )
        ).scalar_one_or_none()
        if not acct:
            raise unauthorized("ACCOUNT_NOT_FOUND", "Passenger account not found")
        perms = await load_role_permissions(db, tenant_id, "PAX")
        return PrincipalContext(
            tenant_id=tenant_id,
            principal_type="passenger",
            actor_ref=f"pax:{acct.login_name}",
            role_code="PAX",
            session_id=sess.id,
            passenger=acct,
            scope_code=sess.scope_code,
            mfa_verified=False,
            permissions=perms,
        )

    perms = await load_role_permissions(db, tenant_id, "PAX")
    return PrincipalContext(
        tenant_id=tenant_id,
        principal_type="guest",
        actor_ref=f"guest:{sess.id}",
        role_code="PAX",
        session_id=sess.id,
        checkout_ref=sess.checkout_ref,
        guest_booking_id=sess.guest_booking_id,
        scope_code=sess.scope_code,
        mfa_verified=False,
        permissions=perms,
    )


async def get_current_principal(
    ctx: PrincipalContext | None = Depends(get_optional_principal),
) -> PrincipalContext:
    if ctx is None:
        raise unauthorized("AUTH_REQUIRED", "Valid Bearer token required")
    return ctx


def require_permission(perm_or_module: str, action: str | None = None, require_mfa: bool = False):
    """Enforce SRS Section 16 RBAC permission ceiling + optional MFA check (FR-004, SEC-07).

    Passengers and guests are limited to PASSENGER_SELF_SERVICE and can never use an MFA-gated operation.
    """
    if ":" in perm_or_module:
        mod_code, _res, flag = parse_permission_code(perm_or_module)
    else:
        mod_code = perm_or_module.upper()
        flag = action or "view"

    async def _dep(ctx: PrincipalContext = Depends(get_current_principal)) -> PrincipalContext:
        if ctx.principal_type != "staff" and (require_mfa or perm_or_module not in PASSENGER_SELF_SERVICE):
            raise forbidden("PERMISSION_DENIED", "This operation is restricted to operator staff")
        if ctx.role_code != "SYS":
            mod_flags = ctx.permissions.get(mod_code, {})
            allowed = bool(mod_flags.get(flag)) or (
                flag in ("approve", "void", "export") and bool(mod_flags.get("manage"))
            )
            if not allowed:
                raise forbidden(
                    "PERMISSION_DENIED",
                    f"Role {ctx.role_code} lacks {mod_code}:{flag} permission",
                )
        if require_mfa:
            assert_mfa(ctx)
        return ctx

    return _dep


def assert_mfa(ctx: PrincipalContext) -> None:
    """BR-IAM-02 / AC-004: a password-only session cannot perform privileged work, whatever its role."""
    if ctx.principal_type != "staff" or not ctx.mfa_verified:
        raise forbidden(
            "MFA_REQUIRED",
            "Second-factor authentication (TOTP 2FA) is required for this privileged operation",
        )


def has_flag(ctx: PrincipalContext, module_code: str, flag: str) -> bool:
    """True only when the role holds this exact flag (no manage -> approve widening)."""
    return ctx.role_code == "SYS" or bool(ctx.permissions.get(module_code, {}).get(flag))


async def require_staff(ctx: PrincipalContext = Depends(get_current_principal)) -> PrincipalContext:
    """Operator-console endpoints that every staff role may use but passengers and guests may not."""
    if ctx.principal_type != "staff":
        raise forbidden("PERMISSION_DENIED", "This operation is restricted to operator staff")
    return ctx


def verify_station_scope(ctx: PrincipalContext, station_id: uuid.UUID) -> None:
    """Enforce FR-005, FR-006, SEC-02: restrict counter/station operations to active unexpired assignments."""
    if ctx.role_code == "SYS":
        return
    if ctx.principal_type != "staff":
        raise forbidden("STATION_SCOPE_DENIED", "Staff station assignment required")
    # Check active unexpired assignments strictly
    if station_id not in ctx.assigned_station_ids:
        raise forbidden(
            "STATION_ASSIGNMENT_REQUIRED",
            "Staff member does not hold an active unexpired assignment for this station",
        )


async def resolve_public_tenant_id(
    db: AsyncSession,
    ctx: PrincipalContext | None,
    operator_code: str | None = None,
) -> uuid.UUID:
    if ctx is not None:
        await apply_rls_tenant(db, ctx.tenant_id)
        return ctx.tenant_id
    if operator_code:
        op = (
            await db.execute(select(Operator).where(Operator.operator_code == operator_code.strip().upper()))
        ).scalar_one_or_none()
        if not op:
            raise unprocessable("UNKNOWN_OPERATOR", f"Unknown operator_code: {operator_code}")
        await apply_rls_tenant(db, op.id)
        return op.id
    # The public site belongs to the company set up first; adding another one must not replace it
    first_op = (
        await db.execute(select(Operator).order_by(Operator.created_at.asc(), Operator.operator_code.asc()).limit(1))
    ).scalars().first()
    if not first_op:
        raise unprocessable("NO_OPERATOR", "No operator provisioned")
    await apply_rls_tenant(db, first_op.id)
    return first_op.id
