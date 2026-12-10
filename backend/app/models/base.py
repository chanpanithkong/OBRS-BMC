from datetime import datetime
import uuid
from sqlalchemy import DateTime, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import GUID
from app.core.security import utc_now

# Appendix H: Business Document Status Transitions (exact allowed transitions)
ALLOWED_STATUS_TRANSITIONS: dict[str, dict[str, set[str]]] = {
    "trips": {
        "draft": {"published", "cancelled"},
        "published": {"boarding", "cancelled"},
        "boarding": {"departed", "cancelled"},
        "departed": {"completed"},
        "completed": set(),
        "cancelled": set(),
    },
    "holds": {
        "active": {"consumed", "expired", "released"},
        "consumed": set(),
        "expired": set(),
        "released": set(),
    },
    "bookings": {
        "pending": {"confirmed", "expired"},
        "confirmed": {"completed", "cancelled"},
        "completed": set(),
        "expired": set(),
        "cancelled": set(),
    },
    "payment_intents": {
        "pending": {"captured", "failed", "cancelled"},
        "captured": set(),
        "failed": set(),
        "cancelled": set(),
    },
    "reconciliation_cases": {
        "open": {"investigating", "resolved"},
        "investigating": {"resolved"},
        "resolved": set(),
    },
    "tickets": {
        "issued": {"boarded", "superseded", "void"},
        "boarded": set(),
        "superseded": set(),
        "void": set(),
    },
    "exchanges": {
        "proposed": {"secured", "aborted"},
        "secured": {"committed", "aborted"},
        "committed": set(),
        "aborted": set(),
    },
    "refunds": {
        "requested": {"approved", "rejected"},
        "approved": {"submitted", "paid"},
        "submitted": {"paid", "reconciliation"},
        "reconciliation": {"paid"},
        "paid": set(),
        "rejected": set(),
    },
    "incidents": {
        "open": {"resolved"},
        "resolved": set(),
    },
    "swaps": {
        "draft": {"frozen", "aborted"},
        "frozen": {"committed", "aborted"},
        "committed": set(),
        "aborted": set(),
    },
    "shifts": {
        "open": {"counted", "closed"},
        "counted": {"closed"},
        "closed": set(),
    },
    "imports": {
        "staged": {"validated", "rejected"},
        "validated": {"committed", "rejected"},
        "committed": set(),
        "rejected": set(),
    },
}


class LedgerMixin:
    """Section 10.1 Kind 'ledger': UUID id, tenant_id, created_at, created_by (immutable)."""

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    created_by: Mapped[str] = mapped_column(Text, default="system", nullable=False)


class MasterMixin(LedgerMixin):
    """Section 10.1 Kind 'master': adds updated_at and optimistic concurrency row_version."""

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
    row_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class DocMixin(MasterMixin):
    """Section 10.1 Kind 'doc': adds doc_number and constrained status."""

    doc_number: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    status: Mapped[str] = mapped_column(Text, index=True, nullable=False)
