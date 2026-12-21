"""Tests for Telegram Group Activity & Operational Log integration."""

from unittest.mock import patch
import uuid

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models import Message
from app.services.common import record_audit_event
from tests.conftest import hdr, login


@pytest.mark.asyncio
async def test_telegram_settings_and_test_endpoint(client):
    auth = await login(client, "admin@pp01.obrs.kh")
    headers = hdr(auth)

    res = await client.get("/api/v1/settings/telegram", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert "configured" in body
    assert "bookings" in body["all_events"]
    assert "alerts" in body["all_events"]

    # Simulated test message in dev/test when bot token is not set
    t_res = await client.post(
        "/api/v1/settings/telegram/test",
        headers=headers,
        json={"message": "Ops group smoke test"},
    )
    assert t_res.status_code == 200
    t_body = t_res.json()
    assert t_body["delivered"] is True
    assert t_body["delivery_state"] in ("simulated", "sent")
    assert t_body["message_id"]


@pytest.mark.asyncio
async def test_telegram_live_bot_dispatch_and_health(client, monkeypatch):
    auth = await login(client, "admin@pp01.obrs.kh")
    headers = hdr(auth)

    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "123456:TEST_TOKEN")
    monkeypatch.setattr(settings, "TELEGRAM_CHAT_ID", "-100999888777")
    monkeypatch.setattr(settings, "TELEGRAM_THREAD_ID", "42")

    captured_calls: list[dict] = []

    class _FakeResp:
        status_code = 200
        is_success = True
        headers = {"content-type": "application/json"}

        def json(self):
            return {"ok": True, "result": {"message_id": 777}}

    import httpx

    real_post = httpx.AsyncClient.post

    async def _fake_post(self, url, *args, **kwargs):
        if str(url).startswith("https://api.telegram.org/"):
            captured_calls.append({"url": str(url), "json": kwargs.get("json")})
            return _FakeResp()
        return await real_post(self, url, *args, **kwargs)

    with patch("httpx.AsyncClient.post", new=_fake_post):
        res = await client.post(
            "/api/v1/settings/telegram/test",
            headers=headers,
            json={"message": "Live group check"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["delivered"] is True
        assert data["mode"] == "telegram_live"
        assert data["delivery_state"] == "sent"
        assert len(captured_calls) == 1
        assert captured_calls[0]["url"] == "https://api.telegram.org/bot123456:TEST_TOKEN/sendMessage"
        assert captured_calls[0]["json"]["chat_id"] == "-100999888777"
        assert captured_calls[0]["json"]["message_thread_id"] == 42
        assert "Live group check" in captured_calls[0]["json"]["text"]

    health = await client.get("/api/v1/system/health", headers=headers)
    assert health.status_code == 200
    tg_health = health.json()["integrations"]["GATEWAYS"]["telegram_bot"]
    assert tg_health["configured"] is True
    assert tg_health["mode"] == "telegram_live"


@pytest.mark.asyncio
async def test_audit_event_queues_sanitized_telegram_message(client, monkeypatch):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "123456:TEST_TOKEN")
    monkeypatch.setattr(settings, "TELEGRAM_CHAT_ID", "-100999888777")

    tid = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        await record_audit_event(
            db,
            tenant_id=tid,
            actor_ref="staff:counter@pp01.obrs.kh",
            event_type="BOOKING_CONFIRMED",
            target_ref="booking:PNR999",
            reason_text="Walk-in counter sale",
            metadata={"pnr": "PNR999", "password": "secret-should-not-appear", "total_usd": "15.00"},
        )
        await db.flush()
        rows = (
            await db.execute(select(Message).where(Message.tenant_id == tid, Message.channel == "telegram"))
        ).scalars().all()
        assert len(rows) == 1
        msg = rows[0]
        assert msg.purpose_code == "TELEGRAM_BOOKINGS"
        assert msg.recipient == "-100999888777"
        assert "PNR999" in msg.body_preview
        assert "secret-should-not-appear" not in msg.body_preview
        await db.rollback()
