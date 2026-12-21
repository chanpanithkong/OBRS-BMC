"""M04 Schedule, M05 Fares, M06 Inventory, and M07 Customer models (Tables 10.2.13 - 10.2.28)."""

from datetime import date, datetime
from decimal import Decimal
import uuid
from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, Text, UniqueConstraint, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, GUID, JSONType
from app.models.base import DocMixin, LedgerMixin, MasterMixin


# --- M04: Timetables and departures ---
class Calendar(MasterMixin, Base):
    __tablename__ = "calendars"

    route_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("routes.id"), index=True, nullable=False)
    weekdays: Mapped[str] = mapped_column(Text, nullable=False)  # e.g. "MON,TUE,WED,THU,FRI,SAT,SUN"
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date] = mapped_column(Date, nullable=False)
    departure_local_time: Mapped[str | None] = mapped_column(Text, default="08:00", nullable=True)


class CalendarException(MasterMixin, Base):
    __tablename__ = "exceptions"
    __table_args__ = (UniqueConstraint("calendar_id", "service_date", name="uq_exceptions_cal_date"),)

    calendar_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("calendars.id"), index=True, nullable=False)
    service_date: Mapped[date] = mapped_column(Date, nullable=False)
    operates: Mapped[bool] = mapped_column(Boolean, nullable=False)


class Trip(DocMixin, Base):
    __tablename__ = "trips"

    route_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("routes.id"), index=True, nullable=False)
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("vehicles.id"), index=True, nullable=True)
    calendar_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("calendars.id"), index=True, nullable=True)
    service_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    service_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    layout_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("layouts.id"), index=True, nullable=False)
    scheduled_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scheduled_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sales_paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class TripCall(MasterMixin, Base):
    __tablename__ = "trip_calls"
    __table_args__ = (UniqueConstraint("trip_id", "call_id", name="uq_trip_calls_trip_call"),)

    pickup_local_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    trip_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("trips.id"), index=True, nullable=False)
    call_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stop_calls.id"), index=True, nullable=False)
    arrival_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    departure_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    revised_departure: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# --- M05: Fares and quotations ---
class FareRule(MasterMixin, Base):
    __tablename__ = "fare_rules"

    route_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("routes.id"), index=True, nullable=False)
    seat_class: Mapped[str] = mapped_column(Text, default="STANDARD", nullable=False)
    fare: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="USD", nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    start_call_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stop_calls.id"), index=True, nullable=False)
    end_call_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stop_calls.id"), index=True, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=10, nullable=False)


class Promotion(MasterMixin, Base):
    __tablename__ = "promotions"
    __table_args__ = (UniqueConstraint("tenant_id", "promo_code", name="uq_promotions_code"),)

    promo_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    discount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    max_uses: Mapped[int] = mapped_column(Integer, nullable=False)
    valid_to: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    redeemed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="USD", nullable=False)


class FeeRule(MasterMixin, Base):
    __tablename__ = "fee_rules"

    operator_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("operators.id"), index=True, nullable=False)
    fee: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    fee_basis: Mapped[str] = mapped_column(Text, default="per_booking", nullable=False)  # per_booking | per_passenger
    refundable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="USD", nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class TaxRule(MasterMixin, Base):
    """SRS Section 10: Effective-dated tax rate schedule per operator."""

    __tablename__ = "tax_rules"

    operator_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("operators.id"), index=True, nullable=False)
    tax_code: Mapped[str] = mapped_column(Text, default="VAT", index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(Text, default="Standard VAT", nullable=False)
    rate_pct: Mapped[Decimal] = mapped_column(Numeric(10, 4), default=Decimal("0.0000"), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, index=True, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Quote(MasterMixin, Base):
    __tablename__ = "quotes"

    fare_breakdown: Mapped[dict] = mapped_column(JSONType(), default=dict, nullable=False)
    trip_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("trips.id"), index=True, nullable=False)
    from_call_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stop_calls.id"), index=True, nullable=False)
    to_call_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stop_calls.id"), index=True, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="USD", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSONType(), default=dict, nullable=False)


# --- M06: Availability and seat holds ---
class LegInventory(MasterMixin, Base):
    __tablename__ = "leg_inventory"
    __table_args__ = (UniqueConstraint("trip_id", "seat_id", "leg_no", name="uq_leg_inv_trip_seat_leg"),)

    trip_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("trips.id"), index=True, nullable=False)
    seat_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("seats.id"), index=True, nullable=False)
    leg_no: Mapped[int] = mapped_column(Integer, nullable=False)
    state_code: Mapped[str] = mapped_column(Text, index=True, default="free", nullable=False)  # free | held | sold | blocked
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    hold_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("holds.id"), index=True, nullable=True)
    booking_item_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("booking_items.id"), index=True, nullable=True
    )


class Hold(DocMixin, Base):
    __tablename__ = "holds"

    trip_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("trips.id"), index=True, nullable=False)
    quote_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("quotes.id"), index=True, nullable=False)
    owner_ref: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    owner_kind: Mapped[str] = mapped_column(Text, default="passenger", nullable=False)  # passenger | guest | counter
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)


class HoldItem(MasterMixin, Base):
    __tablename__ = "hold_items"

    hold_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("holds.id"), index=True, nullable=False)
    seat_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("seats.id"), index=True, nullable=False)
    from_call_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stop_calls.id"), index=True, nullable=False)
    to_call_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stop_calls.id"), index=True, nullable=False)
    traveler_ref: Mapped[str] = mapped_column(Text, index=True, nullable=False)


class InventoryEvent(LedgerMixin, Base):
    __tablename__ = "inventory_events"

    hold_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("holds.id"), index=True, nullable=True)
    trip_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("trips.id"), index=True, nullable=False)
    seat_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("seats.id"), index=True, nullable=False)
    event_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    leg_no: Mapped[int] = mapped_column(Integer, nullable=False)


# --- M07: Passenger identity and contact ---
class Account(MasterMixin, Base):
    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("operator_id", "email", name="uq_accounts_operator_email"),
        CheckConstraint("email IS NOT NULL OR phone IS NOT NULL", name="ck_accounts_contact"),
        # A number typed on a form proves nothing and may repeat; a confirmed one opens exactly one account
        Index(
            "uq_accounts_operator_confirmed_phone", "operator_id", "phone", unique=True,
            postgresql_where=text("phone_verified_at IS NOT NULL"),
            sqlite_where=text("phone_verified_at IS NOT NULL"),
        ),
    )

    # Empty for a passenger who signs in with a phone number
    email: Mapped[str | None] = mapped_column(Text, index=True, nullable=True)
    full_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    full_name_km: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    locale: Mapped[str] = mapped_column(Text, default="en", nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)
    operator_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("operators.id"), index=True, nullable=False)

    @property
    def login_name(self) -> str:
        return self.email or self.phone or str(self.id)


class Traveler(MasterMixin, Base):
    __tablename__ = "travelers"

    booking_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("bookings.id"), index=True, nullable=False)
    name_display: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, default="ADULT", nullable=False)
    assistance_code: Mapped[str | None] = mapped_column(Text, index=True, nullable=True)


class Contact(MasterMixin, Base):
    __tablename__ = "contacts"

    booking_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("bookings.id"), index=True, nullable=False)
    contact_value: Mapped[str] = mapped_column(Text, nullable=False)
    channel: Mapped[str] = mapped_column(Text, default="email", nullable=False)  # email | sms
    purpose: Mapped[str] = mapped_column(Text, default="service", nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)


class Preference(MasterMixin, Base):
    __tablename__ = "preferences"

    account_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("accounts.id"), index=True, nullable=False)
    purpose: Mapped[str] = mapped_column(Text, nullable=False)  # service | promotional
    channel: Mapped[str] = mapped_column(Text, nullable=False)  # email | sms
    allowed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
