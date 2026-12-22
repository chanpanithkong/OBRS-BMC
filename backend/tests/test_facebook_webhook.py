"""Tests for Facebook Messenger Webhook verification, auto-reply, Care escalation, and Graph Send API."""

import hashlib
import hmac
import json
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models import Notification
from tests.conftest import hdr, login


def _sign_fb(raw: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()


@pytest.mark.asyncio
async def test_facebook_webhook_verification_handshake(client, monkeypatch):
    monkeypatch.setattr(settings, "FACEBOOK_VERIFY_TOKEN", "obrs-meta-verify-2026")

    ok = await client.get(
        "/api/v1/webhooks/facebook",
        params={"hub.mode": "subscribe", "hub.verify_token": "obrs-meta-verify-2026", "hub.challenge": "987654321"},
    )
    assert ok.status_code == 200
    assert ok.text == "987654321"

    bad = await client.get(
        "/api/v1/webhooks/facebook",
        params={"hub.mode": "subscribe", "hub.verify_token": "wrong-token", "hub.challenge": "987654321"},
    )
    assert bad.status_code == 403


@pytest.mark.asyncio
async def test_facebook_webhook_signature_autoreply_dedup_and_care_escalation(client, monkeypatch):
    monkeypatch.setattr(settings, "FACEBOOK_APP_SECRET", "meta-app-secret-test")
    monkeypatch.setattr(settings, "FACEBOOK_VERIFY_TOKEN", "obrs-meta-verify-2026")
    monkeypatch.setattr(settings, "FACEBOOK_PAGE_ACCESS_TOKEN", "EAAG-TEST-PAGE-TOKEN")

    payload = {
        "object": "page",
        "entry": [
            {
                "id": "PAGE_1",
                "messaging": [
                    {
                        "sender": {"id": "PSID_1001"},
                        "message": {"mid": "m_route_001", "text": "Phnom Penh to Siem Reap fare?"},
                    },
                    {
                        "sender": {"id": "PSID_1002"},
                        "message": {"mid": "m_help_001", "text": "I need support from an agent"},
                    },
                ],
            }
        ],
    }
    raw = json.dumps(payload).encode("utf-8")

    # Missing or invalid HMAC signature must be rejected
    bad_sig = await client.post(
        "/api/v1/webhooks/facebook",
        content=raw,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": "sha256=deadbeef"},
    )
    assert bad_sig.status_code == 403

    graph_calls: list[dict] = []

    class _FakeGraphResp:
        status_code = 200
        is_success = True
        headers = {"content-type": "application/json"}

        def json(self):
            return {"recipient_id": "PSID_1001", "message_id": "mid.reply.1"}

    real_post = httpx.AsyncClient.post

    async def _fake_post(self, url, *args, **kwargs):
        if str(url).startswith("https://graph.facebook.com/"):
            graph_calls.append({"url": str(url), "params": kwargs.get("params"), "json": kwargs.get("json")})
            return _FakeGraphResp()
        return await real_post(self, url, *args, **kwargs)

    sig = _sign_fb(raw, "meta-app-secret-test")
    with patch("httpx.AsyncClient.post", new=_fake_post):
        res = await client.post(
            "/api/v1/webhooks/facebook",
            content=raw,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["processed"] == 2
        assert body["results"][0]["intent"] == "ROUTE_INQUIRY"
        assert body["results"][0]["mode"] == "facebook_live"
        assert body["results"][1]["intent"] == "SUPPORT_ESCALATION"
        assert body["results"][1]["escalated"] is True
        assert len(graph_calls) == 2
        assert graph_calls[0]["json"]["recipient"]["id"] == "PSID_1001"

        # Replaying the exact same webhook must deduplicate by mid (0 new messages)
        replay = await client.post(
            "/api/v1/webhooks/facebook",
            content=raw,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
        )
        assert replay.status_code == 200
        assert replay.json()["processed"] == 0
        assert len(graph_calls) == 2

    # Verify CARE notification was raised for PSID_1002
    async with AsyncSessionLocal() as db:
        notes = (
            await db.execute(select(Notification).where(Notification.title == "Facebook Messenger support request"))
        ).scalars().all()
        assert len(notes) >= 1


@pytest.mark.asyncio
async def test_facebook_settings_and_admin_test_endpoint(client):
    auth = await login(client, "admin@pp01.obrs.kh")
    headers = hdr(auth)

    cfg = await client.get("/api/v1/settings/facebook", headers=headers)
    assert cfg.status_code == 200
    assert cfg.json()["webhook_path"] == "/api/v1/webhooks/facebook"

    t_res = await client.post(
        "/api/v1/settings/facebook/test",
        headers=headers,
        json={"message": "my trips"},
    )
    assert t_res.status_code == 200
    t_body = t_res.json()
    assert t_body["intent"] == "BOOKING_LOOKUP"
    assert t_body["delivered"] is True
    assert "/my-trips" in t_body["reply_text"]

    health = await client.get("/api/v1/system/health", headers=headers)
    assert health.status_code == 200
    assert "facebook_messenger" in health.json()["integrations"]["GATEWAYS"]
