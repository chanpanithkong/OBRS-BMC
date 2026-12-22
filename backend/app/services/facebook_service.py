"""Facebook Messenger Webhook Verification, Auto-Reply Assistant, and Care Escalation."""

import hashlib
import hmac
from typing import Any
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import FareRule, Message, Operator, Route
from app.services.common import record_audit_event
from app.services.gateway_service import send_facebook_messenger_message
from app.services.messaging_service import delivery_outcome, notify_roles


def is_facebook_configured() -> bool:
    return bool(
        settings.FACEBOOK_APP_SECRET.strip()
        and settings.FACEBOOK_VERIFY_TOKEN.strip()
        and settings.FACEBOOK_PAGE_ACCESS_TOKEN.strip()
    )


def verify_facebook_signature(raw_body: bytes, signature_header: str | None) -> bool:
    """Verify Meta X-Hub-Signature-256 header using FACEBOOK_APP_SECRET."""
    secret = settings.FACEBOOK_APP_SECRET.strip()
    if not secret or not signature_header:
        return False
    prefix = "sha256="
    if not signature_header.startswith(prefix):
        return False
    expected = prefix + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


async def build_messenger_reply(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    sender_psid: str,
    message_text: str,
) -> tuple[str, str, bool]:
    """Return (reply_text, intent_code, escalated_to_care) for an inbound Facebook Messenger message."""
    text = (message_text or "").strip()
    lower = text.lower()
    web_url = settings.PUBLIC_WEB_URL.rstrip("/")

    op = (await db.execute(select(Operator).where(Operator.id == tenant_id))).scalar_one_or_none()
    brand = op.display_name if op else "ICT BMC Express"
    phone = (op.phone if op and op.phone else "+855 23 998 800")

    # 1. Human support / disruption / refund escalation
    if any(k in lower for k in ("help", "agent", "support", "staff", "human", "delay", "refund", "problem", "ជួយ", "客服")):
        await notify_roles(
            db,
            tenant_id,
            roles=("CARE", "SUP"),
            title="Facebook Messenger support request",
            title_km="សំណើជំនួយពី Facebook Messenger",
            body=f"Messenger PSID {sender_psid} asked: {text[:180]}",
            link_url="/care",
            severity="warning",
        )
        reply = (
            f"Thank you for contacting {brand}. Our Customer Care team has been notified and will assist you shortly.\n"
            f"Urgent hotline: {phone}\n"
            f"Manage bookings online: {web_url}/my-trips"
        )
        return reply, "SUPPORT_ESCALATION", True

    # 2. Booking / PNR / cancellation / ticket lookup (never leak PII over unverified Messenger)
    if any(k in lower for k in ("pnr", "booking", "my trip", "my ticket", "cancel", "change", "exchange", "កក់", "订单")):
        reply = (
            f"To view your e-ticket QR code, change seats, or request a cancellation securely, open My Trips:\n"
            f"{web_url}/my-trips\n"
            f"You will need your 6-character PNR code and the phone/email used at checkout."
        )
        return reply, "BOOKING_LOOKUP", False

    # 3. Routes, schedules & starting fares
    if any(
        k in lower
        for k in (
            "route",
            "bus",
            "fare",
            "price",
            "schedule",
            "time",
            "ticket",
            "book",
            "siem reap",
            "phnom penh",
            "kampot",
            "sihanoukville",
            "battambang",
            "សំបុត្រ",
            "ឡាន",
            "票",
            "路线",
        )
    ):
        routes = (
            await db.execute(
                select(Route)
                .where(Route.tenant_id == tenant_id, Route.active.is_(True))
                .order_by(Route.route_code.asc())
                .limit(5)
            )
        ).scalars().all()
        fare_rows = (
            await db.execute(
                select(FareRule.route_id, func.min(FareRule.fare))
                .where(FareRule.tenant_id == tenant_id)
                .group_by(FareRule.route_id)
            )
        ).all()
        min_fare_by_route = {str(rid): amt for rid, amt in fare_rows if amt is not None}

        lines = [f"{brand} — Popular Express Routes:"]
        for r in routes:
            amt = min_fare_by_route.get(str(r.id))
            fare_str = f" · From ${float(amt):.2f}" if amt is not None else ""
            lines.append(f"• {r.display_name}{fare_str}")
        if not routes:
            lines.append("• Daily express departures across Cambodia")
        lines.append(f"\nSearch live seats & book now: {web_url}/search")
        return "\n".join(lines), "ROUTE_INQUIRY", False

    # 4. Default welcome menu
    reply = (
        f"Welcome to {brand}!\n"
        f"Reply with:\n"
        f"• 'routes' — live routes & starting fares\n"
        f"• 'my trips' — check PNR, e-ticket or changes\n"
        f"• 'support' — alert a Customer Care agent\n\n"
        f"Book online anytime: {web_url}"
    )
    return reply, "WELCOME", False


async def process_inbound_messenger_event(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    sender_psid: str,
    message_text: str,
    mid: str | None = None,
) -> dict[str, Any]:
    """Handle one inbound Messenger message, dispatch auto-reply, and log outbox + audit records."""
    op_key = f"fb:in:{mid}" if mid else f"fb:in:{sender_psid}:{uuid.uuid4().hex[:10]}"
    existing = (
        await db.execute(
            select(Message.id).where(Message.tenant_id == tenant_id, Message.operation_key == op_key)
        )
    ).scalar_one_or_none()
    if existing:
        return {"duplicate": True, "message_id": str(existing)}

    reply_text, intent_code, escalated = await build_messenger_reply(db, tenant_id, sender_psid, message_text)
    result = await send_facebook_messenger_message(recipient_psid=sender_psid, text=reply_text)
    state = delivery_outcome(result)

    msg = Message(
        tenant_id=tenant_id,
        created_by="webhook:facebook",
        purpose_code=f"FACEBOOK_{intent_code}",
        channel="messenger",
        operation_key=op_key,
        delivery_state=state,
        recipient=sender_psid,
        body_preview=reply_text,
    )
    db.add(msg)
    await record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_ref=f"facebook:{sender_psid}",
        event_type="FACEBOOK_WEBHOOK_RECEIVED",
        target_ref=f"messenger:{sender_psid}",
        reason_text=intent_code,
        metadata={"inbound_preview": message_text[:120], "escalated": escalated, "delivery_state": state},
    )
    await db.flush()
    return {
        "duplicate": False,
        "intent": intent_code,
        "escalated": escalated,
        "reply_text": reply_text,
        "delivered": bool(result.get("delivered")),
        "mode": result.get("mode"),
        "delivery_state": state,
        "error": result.get("error"),
        "message_id": str(msg.id),
    }
