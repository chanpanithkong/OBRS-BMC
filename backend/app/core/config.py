from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "ICT BMC Online Bus Reservation System (OBRS)"
    APP_VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = "development"

    DATABASE_URL: str = "postgresql+asyncpg://obrs:obrs_secret@localhost:5432/obrs"
    MIGRATION_DATABASE_URL: str = ""
    SYNC_DATABASE_URL: str = ""

    JWT_SECRET_KEY: str = "obrs-ict-bmc-jwt-signing-secret-2026-change-in-prod"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    TICKET_KEY_ID: str = "obrs-ticket-hmac-v1-2026"
    TICKET_SIGNING_SECRET: str = "obrs-ticket-opaque-credential-secret-2026"

    PSP_MERCHANT: str = "MERCHANT_ICT_BMC_KH"
    WEBHOOK_KEY: str = "obrs-psp-webhook-hmac-secret-2026"
    PSP_GATEWAY_URL: str = ""
    PUBLIC_WEB_URL: str = "http://localhost:3000"

    REDIS_URL: str = ""
    WORKER_MODE: str = "embedded"

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "noreply@obrs.kh"
    SMS_WEBHOOK_URL: str = ""
    SMS_API_KEY: str = ""
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""
    TELEGRAM_THREAD_ID: str = ""
    TELEGRAM_EVENTS: str = "bookings,payments,boarding,disruptions,finance,security,alerts"
    FACEBOOK_APP_SECRET: str = ""
    FACEBOOK_VERIFY_TOKEN: str = ""
    FACEBOOK_PAGE_ACCESS_TOKEN: str = ""
    FACEBOOK_GRAPH_VERSION: str = "v21.0"
    FCM_SERVER_KEY: str = ""
    FCM_PROJECT_ID: str = ""

    DEFAULT_TIMEZONE: str = "Asia/Phnom_Penh"
    DEFAULT_LOCALE: str = "en"
    CURRENCIES: str = "USD,KHR"
    DEFAULT_EXCHANGE_RATE_KHR: int = 4000
    HOLD_TTL_SECONDS: int = 600

    MAX_LOGIN_ATTEMPTS: int = 5
    LOCKOUT_MINUTES: int = 15
    RATE_LIMIT_PER_MINUTE: int = 300

    MINIO_ENDPOINT: str = "http://minio:9000"
    MINIO_PUBLIC_ENDPOINT: str = "http://localhost:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin123"
    MINIO_BUCKET: str = "obrs-private-artifacts"
    MINIO_REGION: str = "us-east-1"
    LOCAL_STORAGE_DIR: str = "/tmp/obrs_storage"
    PG_BACKUP_DIR: str = "/backups"

    CORS_ORIGINS: str = (
        "http://localhost:3000,http://localhost:3001,"
        "http://localhost:8080,http://localhost:8081,"
        "http://127.0.0.1:3000,http://127.0.0.1:3001"
    )
    AUTO_SEED: bool = True

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


_DEV_SECRET_FIELDS = ("JWT_SECRET_KEY", "TICKET_SIGNING_SECRET", "WEBHOOK_KEY")


def assert_production_secrets(cfg: Settings) -> None:
    """Refuse to start in production with the development secrets that are published in this repository."""
    if cfg.ENVIRONMENT != "production":
        return
    unchanged = [f for f in _DEV_SECRET_FIELDS if getattr(cfg, f) == Settings.model_fields[f].default]
    if unchanged:
        raise RuntimeError(f"Set production values for: {', '.join(unchanged)}")


@lru_cache
def get_settings() -> Settings:
    cfg = Settings()
    assert_production_secrets(cfg)
    return cfg


settings = get_settings()
