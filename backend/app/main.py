"""FastAPI Application Entrypoint, Lifespan Seeder & Background Expiry Sweeper for ICT BMC OBRS v1.0."""

import asyncio
from contextlib import asynccontextmanager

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
from app.models import Hold
from app.services.domain_service import release_or_expire_hold
from app.services.seed import seed_database


async def _background_expiry_loop() -> None:
    """NFR-35: Periodic hold-expiry housekeeping worker."""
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
                if expired_holds:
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
)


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
