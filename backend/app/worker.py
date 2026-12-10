"""Standalone Asynchronous Outbox & Hold-Expiry Worker (SRS Section 12.4, NFR-35, SEC-10, Appendix A)."""

import asyncio
import uuid

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, engine
from app.core.security import utc_now
from app.models import Booking, Contact, Hold, Message, Preference, Session
from app.services.domain_service import release_or_expire_hold
from app.services.gateway_service import deliver_outbound_message, try_acquire_redis_lock

WORKER_INSTANCE_ID = f"obrs-worker-{uuid.uuid4().hex[:8]}"


async def run_sweep_iteration() -> dict[str, int]:
    """Execute one idempotent sweep across expired seat holds, expired sessions, and queued outbox messages."""
    if not await try_acquire_redis_lock("obrs:worker:sweep_lock", WORKER_INSTANCE_ID, ttl_seconds=25):
        return {"holds_expired": 0, "sessions_revoked": 0, "messages_dispatched": 0}

    now = utc_now()
    holds_cnt = 0
    sess_cnt = 0
    msg_cnt = 0

    async with AsyncSessionLocal() as db:
        expired_holds = (
            await db.execute(
                select(Hold)
                .where(Hold.status == "active", Hold.expires_at <= now)
                .limit(100)
                .with_for_update()
            )
        ).scalars().all()
        for h in expired_holds:
            await release_or_expire_hold(db, h.tenant_id, "worker:expiry_sweep", h, "expired", now)
            holds_cnt += 1

        expired_sessions = (
            await db.execute(
                select(Session)
                .where(Session.revoked_at.is_(None), Session.expires_at <= now)
                .limit(200)
            )
        ).scalars().all()
        for s in expired_sessions:
            s.revoked_at = now
            s.row_version += 1
            sess_cnt += 1

        queued_msgs = (
            await db.execute(
                select(Message)
                .where(Message.delivery_state == "queued")
                .limit(50)
                .with_for_update()
            )
        ).scalars().all()
        for m in queued_msgs:
            # Evaluate promotional consent at dispatch (FR-059)
            suppressed = False
            recipient = "passenger@obrs.kh"
            if m.booking_id:
                ct = (await db.execute(select(Contact).where(Contact.booking_id == m.booking_id))).scalars().first()
                if ct:
                    recipient = ct.contact_value
                if m.purpose_code.upper() == "PROMOTIONAL":
                    bkg = (await db.execute(select(Booking).where(Booking.id == m.booking_id))).scalar_one_or_none()
                    if bkg and bkg.account_id:
                        pref = (
                            await db.execute(
                                select(Preference).where(
                                    Preference.account_id == bkg.account_id,
                                    Preference.purpose == "promotional",
                                    Preference.channel == m.channel,
                                )
                            )
                        ).scalars().first()
                        if pref and not pref.allowed:
                            suppressed = True
            if suppressed:
                m.delivery_state = "suppressed"
            else:
                await deliver_outbound_message(
                    m.channel,
                    recipient,
                    f"OBRS {m.purpose_code}",
                    f"OBRS Notice ({m.occurrence_key})",
                )
                m.delivery_state = "sent"
                msg_cnt += 1
            m.row_version += 1

        if holds_cnt or sess_cnt or msg_cnt:
            await db.commit()

    return {
        "holds_expired": holds_cnt,
        "sessions_revoked": sess_cnt,
        "messages_dispatched": msg_cnt,
    }


async def worker_forever(interval_seconds: int = 20) -> None:
    try:
        while True:
            try:
                await run_sweep_iteration()
            except asyncio.CancelledError:
                break
            except Exception:
                pass
            await asyncio.sleep(interval_seconds)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(worker_forever())
