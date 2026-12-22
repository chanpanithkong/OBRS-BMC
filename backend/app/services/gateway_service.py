"""Production Gateway & Coordination Adapters (SRS Section 21 INT-01..INT-02 & Appendix A Redis)."""

import asyncio
from email.message import EmailMessage
import hmac
import hashlib
import json
import smtplib
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.config import settings
from app.core.exceptions import ApiException


def _parse_redis_url(url: str) -> tuple[str, int, str | None]:
    parsed = urlparse(url)
    host = parsed.hostname or "localhost"
    port = parsed.port or 6379
    password = parsed.password
    return host, port, password


async def _resp_command(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, *args: str) -> str:
    parts = [f"*{len(args)}\r\n".encode("utf-8")]
    for a in args:
        b = str(a).encode("utf-8")
        parts.append(f"${len(b)}\r\n".encode("utf-8") + b + b"\r\n")
    writer.write(b"".join(parts))
    await writer.drain()
    line = await asyncio.wait_for(reader.readline(), timeout=2.0)
    if not line:
        return ""
    prefix = line[:1]
    payload = line[1:].decode("utf-8", errors="replace").strip()
    if prefix == b"$":
        length = int(payload)
        if length < 0:
            return ""
        data = await asyncio.wait_for(reader.readexactly(length + 2), timeout=2.0)
        return data[:-2].decode("utf-8", errors="replace")
    return payload


async def check_redis_health() -> dict[str, Any]:
    """Appendix A: Probe Redis job-coordination and rate-limit store if REDIS_URL is configured."""
    if not settings.REDIS_URL.strip():
        return {"status": "in_memory_fallback", "configured": False}
    host, port, password = _parse_redis_url(settings.REDIS_URL.strip())
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=2.0)
        try:
            if password:
                await _resp_command(reader, writer, "AUTH", password)
            pong = await _resp_command(reader, writer, "PING")
            return {
                "status": "healthy" if pong.upper() == "PONG" else "degraded",
                "configured": True,
                "endpoint": f"{host}:{port}",
            }
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
    except Exception as exc:
        return {
            "status": "fallback_in_memory",
            "configured": True,
            "endpoint": f"{host}:{port}",
            "detail": str(exc),
        }


async def try_acquire_redis_lock(lock_key: str, owner_id: str, ttl_seconds: int = 25) -> bool:
    """Acquire short-lived distributed worker lock via Redis SET NX EX; returns True if unconfigured."""
    if not settings.REDIS_URL.strip():
        return True
    host, port, password = _parse_redis_url(settings.REDIS_URL.strip())
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=2.0)
        try:
            if password:
                await _resp_command(reader, writer, "AUTH", password)
            res = await _resp_command(reader, writer, "SET", lock_key, owner_id, "NX", "EX", str(ttl_seconds))
            return res.upper() == "OK"
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
    except Exception:
        # Appendix A readiness requirement: cache loss must never halt inventory/hold expiry safety
        return True


def _send_smtp_sync(recipient: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = settings.SMTP_FROM
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=8) as server:
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)


async def deliver_outbound_message(
    channel: str,
    recipient: str,
    subject: str,
    body: str,
) -> dict[str, Any]:
    """INT-02: Deliver Email via SMTP or SMS via HTTP webhook when configured; fall back to local outbox."""
    ch = channel.strip().lower()
    if ch == "email" and settings.SMTP_HOST.strip() and "@" in recipient:
        try:
            await asyncio.to_thread(_send_smtp_sync, recipient, subject, body)
            return {"mode": "smtp_live", "delivered": True}
        except Exception as exc:
            return {"mode": "smtp_fallback_outbox", "delivered": False, "error": str(exc)}

    if ch == "sms" and settings.SMS_WEBHOOK_URL.strip():
        headers = {"Content-Type": "application/json"}
        if settings.SMS_API_KEY.strip():
            headers["Authorization"] = f"Bearer {settings.SMS_API_KEY.strip()}"
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                resp = await client.post(
                    settings.SMS_WEBHOOK_URL.strip(),
                    headers=headers,
                    json={"to": recipient, "text": body, "subject": subject},
                )
                return {"mode": "sms_webhook_live", "delivered": resp.is_success, "http_status": resp.status_code}
        except Exception as exc:
            return {"mode": "sms_fallback_outbox", "delivered": False, "error": str(exc)}

    if ch == "telegram":
        return await send_telegram_message(
            text=body,
            chat_id=recipient.strip() or settings.TELEGRAM_CHAT_ID.strip(),
            thread_id=settings.TELEGRAM_THREAD_ID.strip() or None,
        )

    if ch == "messenger":
        return await send_facebook_messenger_message(
            recipient_psid=recipient.strip(),
            text=body,
        )

    if ch == "push":
        return await send_fcm_push(
            device_token=recipient.strip(),
            title=subject or "ICT BMC Express",
            body=body,
        )

    # Without a gateway nothing leaves the system. That is fine for a demo, but production must see a failure.
    if settings.ENVIRONMENT == "production":
        return {"mode": "not_configured", "delivered": False, "error": f"No {ch} gateway is configured"}
    return {"mode": "simulated_outbox", "delivered": True}


async def send_telegram_message(
    text: str,
    chat_id: str | None = None,
    thread_id: str | None = None,
    bot_token: str | None = None,
) -> dict[str, Any]:
    """Send an HTML-formatted operational activity or alert message to a Telegram group via Bot API."""
    token = (bot_token if bot_token is not None else settings.TELEGRAM_BOT_TOKEN).strip()
    target_chat = (chat_id if chat_id is not None else settings.TELEGRAM_CHAT_ID).strip()
    target_thread = (thread_id if thread_id is not None else settings.TELEGRAM_THREAD_ID).strip()

    if token and target_chat:
        payload: dict[str, Any] = {
            "chat_id": target_chat,
            "text": text[:4096],
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if target_thread:
            try:
                payload["message_thread_id"] = int(target_thread)
            except ValueError:
                pass
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                resp = await client.post(
                    f"https://api.telegram.org/bot{token}/sendMessage",
                    json=payload,
                )
                data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
                ok = bool(resp.is_success and data.get("ok", True))
                result: dict[str, Any] = {
                    "mode": "telegram_live",
                    "delivered": ok,
                    "http_status": resp.status_code,
                }
                if not ok:
                    result["error"] = data.get("description") or f"Telegram API HTTP {resp.status_code}"
                return result
        except Exception as exc:
            return {"mode": "telegram_fallback_outbox", "delivered": False, "error": str(exc)}

    if settings.ENVIRONMENT == "production":
        return {"mode": "not_configured", "delivered": False, "error": "Telegram bot token or chat ID is not configured"}
    return {"mode": "simulated_outbox", "delivered": True}


async def send_facebook_messenger_message(
    recipient_psid: str,
    text: str,
    page_access_token: str | None = None,
) -> dict[str, Any]:
    """Send a reply or notification to a Facebook Messenger user (PSID) via Meta Graph Send API."""
    token = (page_access_token if page_access_token is not None else settings.FACEBOOK_PAGE_ACCESS_TOKEN).strip()
    psid = recipient_psid.strip()

    if token and psid and not psid.startswith("fb:simulated"):
        version = settings.FACEBOOK_GRAPH_VERSION.strip() or "v21.0"
        url = f"https://graph.facebook.com/{version}/me/messages"
        payload = {
            "messaging_type": "RESPONSE",
            "recipient": {"id": psid},
            "message": {"text": text[:2000]},
        }
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                resp = await client.post(
                    url,
                    params={"access_token": token},
                    json=payload,
                )
                data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
                ok = bool(resp.is_success and "error" not in data)
                result: dict[str, Any] = {
                    "mode": "facebook_live",
                    "delivered": ok,
                    "http_status": resp.status_code,
                }
                if not ok:
                    err_obj = data.get("error") if isinstance(data.get("error"), dict) else {}
                    result["error"] = err_obj.get("message") or f"Facebook Graph API HTTP {resp.status_code}"
                return result
        except Exception as exc:
            return {"mode": "facebook_fallback_outbox", "delivered": False, "error": str(exc)}

    if settings.ENVIRONMENT == "production":
        return {
            "mode": "not_configured",
            "delivered": False,
            "error": "Facebook Page Access Token or recipient PSID is not configured",
        }
    return {"mode": "simulated_outbox", "delivered": True}


async def initiate_hosted_psp_session(
    intent_id: str,
    booking_id: str,
    amount: str,
    currency: str,
) -> dict[str, Any]:
    """INT-01: Create hosted checkout session with external PSP adapter if PSP_GATEWAY_URL is configured."""
    payload = {
        "merchant": settings.PSP_MERCHANT,
        "intent_id": intent_id,
        "booking_id": booking_id,
        "amount": amount,
        "currency": currency,
        # Where the provider sends the passenger's browser back to; the result itself only ever comes by webhook
        "return_url": f"{settings.PUBLIC_WEB_URL.rstrip('/')}/checkout/return?intent_id={intent_id}",
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    sig = hmac.new(settings.WEBHOOK_KEY.encode("utf-8"), raw, hashlib.sha256).hexdigest()

    if settings.PSP_GATEWAY_URL.strip():
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                resp = await client.post(
                    settings.PSP_GATEWAY_URL.strip(),
                    content=raw,
                    headers={"Content-Type": "application/json", "X-OBRS-Signature": sig},
                )
                if resp.is_success:
                    data = resp.json()
                    return {
                        "mode": "external_psp",
                        "checkout_url": data.get("checkout_url") or f"/checkout/pay?intent_id={intent_id}",
                        "signature": sig,
                    }
        except Exception:
            pass
        # A configured gateway that does not answer is an outage; never fall back to the sandbox page
        raise ApiException(502, "PSP_UNAVAILABLE", "The payment provider is not responding; try again shortly")

    return {
        "mode": "hosted_sandbox",
        "checkout_url": f"/checkout/pay?intent_id={intent_id}",
        "signature": sig,
        "khqr_payload": build_khqr_emv_payload(
            merchant_name=settings.PSP_MERCHANT,
            amount=amount,
            currency=currency,
            reference=booking_id[:20],
        ),
    }


def _tlv(tag: str, value: str) -> str:
    return f"{tag}{len(value):02d}{value}"


def _crc16_ccitt(data: str) -> str:
    crc = 0xFFFF
    for b in data.encode("utf-8"):
        crc ^= b << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def build_khqr_emv_payload(merchant_name: str, amount: str, currency: str, reference: str) -> str:
    """Build a standards-compliant EMVCo / Bakong KHQR payload string with CRC-16/CCITT checksum."""
    cur_code = "116" if currency.strip().upper() == "KHR" else "840"
    acct_info = _tlv("00", "obrs@ictbmc") + _tlv("01", merchant_name[:25])
    add_data = _tlv("01", reference[:25])
    body = (
        _tlv("00", "01")
        + _tlv("01", "12")
        + _tlv("29", acct_info)
        + _tlv("52", "4131")
        + _tlv("53", cur_code)
        + _tlv("54", f"{float(amount):.2f}")
        + _tlv("58", "KH")
        + _tlv("59", merchant_name[:25])
        + _tlv("60", "Phnom Penh")
        + _tlv("62", add_data)
        + "6304"
    )
    return body + _crc16_ccitt(body)


async def send_fcm_push(
    device_token: str,
    title: str,
    body: str,
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Send a mobile push notification via Firebase Cloud Messaging when FCM_SERVER_KEY is configured."""
    key = settings.FCM_SERVER_KEY.strip()
    token = device_token.strip()
    if key and token and not token.startswith("sim:"):
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                resp = await client.post(
                    "https://fcm.googleapis.com/fcm/send",
                    headers={"Authorization": f"key={key}", "Content-Type": "application/json"},
                    json={
                        "to": token,
                        "notification": {"title": title[:120], "body": body[:300]},
                        "data": data or {},
                    },
                )
                return {"mode": "fcm_live", "delivered": resp.is_success, "http_status": resp.status_code}
        except Exception as exc:
            return {"mode": "fcm_fallback_outbox", "delivered": False, "error": str(exc)}

    if settings.ENVIRONMENT == "production":
        return {"mode": "not_configured", "delivered": False, "error": "FCM_SERVER_KEY is not configured"}
    return {"mode": "simulated_outbox", "delivered": True}


def check_gateways_health() -> dict[str, Any]:
    """INT-01 / INT-02 / FR-083: Report configured vs simulated mode for PSP, SMTP, and SMS gateways."""
    return {
        "psp": {
            "mode": "external_psp" if settings.PSP_GATEWAY_URL.strip() else "hosted_sandbox",
            "configured": bool(settings.PSP_GATEWAY_URL.strip()),
            "merchant": settings.PSP_MERCHANT,
        },
        "email_smtp": {
            "mode": "smtp_live" if settings.SMTP_HOST.strip() else "simulated_outbox",
            "configured": bool(settings.SMTP_HOST.strip()),
            "host": settings.SMTP_HOST.strip() or None,
        },
        "sms_webhook": {
            "mode": "sms_webhook_live" if settings.SMS_WEBHOOK_URL.strip() else "simulated_outbox",
            "configured": bool(settings.SMS_WEBHOOK_URL.strip()),
            "endpoint": settings.SMS_WEBHOOK_URL.strip() or None,
        },
        "telegram_bot": {
            "mode": (
                "telegram_live"
                if settings.TELEGRAM_BOT_TOKEN.strip() and settings.TELEGRAM_CHAT_ID.strip()
                else "simulated_outbox"
            ),
            "configured": bool(settings.TELEGRAM_BOT_TOKEN.strip() and settings.TELEGRAM_CHAT_ID.strip()),
            "chat_id": settings.TELEGRAM_CHAT_ID.strip() or None,
            "thread_id": settings.TELEGRAM_THREAD_ID.strip() or None,
        },
        "facebook_messenger": {
            "mode": (
                "facebook_live"
                if settings.FACEBOOK_APP_SECRET.strip()
                and settings.FACEBOOK_VERIFY_TOKEN.strip()
                and settings.FACEBOOK_PAGE_ACCESS_TOKEN.strip()
                else "simulated_outbox"
            ),
            "configured": bool(
                settings.FACEBOOK_APP_SECRET.strip()
                and settings.FACEBOOK_VERIFY_TOKEN.strip()
                and settings.FACEBOOK_PAGE_ACCESS_TOKEN.strip()
            ),
            "graph_version": settings.FACEBOOK_GRAPH_VERSION.strip() or "v21.0",
        },
        "fcm_push": {
            "mode": "fcm_live" if settings.FCM_SERVER_KEY.strip() else "simulated_outbox",
            "configured": bool(settings.FCM_SERVER_KEY.strip()),
            "project_id": settings.FCM_PROJECT_ID.strip() or None,
        },
    }
