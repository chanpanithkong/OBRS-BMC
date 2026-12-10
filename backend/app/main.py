"""FastAPI Application Entrypoint, Lifespan Seeder & Background Expiry Sweeper for ICT BMC OBRS v1.0."""

import asyncio
from collections import deque
from contextlib import asynccontextmanager
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select, text

from app.api.v1 import (
    auth_iam,
    changes_boarding_ops,
    finance_audit_system,
    network_schedule_fares,
    resource_factory,
    sales_payments_tickets,
)
from app.core.config import settings
from app.core.database import AsyncSessionLocal, Base, engine
from app.core.exceptions import ApiException
from app.core.security import utc_now
from app.models import Hold, Session
from app.services.domain_service import release_or_expire_hold
from app.services.seed import seed_database

_RATE_BUCKETS: dict[str, deque[float]] = {}
_RATE_LIMITED_PREFIXES = (
    "/api/v1/auth/login",
    "/api/v1/bookings/retrieve",
    "/api/v1/trips/search",
    "/api/v1/scans",
)


async def _background_expiry_loop() -> None:
    """NFR-35 & SEC-10: Periodic hold-expiry and expired-session housekeeping worker."""
    while True:
        try:
            await asyncio.sleep(30)
            now = utc_now()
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

                if expired_holds or expired_sessions:
                    await db.commit()
        except asyncio.CancelledError:
            break
        except Exception:
            await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    if settings.AUTO_SEED:
        async with AsyncSessionLocal() as db:
            await seed_database(db)
    sweep_task = asyncio.create_task(_background_expiry_loop())
    try:
        yield
    finally:
        sweep_task.cancel()
        await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Correlation-ID", "X-Request-ID"],
)


@app.middleware("http")
async def correlation_security_and_rate_limit_middleware(request: Request, call_next):
    """NFR-43 & SEC-27: Inject X-Correlation-ID, OWASP headers, and sliding-window rate limits."""
    corr_id = (
        request.headers.get("x-correlation-id")
        or request.headers.get("x-request-id")
        or str(uuid.uuid4())
    )
    path = request.url.path
    if settings.RATE_LIMIT_PER_MINUTE > 0 and any(path.startswith(p) for p in _RATE_LIMITED_PREFIXES):
        client_ip = request.client.host if request.client else "127.0.0.1"
        op_hint = request.headers.get("x-operator-code") or "GLOBAL"
        bucket_key = f"{client_ip}:{op_hint}:{path}"
        now_ts = time.monotonic()
        window = _RATE_BUCKETS.setdefault(bucket_key, deque())
        while window and (now_ts - window[0]) > 60.0:
            window.popleft()
        if len(window) >= settings.RATE_LIMIT_PER_MINUTE:
            return JSONResponse(
                status_code=429,
                content={
                    "error": {
                        "code": "RATE_LIMITED",
                        "message": "Rate limit exceeded for protected endpoint (SEC-27)",
                        "details": {"limit_per_minute": settings.RATE_LIMIT_PER_MINUTE},
                    },
                    "detail": "Rate limit exceeded",
                },
                headers={
                    "Retry-After": "60",
                    "X-Correlation-ID": corr_id,
                    "X-Request-ID": corr_id,
                },
            )
        window.append(now_ts)

    response = await call_next(request)
    response.headers["X-Correlation-ID"] = corr_id
    response.headers["X-Request-ID"] = corr_id
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


@app.exception_handler(ApiException)
async def api_exception_handler(_request: Request, exc: ApiException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
            "detail": exc.detail,
        },
    )


@app.get("/health/live")
async def health_live() -> dict[str, str]:
    return {"status": "alive", "service": "obrs-backend", "version": settings.APP_VERSION}


@app.get("/health/ready")
async def health_ready() -> dict[str, str]:
    async with AsyncSessionLocal() as db:
        await db.execute(text("SELECT 1"))
    return {
        "status": "ready",
        "database": "connected",
        "ticket_key_id": settings.TICKET_KEY_ID,
    }


# Register static & action domain routers BEFORE parameterized /{slug}/{id} CRUD routes
app.include_router(auth_iam.router, prefix=settings.API_V1_STR, tags=["M01 IAM & Auth"])
app.include_router(network_schedule_fares.router, prefix=settings.API_V1_STR, tags=["M02-M06 Network, Schedule, Fares & Holds"])
app.include_router(sales_payments_tickets.router, prefix=settings.API_V1_STR, tags=["M08-M10 Bookings, Payments & Tickets"])
app.include_router(changes_boarding_ops.router, prefix=settings.API_V1_STR, tags=["M11-M13 Changes, Boarding & Ops"])
app.include_router(finance_audit_system.router, prefix=settings.API_V1_STR, tags=["M14-M15 Finance, Audit, Reports & System"])
app.include_router(resource_factory.build_srs_resource_router(), prefix=settings.API_V1_STR, tags=["SRS 60 Resources"])
