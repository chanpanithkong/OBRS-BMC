from datetime import date, datetime
from decimal import Decimal
import json
import secrets
import string
from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import conflict, unprocessable
from app.core.security import ensure_utc, sha256_hex, utc_now
from app.models import (
    ALLOWED_STATUS_TRANSITIONS,
    AuditEvent,
    Booking,
    DocumentSequence,
    IdempotencyRecord,
    JournalExport,
)

SENSITIVE_AUDIT_KEYS = {
    "password",
    "password_hash",
    "token",
    "access_token",
    "refresh_token",
    "card_number",
    "cvv",
    "pan",
    "totp_secret",
    "webhook_key",
    "opaque_token",
    "code",
    "otp",
}

ACCOUNT_LABELS = {
    "100": "Cash or PSP clearing",
    "230": "Passenger advances",
    "240": "Unapplied receipts",
    "410": "Recognized travel revenue",
}


def sanitize_audit_metadata(data: dict[str, Any] | None) -> dict[str, Any]:
    """FR-121 / SEC-28: Exclude payment secrets, passwords, full QR tokens, and OTPs from audit details."""
    if not data:
        return {}
    cleaned: dict[str, Any] = {}
    for k, v in data.items():
        kl = k.lower()
        if any(s in kl for s in SENSITIVE_AUDIT_KEYS):
            continue
        if isinstance(v, dict):
            cleaned[k] = sanitize_audit_metadata(v)
        elif isinstance(v, (uuid.UUID, Decimal, datetime, date)):
            cleaned[k] = str(v)
        else:
            cleaned[k] = v
    return cleaned


async def record_audit_event(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    actor_ref: str,
    event_type: str,
    target_ref: str,
    reason_text: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditEvent:
    sanitized = sanitize_audit_metadata(metadata)
    ev = AuditEvent(
        tenant_id=tenant_id,
        created_by=actor_ref,
        actor_ref=actor_ref,
        event_type=event_type,
        target_ref=target_ref,
        occurred_at=utc_now(),
        reason_text=reason_text,
        metadata_json=sanitized,
    )
    db.add(ev)
    try:
        from app.services.telegram_service import queue_telegram_for_audit

        queue_telegram_for_audit(
            db,
            tenant_id=tenant_id,
            actor_ref=actor_ref,
            event_type=event_type,
            target_ref=target_ref,
            reason_text=reason_text,
            metadata=sanitized,
        )
    except Exception:
        pass
    return ev


async def next_document_number(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    doc_type: str,
    year: int | None = None,
) -> str:
    """Concurrency-safe row-locked sequential document numbering (e.g. BKG-2026-0001)."""
    yr = year or utc_now().year
    stmt = (
        select(DocumentSequence)
        .where(
            DocumentSequence.tenant_id == tenant_id,
            DocumentSequence.doc_type == doc_type,
            DocumentSequence.year == yr,
        )
        .with_for_update()
    )
    seq_row = (await db.execute(stmt)).scalar_one_or_none()
    if seq_row is None:
        seq_row = DocumentSequence(
            tenant_id=tenant_id,
            doc_type=doc_type,
            year=yr,
            next_seq=2,
        )
        db.add(seq_row)
        await db.flush()
        num = 1
    else:
        num = seq_row.next_seq
        seq_row.next_seq = num + 1
        seq_row.row_version += 1
        await db.flush()
    return f"{doc_type}-{yr}-{num:04d}"


async def generate_unique_pnr(db: AsyncSession, tenant_id: uuid.UUID) -> str:
    """Appendix G: Operator-scoped, case-normalized locator such as OB7K4M."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    for _ in range(25):
        candidate = "OB" + "".join(secrets.choice(alphabet) for _ in range(4))
        existing = (
            await db.execute(
                select(Booking.id).where(Booking.tenant_id == tenant_id, Booking.pnr == candidate)
            )
        ).scalar_one_or_none()
        if not existing:
            return candidate
    return "OB" + "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))


def assert_row_version(entity: Any, expected_version: int | None) -> None:
    if expected_version is not None and hasattr(entity, "row_version"):
        if int(entity.row_version) != int(expected_version):
            raise conflict(
                "STALE_VERSION",
                f"Expected row_version {expected_version}, found {entity.row_version}",
            )


def transition_doc_status(entity: Any, target_status: str) -> None:
    """Appendix H: Enforce allowed document status transitions."""
    table_name = entity.__tablename__
    allowed_map = ALLOWED_STATUS_TRANSITIONS.get(table_name, {})
    current = entity.status
    if target_status not in allowed_map.get(current, set()):
        raise conflict(
            "INVALID_STATE",
            f"Cannot transition {table_name} from '{current}' to '{target_status}'",
            {"current_status": current, "target_status": target_status},
        )
    entity.status = target_status
    if hasattr(entity, "row_version"):
        entity.row_version += 1
    if hasattr(entity, "updated_at"):
        entity.updated_at = utc_now()


def canonical_digest(payload: Any) -> str:
    serialized = json.dumps(payload, sort_keys=True, default=str)
    return sha256_hex(serialized)


async def check_idempotency(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    endpoint: str,
    operation_key: str | None,
    payload: Any,
) -> dict[str, Any] | None:
    """FR-068, FR-070, SEC-13: Return saved response on identical retry, or 409 KEY_MISMATCH if changed."""
    if not operation_key:
        return None
    digest = canonical_digest(payload)
    rec = (
        await db.execute(
            select(IdempotencyRecord).where(
                IdempotencyRecord.tenant_id == tenant_id,
                IdempotencyRecord.endpoint == endpoint,
                IdempotencyRecord.operation_key == operation_key,
            )
        )
    ).scalar_one_or_none()
    if rec is None:
        return None
    if rec.payload_digest != digest:
        raise conflict(
            "KEY_MISMATCH",
            "Operation key was already used with different request parameters",
        )
    return rec.response_body


async def save_idempotency(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    actor_ref: str,
    endpoint: str,
    operation_key: str | None,
    payload: Any,
    status_code: int,
    response_body: dict[str, Any],
) -> None:
    if not operation_key:
        return
    digest = canonical_digest(payload)
    existing = (
        await db.execute(
            select(IdempotencyRecord).where(
                IdempotencyRecord.tenant_id == tenant_id,
                IdempotencyRecord.endpoint == endpoint,
                IdempotencyRecord.operation_key == operation_key,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        db.add(
            IdempotencyRecord(
                tenant_id=tenant_id,
                created_by=actor_ref,
                endpoint=endpoint,
                operation_key=operation_key,
                payload_digest=digest,
                status_code=status_code,
                response_body=response_body,
            )
        )


def mask_contact_value(val: str, channel: str | None = None) -> str:
    """FR-057, SEC-16: Mask contact details on shared counters (keep last 4 digits of phone / masked email)."""
    if not val:
        return ""
    if "@" in val or channel == "email":
        parts = val.split("@", 1)
        if len(parts) == 2:
            prefix = parts[0][:1] + "***"
            return f"{prefix}@{parts[1]}"
    digits = [c for c in val if c.isdigit()]
    if len(digits) >= 4:
        return "***" + "".join(digits[-4:])
    return "***"


def serialize_model(obj: Any, mask_contacts: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for col in obj.__table__.columns:
        name = col.name
        if name in ("password_hash", "totp_secret", "refresh_token_digest", "previous_refresh_digest"):
            continue
        val = getattr(obj, name)
        if isinstance(val, uuid.UUID):
            out[name] = str(val)
        elif isinstance(val, Decimal):
            # Format clean decimal string without trailing noise while preserving 2-4 decimal places
            q = val.quantize(Decimal("0.01")) if val == val.quantize(Decimal("0.01")) else val.normalize()
            out[name] = str(q)
        elif isinstance(val, datetime):
            # SQLite drops the zone, and a browser would then read the UTC time as local
            out[name] = ensure_utc(val).isoformat()
        elif isinstance(val, date):
            out[name] = val.isoformat()
        else:
            out[name] = val

    if mask_contacts and "contact_value" in out and out["contact_value"]:
        out["contact_value"] = mask_contact_value(str(out["contact_value"]), out.get("channel"))
    return out


async def post_balanced_journal(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    actor_ref: str,
    event_ref: str,
    currency: str,
    lines: list[tuple[str, Decimal, Decimal, str]],
    settlement_id: uuid.UUID | None = None,
) -> list[JournalExport]:
    """FR-118, FR-119, Appendix F: Post balanced double-entry journal lines idempotently by event_ref."""
    existing = (
        await db.execute(
            select(JournalExport).where(
                JournalExport.tenant_id == tenant_id,
                JournalExport.event_ref == event_ref,
            )
        )
    ).scalars().all()
    if existing:
        return list(existing)

    total_dr = sum((dr for _, dr, _, _ in lines), Decimal("0.0000"))
    total_cr = sum((cr for _, _, cr, _ in lines), Decimal("0.0000"))
    if total_dr != total_cr or total_dr <= Decimal("0"):
        raise unprocessable(
            "UNBALANCED_JOURNAL",
            f"Journal postings for {event_ref} are unbalanced: DR={total_dr} vs CR={total_cr}",
        )

    created_rows: list[JournalExport] = []
    for acct_code, dr, cr, desc in lines:
        je = JournalExport(
            tenant_id=tenant_id,
            created_by=actor_ref,
            settlement_id=settlement_id,
            event_ref=event_ref,
            debit=dr,
            credit=cr,
            currency=currency,
            account_code=acct_code,
            account_name=ACCOUNT_LABELS.get(acct_code, acct_code),
            description=desc,
        )
        db.add(je)
        created_rows.append(je)
    await db.flush()
    return created_rows
