"""Private MinIO / S3 & Local Artifact Storage Service with Magic-Byte Validation & 15-min AWS SigV4 Presigned URLs."""

from datetime import datetime, timezone
import hashlib
import hmac
from pathlib import Path
from urllib.parse import quote, urlparse

import httpx

from app.core.config import settings
from app.core.exceptions import bad_request
from app.core.security import sha256_hex

ALLOWED_CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
}


def _matches_magic_bytes(ext: str, data: bytes) -> bool:
    """Validate binary file signature headers (SEC-19, SEC-29, SEC-004)."""
    ext = ext.lower()
    if ext in (".jpg", ".jpeg"):
        return len(data) >= 3 and data[:3] == b"\xff\xd8\xff"
    if ext == ".png":
        return len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n"
    if ext == ".webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if ext == ".pdf":
        return len(data) >= 5 and data[:5] == b"%PDF-"
    return False


def validate_upload_file(filename: str, data: bytes, max_bytes: int = 10 * 1024 * 1024) -> tuple[str, str]:
    if not data:
        raise bad_request("ERR_EMPTY_FILE", "Uploaded file is empty")
    if len(data) > max_bytes:
        raise bad_request("ERR_FILE_TOO_LARGE", f"Uploaded file exceeds {max_bytes} bytes limit")
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_CONTENT_TYPES:
        raise bad_request(
            "ERR_UNSUPPORTED_EXTENSION",
            f"Unsupported file extension '{ext}'. Allowed: .jpg, .jpeg, .png, .webp, .pdf",
        )
    if not _matches_magic_bytes(ext, data):
        raise bad_request(
            "ERR_INVALID_FILE_SIGNATURE",
            f"Binary header does not match declared '{ext}' signature",
        )
    return ext, ALLOWED_CONTENT_TYPES[ext]


def _sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _get_signing_key(secret_key: str, date_stamp: str, region: str, service: str = "s3") -> bytes:
    k_date = _sign(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _sign(k_date, region)
    k_service = _sign(k_region, service)
    return _sign(k_service, "aws4_request")


def generate_presigned_s3_url(
    object_key: str,
    expires_seconds: int = 900,
    endpoint_override: str | None = None,
) -> str:
    """SEC-19: Issue short-lived 15-minute (900s) AWS SigV4 presigned URL."""
    base_url = endpoint_override or settings.MINIO_PUBLIC_ENDPOINT
    parsed = urlparse(base_url)
    host = parsed.netloc
    scheme = parsed.scheme or "http"

    now = datetime.now(timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")
    region = settings.MINIO_REGION
    bucket = settings.MINIO_BUCKET

    clean_key = object_key.lstrip("/")
    canonical_uri = f"/{quote(bucket, safe='')}/{quote(clean_key, safe='/~')}"
    credential_scope = f"{date_stamp}/{region}/s3/aws4_request"
    credential = f"{settings.MINIO_ACCESS_KEY}/{credential_scope}"

    query_params = [
        ("X-Amz-Algorithm", "AWS4-HMAC-SHA256"),
        ("X-Amz-Credential", credential),
        ("X-Amz-Date", amz_date),
        ("X-Amz-Expires", str(expires_seconds)),
        ("X-Amz-SignedHeaders", "host"),
    ]
    query_params.sort(key=lambda x: x[0])
    canonical_querystring = "&".join(
        f"{quote(k, safe='')}={quote(v, safe='')}" for k, v in query_params
    )
    canonical_headers = f"host:{host}\n"
    canonical_request = "\n".join(
        [
            "GET",
            canonical_uri,
            canonical_querystring,
            canonical_headers,
            "host",
            "UNSIGNED-PAYLOAD",
        ]
    )
    string_to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            credential_scope,
            sha256_hex(canonical_request),
        ]
    )
    signing_key = _get_signing_key(settings.MINIO_SECRET_KEY, date_stamp, region, "s3")
    signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{scheme}://{host}{canonical_uri}?{canonical_querystring}&X-Amz-Signature={signature}"


def _local_path(object_key: str) -> Path:
    root = Path(settings.LOCAL_STORAGE_DIR)
    target = root / object_key.lstrip("/")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


async def put_private_object(object_key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
    """Persist artifact locally AND sync to MinIO when reachable."""
    digest = sha256_hex(data)
    local_file = _local_path(object_key)
    local_file.write_bytes(data)

    # Best-effort SigV4 PUT to MinIO
    try:
        await _s3_put(object_key, data, content_type)
    except Exception:
        pass
    return digest


async def get_private_object(object_key: str) -> bytes | None:
    local_file = _local_path(object_key)
    if local_file.exists():
        return local_file.read_bytes()
    try:
        url = generate_presigned_s3_url(object_key, expires_seconds=300, endpoint_override=settings.MINIO_ENDPOINT)
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                local_file.write_bytes(resp.content)
                return resp.content
    except Exception:
        pass
    return None


async def _s3_put(object_key: str, data: bytes, content_type: str) -> None:
    parsed = urlparse(settings.MINIO_ENDPOINT)
    host = parsed.netloc
    scheme = parsed.scheme or "http"
    now = datetime.now(timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")
    region = settings.MINIO_REGION
    bucket = settings.MINIO_BUCKET
    payload_hash = sha256_hex(data)

    async with httpx.AsyncClient(timeout=2.5) as client:
        # Ensure bucket exists first
        await _s3_ensure_bucket(client, scheme, host, bucket, region, date_stamp, amz_date)
        clean_key = object_key.lstrip("/")
        canonical_uri = f"/{quote(bucket, safe='')}/{quote(clean_key, safe='/~')}"
        credential_scope = f"{date_stamp}/{region}/s3/aws4_request"
        canonical_headers = (
            f"content-type:{content_type}\n"
            f"host:{host}\n"
            f"x-amz-content-sha256:{payload_hash}\n"
            f"x-amz-date:{amz_date}\n"
        )
        signed_headers = "content-type;host;x-amz-content-sha256;x-amz-date"
        canonical_request = "\n".join(
            ["PUT", canonical_uri, "", canonical_headers, signed_headers, payload_hash]
        )
        string_to_sign = "\n".join(
            ["AWS4-HMAC-SHA256", amz_date, credential_scope, sha256_hex(canonical_request)]
        )
        signing_key = _get_signing_key(settings.MINIO_SECRET_KEY, date_stamp, region, "s3")
        signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
        auth_header = (
            f"AWS4-HMAC-SHA256 Credential={settings.MINIO_ACCESS_KEY}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        await client.put(
            f"{scheme}://{host}{canonical_uri}",
            content=data,
            headers={
                "Content-Type": content_type,
                "x-amz-content-sha256": payload_hash,
                "x-amz-date": amz_date,
                "Authorization": auth_header,
            },
        )


async def _s3_ensure_bucket(
    client: httpx.AsyncClient,
    scheme: str,
    host: str,
    bucket: str,
    region: str,
    date_stamp: str,
    amz_date: str,
) -> None:
    empty_hash = sha256_hex(b"")
    canonical_uri = f"/{quote(bucket, safe='')}"
    credential_scope = f"{date_stamp}/{region}/s3/aws4_request"
    canonical_headers = f"host:{host}\nx-amz-content-sha256:{empty_hash}\nx-amz-date:{amz_date}\n"
    signed_headers = "host;x-amz-content-sha256;x-amz-date"
    canonical_request = "\n".join(["PUT", canonical_uri, "", canonical_headers, signed_headers, empty_hash])
    string_to_sign = "\n".join(
        ["AWS4-HMAC-SHA256", amz_date, credential_scope, sha256_hex(canonical_request)]
    )
    signing_key = _get_signing_key(settings.MINIO_SECRET_KEY, date_stamp, region, "s3")
    signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    auth_header = (
        f"AWS4-HMAC-SHA256 Credential={settings.MINIO_ACCESS_KEY}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )
    await client.put(
        f"{scheme}://{host}{canonical_uri}",
        headers={
            "x-amz-content-sha256": empty_hash,
            "x-amz-date": amz_date,
            "Authorization": auth_header,
        },
    )


async def check_minio_health() -> dict[str, str]:
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            resp = await client.get(f"{settings.MINIO_ENDPOINT}/minio/health/live")
            if resp.status_code == 200:
                return {"status": "healthy", "endpoint": settings.MINIO_ENDPOINT, "bucket": settings.MINIO_BUCKET}
    except Exception:
        pass
    return {"status": "local_fallback", "endpoint": settings.LOCAL_STORAGE_DIR, "bucket": settings.MINIO_BUCKET}
