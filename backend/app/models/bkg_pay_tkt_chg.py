"""M08 Bookings, M09 Payments, M10 Tickets, and M11 Changes models (Tables 10.2.29 - 10.2.44)."""

from datetime import date, datetime
from decimal import Decimal
import uuid
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, Numeric, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, GUID, JSONType
from app.models.base import DocMixin, LedgerMixin, MasterMixin


# --- M08: Reservations and sales channels ---
class Booking(DocMixin, Base):
    __tablename__ = "bookings"
    __table_args__ = (UniqueConstraint("tenant_id", "pnr", name="uq_bookings_tenant_pnr"),)

    origin_service_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    hold_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("holds.id"), index=True, nullable=False)
    quote_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("quotes.id"), index=True, nullable=False)
    # Round trip: the second leg is held and priced on its own, then paid and confirmed with the first under one PNR
    return_hold_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("holds.id"), index=True, nullable=True)
    pnr: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="USD", nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    fee_total: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0.0000"), nullable=False)
    fee_refundable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    channel: Mapped[str] = mapped_column(Text, default="web", nullable=False)  # web | counter | mobile
    account_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("accounts.id"), index=True, nullable=True)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("contacts.id", use_alter=True, name="fk_bookings_contact"), index=True, nullable=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("policies.id"), index=True, nullable=False)
    purchased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)


class BookingItem(MasterMixin, Base):
    __tablename__ = "booking_items"

    booking_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("bookings.id"), index=True, nullable=False)
    traveler_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("travelers.id"), index=True, nullable=False)
    seat_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("seats.id"), index=True, nullable=False)
    from_call_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stop_calls.id"), index=True, nullable=False)
    to_call_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stop_calls.id"), index=True, nullable=False)
    fare: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    trip_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("trips.id"), index=True, nullable=False)
    policy_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("policies.id"), index=True, nullable=False)
    item_state: Mapped[str] = mapped_column(Text, default="active", nullable=False)  # active | cancelled | exchanged


class CounterSale(MasterMixin, Base):
    __tablename__ = "counter_sales"

    booking_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("bookings.id"), index=True, nullable=False)
    shift_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("shifts.id"), index=True, nullable=False)
    agent_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("staff.id"), index=True, nullable=False)
    tender_type: Mapped[str] = mapped_column(Text, default="CASH", nullable=False)


class BookingEvent(LedgerMixin, Base):
    __tablename__ = "booking_events"
    __table_args__ = (UniqueConstraint("booking_id", "operation_key", name="uq_booking_events_op_key"),)

    delivery_state: Mapped[str | None] = mapped_column(Text, index=True, nullable=True)
    booking_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("bookings.id"), index=True, nullable=False)
    event_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    actor_ref: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    operation_key: Mapped[str] = mapped_column(Text, nullable=False)


# --- M09: Payments and reconciliation ---
class PaymentIntent(DocMixin, Base):
    __tablename__ = "payment_intents"
    __table_args__ = (UniqueConstraint("tenant_id", "operation_key", name="uq_payment_intents_op_key"),)

    booking_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("bookings.id"), index=True, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="USD", nullable=False)
    provider_ref: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    operation_key: Mapped[str] = mapped_column(Text, nullable=False)
    tender_code: Mapped[str] = mapped_column(Text, index=True, default="HOSTED_CARD", nullable=False)
    # Set when this attempt pays an exchange fare difference instead of the booking total (FR-091)
    exchange_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("exchanges.id", use_alter=True, name="fk_payment_intents_exchange"), index=True, nullable=True
    )


class ProviderEvent(LedgerMixin, Base):
    __tablename__ = "provider_events"
    __table_args__ = (UniqueConstraint("tenant_id", "provider_event_ref", name="uq_provider_events_ref"),)

    intent_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("payment_intents.id"), index=True, nullable=True
    )
    provider_event_ref: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    payload_digest: Mapped[str] = mapped_column(Text, nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)


class Settlement(LedgerMixin, Base):
    __tablename__ = "settlements"

    intent_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("payment_intents.id"), index=True, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="USD", nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    tender_currency: Mapped[str] = mapped_column(Text, default="USD", nullable=False)
    tender_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    rate_snapshot: Mapped[Decimal] = mapped_column(Numeric(18, 8), default=Decimal("4000.00000000"), nullable=False)


class ReconciliationCase(DocMixin, Base):
    __tablename__ = "reconciliation_cases"

    provider_event_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("provider_events.id"), nullable=True
    )
    settlement_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("settlements.id"), index=True, nullable=True
    )
    reason_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("staff.id"), index=True, nullable=True)
    resolution_code: Mapped[str | None] = mapped_column(Text, index=True, nullable=True)
    evidence_ref: Mapped[str | None] = mapped_column(Text, index=True, nullable=True)
    retention_hold: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# --- M10: Ticket issue and verification ---
class Ticket(DocMixin, Base):
    __tablename__ = "tickets"
    __table_args__ = (
        UniqueConstraint("tenant_id", "serial", "revision", name="uq_tickets_serial_rev"),
        # FR-077: one usable ticket per entitlement
        Index(
            "uq_tickets_issued_per_item",
            "item_id",
            unique=True,
            postgresql_where=text("status = 'issued'"),
            sqlite_where=text("status = 'issued'"),
        ),
    )

    item_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("booking_items.id"), index=True, nullable=False)
    serial: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSONType(), default=dict, nullable=False)


class TicketToken(MasterMixin, Base):
    __tablename__ = "ticket_tokens"

    ticket_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tickets.id"), index=True, nullable=False)
    token_digest: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    opaque_preview: Mapped[str | None] = mapped_column(Text, nullable=True)


class Artifact(MasterMixin, Base):
    __tablename__ = "artifacts"

    ticket_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tickets.id"), index=True, nullable=False)
    locale: Mapped[str] = mapped_column(Text, default="en", nullable=False)
    object_key: Mapped[str] = mapped_column(Text, nullable=False)
    content_digest: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSONType(), default=dict, nullable=False)


class DeliveryAttempt(LedgerMixin, Base):
    __tablename__ = "delivery_attempts"

    ticket_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tickets.id"), index=True, nullable=False)
    channel: Mapped[str] = mapped_column(Text, default="email", nullable=False)
    outcome: Mapped[str] = mapped_column(Text, nullable=False)  # queued | sent | simulated | failed
    provider_ref: Mapped[str | None] = mapped_column(Text, index=True, nullable=True)


# --- M11: Cancellation and exchange ---
class Policy(MasterMixin, Base):
    __tablename__ = "policies"
    __table_args__ = (UniqueConstraint("operator_id", "version", name="uq_policies_op_version"),)

    operator_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("operators.id"), index=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    cutoff_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    penalty: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("2.0000"), nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="USD", nullable=False)


class Cancellation(MasterMixin, Base):
    __tablename__ = "cancellations"

    item_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("booking_items.id"), index=True, nullable=False)
    policy_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("policies.id"), index=True, nullable=False)
    reason_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    penalty: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    state_code: Mapped[str] = mapped_column(Text, default="preview", nullable=False)  # preview | committed


class Exchange(DocMixin, Base):
    __tablename__ = "exchanges"

    old_item_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("booking_items.id"), index=True, nullable=False)
    new_hold_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("holds.id"), index=True, nullable=False)
    fare_delta: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    operation_key: Mapped[str] = mapped_column(Text, nullable=False)
    new_item_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    settlement_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)


class Refund(DocMixin, Base):
    __tablename__ = "refunds"

    idempotency_digest: Mapped[str] = mapped_column(Text, nullable=False)
    cancel_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("cancellations.id"), index=True, nullable=True
    )
    settlement_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("settlements.id"), index=True, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    provider_ref: Mapped[str | None] = mapped_column(Text, index=True, nullable=True)
    operation_key: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("staff.id"), index=True, nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("staff.id"), index=True, nullable=True)
    currency: Mapped[str] = mapped_column(Text, default="USD", nullable=False)
