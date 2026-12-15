"""Shared test setup: each test module gets a freshly seeded, isolated SQLite database."""

import hashlib
import hmac
import json
import os
from pathlib import Path
import tempfile

_TMP_DB = Path(tempfile.gettempdir()) / f"obrs_test_{os.getpid()}.sqlite3"
_TMP_STORAGE = Path(tempfile.gettempdir()) / f"obrs_storage_{os.getpid()}"
# Must be set before anything imports the application
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_TMP_DB.as_posix()}"
os.environ["LOCAL_STORAGE_DIR"] = _TMP_STORAGE.as_posix()
os.environ["ENVIRONMENT"] = "test"

import httpx
import pytest_asyncio

from app.core.config import settings
from app.core.database import AsyncSessionLocal, Base, engine
from app.core.security import compute_totp_code
from app.main import app
from app.services.seed import DEMO_TOTP_SECRET, seed_database


@pytest_asyncio.fixture(scope="module")
async def client():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as db:
        await seed_database(db)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac

    await engine.dispose()
    try:
        _TMP_DB.unlink(missing_ok=True)
    except OSError:
        pass


async def login(
    client: httpx.AsyncClient,
    email: str,
    password: str = "Obrs@2026!",
    operator_code: str = "PP01",
    with_mfa: bool = False,
) -> dict:
    body = {"email": email, "password": password, "operator_code": operator_code}
    if with_mfa:
        body["totp_code"] = compute_totp_code(DEMO_TOTP_SECRET)
    resp = await client.post("/api/v1/auth/login", json=body)
    assert resp.status_code == 200, resp.text
    return resp.json()


def hdr(auth: dict, extra: dict | None = None) -> dict[str, str]:
    h = {"Authorization": f"Bearer {auth['access_token']}"}
    if extra:
        h.update(extra)
    return h


async def psp_callback(client: httpx.AsyncClient, payload: dict, headers: dict | None = None) -> httpx.Response:
    """Post a provider event signed the way the provider signs it: HMAC-SHA256 over the exact body."""
    raw = json.dumps(payload).encode("utf-8")
    signature = hmac.new(settings.WEBHOOK_KEY.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    return await client.post(
        "/api/v1/provider-events/ingest",
        content=raw,
        headers={"Content-Type": "application/json", "X-Webhook-Signature": signature, **(headers or {})},
    )
