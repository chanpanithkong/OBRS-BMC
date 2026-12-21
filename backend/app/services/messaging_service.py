"""Outbox dispatch shared by the worker, the dispatch actions and ticket resend (FR-058, FR-059, FR-083, FR-124, FR-125).

delivery_state is what really happened: "sent" needs an accepting gateway, "simulated" means a non-production
environment without a gateway, and "failed" covers refused, unreachable or unconfigured delivery.
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Account,
    Booking,
    BookingItem,
    Contact,
    DeliveryAttempt,
    Message,
    Notification,
    Preference,
    Staff,
    Ticket,
)
from app.services.gateway_service import deliver_outbound_message

DISPATCHED_STATES = ("sent", "simulated")
_TICKET_PURPOSES = ("BOOKING_CONFIRMATION", "TICKET_REISSUED")


def delivery_outcome(result: dict[str, Any]) -> str:
    if not result.get("delivered"):
        return "failed"
    return "simulated" if result.get("mode") == "simulated_outbox" else "sent"


async def booking_contact(db: AsyncSession, booking_id: Any) -> tuple[str | None, str]:
    """The reachable contact for a booking: its own service contact, else the account's e-mail or phone."""
    ct = (
        await db.execute(
            select(Contact).where(Contact.booking_id == booking_id).order_by(Contact.created_at.asc())
        )
    ).scalars().first()
    if ct:
        return ct.contact_value, ct.channel
    acct = (
        await db.execute(
            select(Account).join(Booking, Booking.account_id == Account.id).where(Booking.id == booking_id)
        )
    ).scalar_one_or_none()
    if acct and not acct.email:
        return acct.phone, "sms"
    return acct.email if acct else None, "email"


async def queue_booking_message(
    db: AsyncSession, tenant_id: Any, actor_ref: str, booking_id: Any, purpose_code: str, operation_key: str, body: str
) -> bool:
    """Put one service message for a booking in the outbox; the same operation never writes to a passenger twice."""
    known = (
        await db.execute(
            select(Message.id).where(Message.tenant_id == tenant_id, Message.operation_key == operation_key)
        )
    ).scalar_one_or_none()
    if known:
        return False
    recipient, channel = await booking_contact(db, booking_id)
    db.add(
        Message(
            tenant_id=tenant_id,
            created_by=actor_ref,
            booking_id=booking_id,
            purpose_code=purpose_code,
            channel=channel,
            operation_key=operation_key,
            delivery_state="queued",
            recipient=recipient,
            body_preview=body,
        )
    )
    await db.flush()
    return True


async def notify_roles(
    db: AsyncSession,
    tenant_id: Any,
    roles: tuple[str, ...],
    title: str,
    title_km: str,
    body: str,
    link_url: str,
    severity: str = "warning",
) -> None:
    """Tell the staff who have to act, and nobody else, that something is waiting for them."""
    staff_ids = (
        await db.execute(
            select(Staff.id).where(
                Staff.tenant_id == tenant_id, Staff.role_code.in_(roles), Staff.enabled.is_(True)
            )
        )
    ).scalars().all()
    for staff_id in staff_ids:
        db.add(
            Notification(
                tenant_id=tenant_id,
                created_by="system:workflow",
                recipient_staff_id=staff_id,
                title=title,
                title_km=title_km,
                body=body,
                severity=severity,
                link_url=link_url,
            )
        )
    try:
        from app.services.telegram_service import queue_telegram_alert

        queue_telegram_alert(db, tenant_id, title=title, body=body, severity=severity, link_url=link_url)
    except Exception:
        pass


async def _promotional_consent_withdrawn(db: AsyncSession, msg: Message) -> bool:
    if msg.purpose_code.upper() != "PROMOTIONAL" or not msg.booking_id:
        return False
    pref = (
        await db.execute(
            select(Preference)
            .join(Booking, Booking.account_id == Preference.account_id)
            .where(
                Booking.id == msg.booking_id,
                Preference.purpose == "promotional",
                Preference.channel == msg.channel,
            )
        )
    ).scalars().first()
    return pref is not None and not pref.allowed


async def dispatch_message(db: AsyncSession, msg: Message, recipient: str | None = None) -> str:
    """Send one outbox message once and record the real outcome. The caller commits."""
    if msg.delivery_state in DISPATCHED_STATES:
        return msg.delivery_state
    if await _promotional_consent_withdrawn(db, msg):
        msg.delivery_state = "suppressed"
        msg.row_version += 1
        return msg.delivery_state

    recipient = recipient or msg.recipient
    if not recipient and msg.booking_id:
        recipient, msg.channel = await booking_contact(db, msg.booking_id)
    if recipient:
        msg.recipient = recipient
        result = await deliver_outbound_message(
            msg.channel,
            recipient,
            f"ICT BMC OBRS - {msg.purpose_code.replace('_', ' ').title()}",
            msg.body_preview or msg.purpose_code,
        )
        msg.delivery_state = delivery_outcome(result)
    else:
        msg.delivery_state = "failed"
    msg.row_version += 1

    if msg.purpose_code in _TICKET_PURPOSES and msg.booking_id:
        tickets = (
            await db.execute(
                select(Ticket)
                .join(BookingItem, BookingItem.id == Ticket.item_id)
                .where(BookingItem.booking_id == msg.booking_id, Ticket.status == "issued")
            )
        ).scalars().all()
        for tkt in tickets:
            db.add(
                DeliveryAttempt(
                    tenant_id=msg.tenant_id,
                    created_by="system:outbox",
                    ticket_id=tkt.id,
                    channel=msg.channel,
                    outcome=msg.delivery_state,
                    provider_ref=f"msg-{msg.id}",
                )
            )
    return msg.delivery_state
