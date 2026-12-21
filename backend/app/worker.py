"""Standalone Asynchronous Outbox & Hold-Expiry Worker (SRS Section 12.4, NFR-35, NFR-36, SEC-10, Appendix A)."""

import asyncio
from datetime import datetime, timedelta
import logging
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal, engine
from app.core.security import utc_now
from app.models import Hold, Message, Notification, ReconciliationCase, Session
from app.services.domain_service import release_or_expire_hold
from app.services.gateway_service import try_acquire_redis_lock
from app.services.messaging_service import DISPATCHED_STATES, dispatch_message

logger = logging.getLogger("obrs.worker")

WORKER_INSTANCE_ID = f"obrs-worker-{uuid.uuid4().hex[:8]}"
HOLD_BACKLOG_LIMIT = timedelta(minutes=2)
UNMATCHED_CAPTURE_LIMIT = timedelta(minutes=15)


async def _alert(
    db: AsyncSession, tenant_id: uuid.UUID, title: str, title_km: str, body: str, link_url: str
) -> bool:
    """Notify staff once per problem: an unread alert with the same title is not repeated."""
    waiting = (
        await db.execute(
            select(Notification.id)
            .where(
                Notification.tenant_id == tenant_id,
                Notification.title == title,
                Notification.is_read.is_(False),
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if waiting:
        return False
    logger.warning("%s (tenant %s): %s", title, tenant_id, body)
    db.add(
        Notification(
            tenant_id=tenant_id,
            created_by="system:monitor",
            title=title,
            title_km=title_km,
            body=body,
            severity="danger",
            link_url=link_url,
        )
    )
    try:
        from app.services.telegram_service import queue_telegram_alert

        queue_telegram_alert(db, tenant_id, title=title, body=body, severity="danger", link_url=link_url)
    except Exception:
        pass
    return True


async def _raise_operational_alerts(db: AsyncSession, now: datetime) -> int:
    """NFR-35 and NFR-36: warn staff about late hold expiry and provider captures nobody has matched."""
    raised = 0
    overdue = (
        await db.execute(
            select(Hold.tenant_id, func.count(Hold.id))
            .where(Hold.status == "active", Hold.expires_at <= now - HOLD_BACKLOG_LIMIT)
            .group_by(Hold.tenant_id)
        )
    ).all()
    for tenant_id, count in overdue:
        raised += await _alert(
            db,
            tenant_id,
            "Hold expiry is running late",
            "ការផុតកំណត់នៃការកក់ទុកកំពុងយឺត",
            f"{count} seat hold(s) were still open more than 2 minutes after expiry.",
            "/ops/holds",
        )

    unmatched = (
        await db.execute(
            select(ReconciliationCase.tenant_id, func.count(ReconciliationCase.id))
            .where(
                ReconciliationCase.status == "open",
                ReconciliationCase.reason_code == "UNMATCHED_PROVIDER_REF",
                ReconciliationCase.created_at <= now - UNMATCHED_CAPTURE_LIMIT,
            )
            .group_by(ReconciliationCase.tenant_id)
        )
    ).all()
    for tenant_id, count in unmatched:
        raised += await _alert(
            db,
            tenant_id,
            "Unmatched provider captures",
            "ការទូទាត់ដែលមិនទាន់ផ្គូផ្គង",
            f"{count} provider capture(s) have been unmatched for more than 15 minutes.",
            "/ops/reconciliation-cases",
        )
    return raised


async def _expire_holds(db: AsyncSession, now: datetime) -> int:
    holds = (
        await db.execute(
            select(Hold)
            .where(Hold.status == "active", Hold.expires_at <= now)
            .order_by(Hold.expires_at.asc())
            .limit(100)
            .with_for_update(skip_locked=True)
        )
    ).scalars().all()
    for h in holds:
        await release_or_expire_hold(db, h.tenant_id, "worker:expiry_sweep", h, "expired", now)
    return len(holds)


async def _revoke_sessions(db: AsyncSession, now: datetime) -> int:
    sessions = (
        await db.execute(
            select(Session).where(Session.revoked_at.is_(None), Session.expires_at <= now).limit(200)
        )
    ).scalars().all()
    for s in sessions:
        s.revoked_at = now
        s.row_version += 1
    return len(sessions)


async def _dispatch_messages(db: AsyncSession) -> int:
    """Each message commits on its own, so one that fails neither blocks the queue nor resends the others."""
    ids = (
        await db.execute(
            select(Message.id)
            .where(Message.delivery_state == "queued")
            .order_by(Message.created_at.asc())
            .limit(50)
        )
    ).scalars().all()
    sent = 0
    for message_id in ids:
        try:
            msg = (
                await db.execute(
                    select(Message)
                    .where(Message.id == message_id, Message.delivery_state == "queued")
                    .with_for_update(skip_locked=True)
                )
            ).scalar_one_or_none()
            if msg is not None and await dispatch_message(db, msg) in DISPATCHED_STATES:
                sent += 1
            await db.commit()
        except Exception:
            await db.rollback()
            logger.exception("Outbox message %s could not be dispatched", message_id)
    return sent


async def run_sweep_iteration() -> dict[str, int]:
    """Execute one idempotent sweep. Every section commits by itself: a fault in one never undoes another."""
    result = {"alerts_raised": 0, "holds_expired": 0, "sessions_revoked": 0, "messages_dispatched": 0}
    if not await try_acquire_redis_lock("obrs:worker:sweep_lock", WORKER_INSTANCE_ID, ttl_seconds=25):
        return result

    now = utc_now()
    async with AsyncSessionLocal() as db:
        # Alerts run first: the sweep below would otherwise clear the very backlog they report
        for key, step in (
            ("alerts_raised", lambda: _raise_operational_alerts(db, now)),
            ("holds_expired", lambda: _expire_holds(db, now)),
            ("sessions_revoked", lambda: _revoke_sessions(db, now)),
            ("messages_dispatched", lambda: _dispatch_messages(db)),
        ):
            try:
                result[key] = await step()
                await db.commit()
            except Exception:
                await db.rollback()
                logger.exception("Worker step %s failed", key)
    return result


async def worker_forever(interval_seconds: int = 20) -> None:
    try:
        while True:
            try:
                await run_sweep_iteration()
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Worker sweep failed")
            await asyncio.sleep(interval_seconds)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(worker_forever())
