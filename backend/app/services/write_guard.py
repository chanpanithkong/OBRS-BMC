"""Guards for the generic /<resource> create and update routes.

Status, totals, tokens and other derived values belong to the action endpoints (SRS Section 15, Appendix H).
The generic routes reject attempts to set them, reject references to another operator's records (SEC-01), and
protect definitions that already sold travel depends on (FR-011, FR-018, FR-086).
"""

from datetime import datetime
from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Base
from app.core.deps import PrincipalContext, assert_mfa
from app.core.exceptions import conflict, forbidden, unprocessable
from app.core.ownership import assert_booking_access, assert_item_access, assert_hold_access, is_staff
from app.core.rbac import ROLE_DEFINITIONS
from app.core.security import ensure_utc
from app.models import Booking, Hold, Trip

SERVER_MANAGED = {
    "id", "tenant_id", "created_at", "updated_at", "created_by", "row_version", "doc_number", "status",
    "password_hash", "totp_secret", "totp_enabled", "failed_attempts", "locked_until", "last_login_at",
}

# Never settable through a generic create or update; an action endpoint owns each of them.
DERIVED: dict[str, set[str]] = {
    "promotions": {"redeemed_count"},
    "restrictions": {"state_code"},
    "layouts": {"published"},
    "trips": {"sales_paused"},
    "accounts": {"verified_at", "phone_verified_at"},
    "contacts": {"verified_at"},
    "cancellations": {"state_code", "requested_at"},
    "exchanges": {"new_item_id", "settlement_id"},
    "reaccommodations": {"outcome_code", "alternate_trip_id", "replacement_item_id"},
    "report-runs": {"result_snapshot", "export_object_key", "requested_by"},
    "imports": {"errors", "validation_report", "source_digest", "row_count"},
    "incidents": {"opened_at"},
    "swaps": {"initiated_at"},
    "manifests": {"entries", "generated_at", "revision"},
}

# Sent by existing forms but always computed by the server: accepted and replaced, not an error.
COMPUTED: dict[str, set[str]] = {
    "cancellations": {"penalty", "policy_id"},
    "exchanges": {"fare_delta"},
    "routes": {"active"},
    "reaccommodations": {"outcome_code"},
    "boarding-events": {"actor_id"},
}

# Additionally fixed once the record exists. "*" freezes the whole record.
FROZEN_ON_UPDATE: dict[str, set[str]] = {
    "bookings": {
        "pnr", "currency", "total", "fee_total", "fee_refundable", "hold_id", "quote_id", "return_hold_id", "account_id",
        "contact_id", "policy_id", "origin_service_date", "purchased_at",
    },
    "tickets": {"*"},
    "manifests": {"*"},
    "closings": {"*"},
    "shifts": {"*"},
    "cancellations": {"*"},
    "exchanges": {"*"},
    "travelers": {"booking_id"},
    "contacts": {"booking_id"},
    "preferences": {"account_id", "changed_at"},
    "reconciliation-cases": {"provider_event_id", "settlement_id"},
    "reaccommodations": {"item_id", "incident_id"},
    "swaps": {"trip_id"},
    "notices": {"incident_id"},
}

# The only columns a passenger may change on their own records.
PASSENGER_EDITABLE: dict[str, set[str]] = {
    "accounts": {"full_name", "full_name_km", "phone", "locale"},
    "travelers": {"name_display", "assistance_code"},
    "contacts": {"contact_value", "channel"},
    "preferences": {"allowed"},
}

TRIP_SCHEDULE_FIELDS = {
    "route_id", "vehicle_id", "layout_id", "calendar_id", "service_date", "service_code",
    "scheduled_start", "scheduled_end",
}

_ROLE_CODES = {r["code"] for r in ROLE_DEFINITIONS} - {"PAX"}


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, datetime) and isinstance(b, datetime):
        return ensure_utc(a) == ensure_utc(b)
    return a == b


def changed_columns(model: Any, payload: dict[str, Any], existing: Any, coerce) -> dict[str, Any]:
    """Coerced values that really differ, so forms may echo a whole record back unchanged."""
    out: dict[str, Any] = {}
    for col in model.__table__.columns:
        if col.name in payload:
            value = coerce(col, payload[col.name])
            if not _same(value, getattr(existing, col.name)):
                out[col.name] = value
    return out


def assert_writable(slug: str, names: set[str], *, updating: bool) -> None:
    blocked = SERVER_MANAGED | DERIVED.get(slug, set())
    frozen = FROZEN_ON_UPDATE.get(slug, set()) if updating else set()
    if not updating:
        blocked = blocked - COMPUTED.get(slug, set())
    bad = sorted(names if "*" in frozen else names & (blocked | frozen))
    if bad:
        raise unprocessable(
            "PROTECTED_FIELD",
            f"{', '.join(bad)} cannot be set directly on {slug}; use the corresponding action",
            {"fields": bad},
        )


async def assert_tenant_references(db: AsyncSession, ctx: PrincipalContext, model: Any, values: dict[str, Any]) -> None:
    """SEC-01: every foreign key written must point at a record of the caller's own operator."""
    for col in model.__table__.columns:
        value = values.get(col.name)
        if value is None or not col.foreign_keys:
            continue
        target = next(iter(col.foreign_keys)).column.table
        target = Base.metadata.tables[target.name]
        found = (
            await db.execute(
                select(target.c.id).where(target.c.id == value, target.c.tenant_id == ctx.tenant_id)
            )
        ).scalar_one_or_none()
        if found is None:
            raise unprocessable("INVALID_REFERENCE", f"{col.name} does not reference an existing {target.name} record")


async def assert_passenger_write(
    db: AsyncSession, ctx: PrincipalContext, slug: str, values: dict[str, Any], *, updating: bool
) -> None:
    if is_staff(ctx):
        return
    if updating:
        extra = sorted(set(values) - PASSENGER_EDITABLE.get(slug, set()))
        if extra:
            raise forbidden("PERMISSION_DENIED", f"Passengers cannot change: {', '.join(extra)}")
        return
    if slug == "preferences":
        if not ctx.passenger or values.get("account_id") not in (None, ctx.passenger.id):
            raise forbidden("OWNERSHIP_REQUIRED", "Preferences belong to the signed-in passenger")
    elif values.get("booking_id"):
        assert_booking_access(
            ctx, (await db.execute(select(Booking).where(Booking.id == values["booking_id"]))).scalar_one_or_none()
        )
    item_id = values.get("item_id") or values.get("old_item_id")
    if item_id:
        await assert_item_access(db, ctx, item_id)
    if values.get("new_hold_id"):
        assert_hold_access(
            ctx, (await db.execute(select(Hold).where(Hold.id == values["new_hold_id"]))).scalar_one_or_none()
        )


async def assert_definition_unlocked(
    db: AsyncSession, ctx: PrincipalContext, slug: str, values: dict[str, Any], existing: Any | None
) -> None:
    """Published travel keeps the route, layout, timetable and policy it was sold with."""
    tid = ctx.tenant_id

    if slug == "operators" and existing is not None and "sales_enabled" in values:
        assert_mfa(ctx)  # FR-004: same control as POST /operators/{id}/suspend

    elif slug == "staff":
        target_role = values.get("role_code")
        if target_role and target_role not in _ROLE_CODES:
            raise unprocessable("INVALID_ROLE", f"Unknown staff role '{target_role}'")
        if ctx.role_code != "SYS" and (target_role == "SYS" or (existing is not None and existing.role_code == "SYS")):
            raise forbidden("ROLE_ESCALATION", "Only a system principal can create or change a SYS account")
        if existing is not None and target_role and ctx.staff and existing.id == ctx.staff.id:
            raise forbidden("SEPARATION_OF_DUTIES_VIOLATION", "You cannot change your own role")

    elif slug == "routes" and values.get("active"):
        raise conflict("USE_PUBLISH_ACTION", "Activate a route with its Publish action, which checks every leg")

    elif slug == "trips" and existing is not None and existing.status != "draft":
        if set(values) & TRIP_SCHEDULE_FIELDS:
            raise conflict("TRIP_PUBLISHED", "A published departure changes through an incident or vehicle swap")

    elif slug == "trip-calls":
        trip_id = values.get("trip_id") or (existing.trip_id if existing else None)
        status = (await db.execute(select(Trip.status).where(Trip.id == trip_id))).scalar_one_or_none()
        if status not in (None, "draft") and values:
            raise conflict("TRIP_PUBLISHED", "Published times change through an incident, which keeps the original time")

    elif slug == "stop-calls":
        for route_id in {values.get("route_id"), existing.route_id if existing else None} - {None}:
            await _assert_no_published_trip(
                db, tid, Trip.route_id == route_id, "ROUTE_IN_USE",
                "Create a new route revision before changing stops that published trips use (FR-011)",
            )

    elif slug == "seats":
        for layout_id in {values.get("layout_id"), existing.layout_id if existing else None} - {None}:
            await _assert_no_published_trip(
                db, tid, Trip.layout_id == layout_id, "LAYOUT_IN_USE",
                "Create a new layout revision before changing seats that published trips use (FR-018)",
            )

    elif slug == "policies" and existing is not None and values:
        used = (
            await db.execute(select(Booking.id).where(Booking.policy_id == existing.id).limit(1))
        ).scalar_one_or_none()
        if used:
            raise conflict("POLICY_IN_USE", "Bookings were sold under this policy; create a new version (FR-086)")

    elif slug == "boarding-events":
        # FR-101, FR-102: a hand-entered boarding record is a supervisor correction, never a substitute for a scan.
        assert_mfa(ctx)
        if ctx.role_code not in ("SUP", "SYS"):
            raise forbidden("SUPERVISOR_REQUIRED", "Manual boarding entries require a Station Supervisor")
        if not str(values.get("reason_code") or "").strip():
            raise unprocessable("REASON_REQUIRED", "A reason is mandatory for a manual boarding entry")

    elif slug == "contacts" and "***" in str(values.get("contact_value") or ""):
        raise unprocessable("MASKED_VALUE", "Enter the full contact value; the masked one cannot be saved")

    elif slug == "imports" and existing is not None and existing.status != "staged":
        if values:
            raise conflict("INVALID_STATE", "Only a staged import batch can be edited")


async def _assert_no_published_trip(db: AsyncSession, tid: uuid.UUID, clause: Any, code: str, message: str) -> None:
    used = (
        await db.execute(select(Trip.id).where(Trip.tenant_id == tid, clause, Trip.status != "draft").limit(1))
    ).scalar_one_or_none()
    if used:
        raise conflict(code, message)
