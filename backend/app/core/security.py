import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
import struct
import time
from typing import Any
from urllib.parse import quote

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
import jwt

from app.core.config import settings

_ph = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=2)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(plain_password: str, hashed_password: str | None) -> bool:
    if not hashed_password:
        return False
    try:
        return bool(_ph.verify(hashed_password, plain_password))
    except (VerifyMismatchError, Exception):
        return False


def sha256_hex(raw: str | bytes) -> str:
    data = raw.encode("utf-8") if isinstance(raw, str) else raw
    return hashlib.sha256(data).hexdigest()


def create_access_token(
    claims: dict[str, Any],
    expires_minutes: int | None = None,
) -> tuple[str, datetime]:
    now = utc_now()
    exp = now + timedelta(minutes=expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        **claims,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "typ": "access",
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, exp


def create_refresh_token(
    session_id: str,
    family_id: str,
    tenant_id: str,
    expires_days: int | None = None,
) -> tuple[str, str, datetime]:
    now = utc_now()
    exp = now + timedelta(days=expires_days or settings.REFRESH_TOKEN_EXPIRE_DAYS)
    nonce = secrets.token_urlsafe(24)
    payload = {
        "sid": session_id,
        "fam": family_id,
        "tid": tenant_id,
        "jti": nonce,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "typ": "refresh",
    }
    raw = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return raw, sha256_hex(raw), exp


def decode_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise ValueError("Invalid or expired token") from exc


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def get_totp_provisioning_uri(secret: str, email: str) -> str:
    issuer = quote("ICT BMC OBRS")
    label = quote(f"ICT BMC OBRS:{email}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={issuer}&algorithm=SHA1&digits=6&period=30"


def compute_totp_code(secret: str, for_time: int | None = None, step_offset: int = 0) -> str:
    """RFC 6238 TOTP 6-digit generator."""
    padded = secret.strip().upper().replace(" ", "")
    rem = len(padded) % 8
    if rem:
        padded += "=" * (8 - rem)
    key = base64.b32decode(padded, casefold=True)
    ts = int(for_time if for_time is not None else time.time())
    counter = (ts // 30) + step_offset
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code_int:06d}"


def verify_totp_code(secret: str | None, code: str | None) -> bool:
    if not secret or not code:
        return False
    cleaned = code.strip().replace(" ", "")
    if len(cleaned) != 6 or not cleaned.isdigit():
        return False
    now_ts = int(time.time())
    for offset in (-1, 0, 1):
        if hmac.compare_digest(compute_totp_code(secret, now_ts, offset), cleaned):
            return True
    return False


def generate_opaque_ticket_token() -> tuple[str, str]:
    """Generate an opaque verifiable boarding credential with zero embedded PII (FR-079, SEC-17)."""
    raw_random = secrets.token_urlsafe(24)
    mac = hmac.new(
        settings.TICKET_SIGNING_SECRET.encode("utf-8"),
        raw_random.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:16]
    opaque_token = f"OBRS1.{raw_random}.{mac}"
    return opaque_token, sha256_hex(opaque_token)


def verify_webhook_signature(raw_body: bytes, provided_signature: str | None) -> bool:
    if not provided_signature:
        return False
    expected = hmac.new(
        settings.WEBHOOK_KEY.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    # SEC-12: only an HMAC of this exact body is accepted; presenting the shared key itself is not a signature.
    return hmac.compare_digest(expected.encode("ascii"), provided_signature.strip().encode("utf-8"))
