"""Tests for Self-Service Full Backup Manager, EMVCo KHQR payload, and Mobile Push Token registration."""

import pytest

from app.core.config import settings
from app.services.gateway_service import build_khqr_emv_payload
from tests.conftest import hdr, login


@pytest.mark.asyncio
async def test_self_service_full_backup_manager_requires_mfa_and_downloads(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "PG_BACKUP_DIR", str(tmp_path))

    # Without MFA -> rejected
    auth_no_mfa = await login(client, "admin@pp01.obrs.kh", with_mfa=False)
    denied = await client.post("/api/v1/system/backups/run", headers=hdr(auth_no_mfa), json={})
    assert denied.status_code == 403

    # With MFA -> creates archive, lists it, downloads it, and blocks path traversal
    auth_mfa = await login(client, "admin@pp01.obrs.kh", with_mfa=True)
    headers = hdr(auth_mfa)

    run_res = await client.post("/api/v1/system/backups/run", headers=headers, json={})
    assert run_res.status_code == 200
    fname = run_res.json()["filename"]
    assert fname.endswith(".dump.gz")

    lst = await client.get("/api/v1/system/backups", headers=headers)
    assert lst.status_code == 200
    assert any(i["filename"] == fname for i in lst.json()["items"])

    dl = await client.get(f"/api/v1/system/backups/{fname}/download", headers=headers)
    assert dl.status_code == 200
    assert len(dl.content) > 10

    trav = await client.get("/api/v1/system/backups/..secret.dump.gz/download", headers=headers)
    assert trav.status_code == 422


def test_khqr_emv_payload_format_and_crc():
    payload = build_khqr_emv_payload("MERCHANT_ICT_BMC_KH", "12.50", "USD", "BKG-2026-0001")
    assert payload.startswith("000201010212")
    assert "5303840" in payload  # ISO 4217 USD
    assert "540512.50" in payload
    assert "5802KH" in payload
    assert "6304" in payload
    # Last 4 chars are uppercase hex CRC-16
    crc = payload[-4:]
    int(crc, 16)


@pytest.mark.asyncio
async def test_mobile_push_token_register_and_unregister(client):
    pax_auth = await login(client, "passenger@pp01.obrs.kh")
    headers = hdr(pax_auth)

    reg = await client.post(
        "/api/v1/devices/push-token",
        headers=headers,
        json={"enabled": True, "platform": "android", "token": "fcm-demo-token-123"},
    )
    assert reg.status_code == 200
    assert reg.json()["enabled"] is True
    assert reg.json()["registered"] is True

    unreg = await client.delete("/api/v1/devices/push-token", headers=headers)
    assert unreg.status_code == 200
    assert unreg.json()["enabled"] is False
