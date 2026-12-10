"""M01 IAM, M02 Network, and M03 Fleet SQLAlchemy models (Tables 10.2.1 - 10.2.12)."""

from datetime import datetime
from decimal import Decimal
import uuid
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, GUID, JSONType
from app.models.base import MasterMixin


# --- M01: Operator identity and access ---
class Operator(MasterMixin, Base):
    __tablename__ = "operators"
    __table_args__ = (UniqueConstraint("operator_code", name="uq_operators_code"),)

    operator_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    display_name_km: Mapped[str | None] = mapped_column(Text, nullable=True)
    default_zone: Mapped[str] = mapped_column(Text, default="Asia/Phnom_Penh", nullable=False)
    sales_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    base_currency: Mapped[str] = mapped_column(Text, default="USD", nullable=False)
    secondary_currency: Mapped[str] = mapped_column(Text, default="KHR", nullable=False)
    exchange_rate_khr: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("4000.0000"), nullable=False)
    tax_rate_pct: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0.0000"), nullable=False)
    hold_ttl_seconds: Mapped[int] = mapped_column(Integer, default=600, nullable=False)
    phone: Mapped[str | None] = mapped_column(Text, nullable=True)
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)


class Staff(MasterMixin, Base):
    __tablename__ = "staff"
    __table_args__ = (UniqueConstraint("tenant_id", "email", name="uq_staff_tenant_email"),)

    operator_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("operators.id"), index=True, nullable=False)
    email: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(Text, default="Staff User", nullable=False)
    full_name_km: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone: Mapped[str | None] = mapped_column(Text, nullable=True)
    role_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    totp_secret: Mapped[str | None] = mapped_column(Text, nullable=True)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    default_station_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)


class Assignment(MasterMixin, Base):
    __tablename__ = "assignments"

    staff_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("staff.id"), index=True, nullable=False)
    station_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stations.id"), index=True, nullable=False)
    scope_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Session(MasterMixin, Base):
    __tablename__ = "sessions"

    checkout_ref: Mapped[uuid.UUID | None] = mapped_column(GUID(), unique=True, nullable=True)
    guest_booking_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("bookings.id"), nullable=True)
    scope_code: Mapped[str] = mapped_column(Text, nullable=False)
    staff_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("staff.id"), index=True, nullable=True)
    passenger_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("accounts.id"), index=True, nullable=True)
    token_digest: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    refresh_token_digest: Mapped[str | None] = mapped_column(Text, index=True, nullable=True)
    previous_refresh_digest: Mapped[str | None] = mapped_column(Text, index=True, nullable=True)
    family_id: Mapped[str | None] = mapped_column(Text, index=True, nullable=True)
    mfa_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)


# --- M02: Stations and route patterns ---
class Station(MasterMixin, Base):
    __tablename__ = "stations"
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_stations_tenant_code"),)

    code: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    display_name_km: Mapped[str | None] = mapped_column(Text, nullable=True)
    boarding_address: Mapped[str] = mapped_column(Text, default="", nullable=False)
    boarding_address_km: Mapped[str | None] = mapped_column(Text, nullable=True)
    zone: Mapped[str] = mapped_column(Text, default="Asia/Phnom_Penh", nullable=False)
    latitude: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("11.5564"), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("104.9282"), nullable=False)
    retired: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Route(MasterMixin, Base):
    __tablename__ = "routes"
    __table_args__ = (UniqueConstraint("tenant_id", "route_code", "revision", name="uq_routes_code_rev"),)

    operator_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("operators.id"), index=True, nullable=False)
    route_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    display_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class StopCall(MasterMixin, Base):
    __tablename__ = "stop_calls"
    __table_args__ = (UniqueConstraint("route_id", "ordinal", name="uq_stop_calls_route_ordinal"),)

    route_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("routes.id"), index=True, nullable=False)
    station_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stations.id"), index=True, nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    pickup: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    dropoff: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Distance(MasterMixin, Base):
    __tablename__ = "distances"
    __table_args__ = (UniqueConstraint("start_call_id", "end_call_id", name="uq_distances_pair"),)

    start_call_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stop_calls.id"), index=True, nullable=False)
    end_call_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stop_calls.id"), index=True, nullable=False)
    distance_km: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)


# --- M03: Fleet and seat layouts ---
class Layout(MasterMixin, Base):
    __tablename__ = "layouts"
    __table_args__ = (UniqueConstraint("tenant_id", "layout_code", "revision", name="uq_layouts_code_rev"),)

    operator_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("operators.id"), index=True, nullable=False)
    layout_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    display_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    layout_cells: Mapped[dict | list] = mapped_column(JSONType(), default=list, nullable=False)


class Seat(MasterMixin, Base):
    __tablename__ = "seats"
    __table_args__ = (
        UniqueConstraint("layout_id", "deck", "row_no", "col_no", name="uq_seats_layout_pos"),
        UniqueConstraint("layout_id", "seat_label", name="uq_seats_layout_label"),
    )

    layout_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("layouts.id"), index=True, nullable=False)
    seat_label: Mapped[str] = mapped_column(Text, nullable=False)
    deck: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    row_no: Mapped[int] = mapped_column(Integer, nullable=False)
    col_no: Mapped[int] = mapped_column(Integer, nullable=False)
    seat_class: Mapped[str] = mapped_column(Text, default="STANDARD", nullable=False)
    sellable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    accessibility_features: Mapped[dict | list] = mapped_column(JSONType(), default=list, nullable=False)


class Vehicle(MasterMixin, Base):
    __tablename__ = "vehicles"
    __table_args__ = (UniqueConstraint("tenant_id", "fleet_no", name="uq_vehicles_fleet_no"),)

    layout_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("layouts.id"), index=True, nullable=False)
    fleet_no: Mapped[str] = mapped_column(Text, nullable=False)
    registration: Mapped[str] = mapped_column(Text, nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Restriction(MasterMixin, Base):
    __tablename__ = "restrictions"

    state_code: Mapped[str] = mapped_column(Text, index=True, default="active", nullable=False)
    trip_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("trips.id"), index=True, nullable=False)
    seat_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("seats.id"), index=True, nullable=False)
    from_call_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stop_calls.id"), index=True, nullable=False)
    to_call_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stop_calls.id"), index=True, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("staff.id"), index=True, nullable=True)
