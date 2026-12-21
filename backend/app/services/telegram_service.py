"""Telegram Group Activity & Operational Log Dispatcher.

Queues sanitized, human-readable HTML activity summaries into the standard Message outbox
(channel="telegram") so the standalone worker delivers them asynchronously without adding
latency to bookings, boarding scans, or financial postings.
"""

from html import escape
from typing import Any
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import Message

ALL_TELEGRAM_CATEGORIES = (
    "bookings",
    "payments",
    "boarding",
    "disruptions",
    "finance",
    "security",
    "alerts",
)

_CATEGORY_ICONS = {
    "bookings": "🎫",
    "payments": "💳",
    "boarding": "🚌",
    "disruptions": "⚠️",
    "finance": "💰",
    "security": "🔐",
    "alerts": "🚨",
}


def is_telegram_configured() -> bool:
    return bool(settings.TELEGRAM_BOT_TOKEN.strip() and settings.TELEGRAM_CHAT_ID.strip())


def enabled_telegram_categories() -> list[str]:
    raw = [c.strip().lower() for c in settings.TELEGRAM_EVENTS.split(",") if c.strip()]
    if "all" in raw or "*" in raw:
        return list(ALL_TELEGRAM_CATEGORIES)
    return [c for c in ALL_TELEGRAM_CATEGORIES if c in raw]


def classify_audit_event(event_type: str) -> str | None:
    """Map an AuditEvent.event_type to a Telegram notification category, or None to ignore noisy events."""
    et = event_type.strip().upper()
    if not et or et.startswith("TELEGRAM_"):
        return None
    if any(k in et for k in ("BOOKING", "COUNTER_SALE", "EXCHANGE", "CANCELLATION", "CANCEL_BOOKING")):
        return "bookings"
    if any(k in et for k in ("PAYMENT", "SETTLEMENT", "CAPTURE", "RECONCILIATION")):
        return "payments"
    if any(k in et for k in ("BOARD", "MANIFEST", "OUTAGE_ENTRY", "TRIP_DEPART")):
        return "boarding"
    if any(k in et for k in ("DISRUPTION", "VEHICLE_SWAP", "TRIP_CANCEL", "TRIP_DELAY")):
        return "disruptions"
    if any(k in et for k in ("SHIFT", "REFUND", "CLOSING", "JOURNAL", "TAX_RULE")):
        return "finance"
    if any(k in et for k in ("LOGIN", "LOCK", "MFA", "RBAC", "ROLE_PERMISSION", "BACKUP", "PASSWORD", "STAFF_")):
        return "security"
    return None


def format_telegram_activity(
    category: str,
    title: str,
    actor_ref: str,
    target_ref: str,
    reason_text: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> str:
    icon = _CATEGORY_ICONS.get(category, "📌")
    lines = [
        f"{icon} <b>OBRS · {escape(title)}</b>",
        f"<b>Category:</b> {escape(category.title())}",
        f"<b>Actor:</b> <code>{escape(actor_ref)}</code>",
        f"<b>Target:</b> <code>{escape(target_ref)}</code>",
    ]
    if reason_text:
        lines.append(f"<b>Note:</b> {escape(reason_text)}")
    if metadata:
        preview_items = []
        for k, v in list(metadata.items())[:6]:
            if v is None or v == "":
                continue
            preview_items.append(f"• {escape(str(k))}: <code>{escape(str(v)[:120])}</code>")
        if preview_items:
            lines.append("\n".join(preview_items))
    return "\n".join(lines)


def queue_telegram_for_audit(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    actor_ref: str,
    event_type: str,
    target_ref: str,
    reason_text: str | None = None,
    metadata: dict[str, Any] | None = None,
    force: bool = False,
) -> Message | None:
    """Queue an audit activity into the Message outbox for Telegram group delivery when configured."""
    if not force and not is_telegram_configured():
        return None
    category = classify_audit_event(event_type)
    if not category:
        return None
    if not force and category not in enabled_telegram_categories():
        return None

    chat_id = settings.TELEGRAM_CHAT_ID.strip() or "telegram:unconfigured"
    body = format_telegram_activity(
        category=category,
        title=event_type.replace("_", " ").title(),
        actor_ref=actor_ref,
        target_ref=target_ref,
        reason_text=reason_text,
        metadata=metadata,
    )
    msg = Message(
        tenant_id=tenant_id,
        created_by="system:telegram",
        purpose_code=f"TELEGRAM_{category.upper()}",
        channel="telegram",
        operation_key=f"tg:{event_type}:{uuid.uuid4().hex[:12]}",
        delivery_state="queued",
        recipient=chat_id,
        body_preview=body,
    )
    db.add(msg)
    return msg


def queue_telegram_alert(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    title: str,
    body: str,
    severity: str = "warning",
    link_url: str = "",
    force: bool = False,
) -> Message | None:
    """Queue a high-priority operational alert (worker monitor or role notification) to Telegram."""
    if not force and not is_telegram_configured():
        return None
    if not force and "alerts" not in enabled_telegram_categories():
        return None

    chat_id = settings.TELEGRAM_CHAT_ID.strip() or "telegram:unconfigured"
    icon = "🚨" if severity == "danger" else "⚠️" if severity == "warning" else "ℹ️"
    lines = [
        f"{icon} <b>OBRS Alert · {escape(title)}</b>",
        escape(body),
    ]
    if link_url:
        lines.append(f"<b>Console:</b> <code>{escape(link_url)}</code>")
    msg = Message(
        tenant_id=tenant_id,
        created_by="system:telegram",
        purpose_code="TELEGRAM_ALERTS",
        channel="telegram",
        operation_key=f"tg:alert:{uuid.uuid4().hex[:12]}",
        delivery_state="queued",
        recipient=chat_id,
        body_preview="\n".join(lines),
    )
    db.add(msg)
    return msg
