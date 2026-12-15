"""M12 Boarding, M13 Operations, M14 Cash/Journal, M15 Audit/Reports, and System support models."""

from datetime import datetime
from decimal import Decimal
import uuid
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, GUID, JSONType
from app.models.base import DocMixin, LedgerMixin, MasterMixin


# --- M12: Boarding and manifests ---
class Manifest(MasterMixin, Base):
    __tablename__ = "manifests"

    trip_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("trips.id"), index=True, nullable=False)
    call_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stop_calls.id"), index=True, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    entries: Mapped[list | dict] = mapped_column(JSONType(), default=list, nullable=False)
    offline_mode: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class DeviceAssignment(MasterMixin, Base):
    __tablename__ = "device_assignments"

    trip_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("trips.id"), index=True, nullable=False)
    device_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    staff_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("staff.id"), index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Scan(LedgerMixin, Base):
    __tablename__ = "scans"

    device_assignment_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("device_assignments.id"), nullable=False
    )
    ticket_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tickets.id"), index=True, nullable=False)
    trip_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("trips.id"), index=True, nullable=False)
    call_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stop_calls.id"), index=True, nullable=False)
    scanned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    outcome_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)


class BoardingEvent(LedgerMixin, Base):
    __tablename__ = "boarding_events"

    ticket_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tickets.id"), index=True, nullable=False)
    event_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)  # BOARDED | NO_SHOW | MANUAL_ADMIT | REVERSED | OUTAGE_EXCEPTION
    actor_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("staff.id"), index=True, nullable=False)
    reason_code: Mapped[str | None] = mapped_column(Text, index=True, nullable=True)


# --- M13: Disruptions and vehicle changes ---
class Incident(DocMixin, Base):
    __tablename__ = "incidents"

    trip_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("trips.id"), index=True, nullable=False)
    incident_type: Mapped[str] = mapped_column(Text, nullable=False)  # DELAY | CANCELLATION | SEAT_BLOCK | VEHICLE_SWAP
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False)
    delay_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class Swap(DocMixin, Base):
    __tablename__ = "swaps"

    trip_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("trips.id"), index=True, nullable=False)
    old_vehicle_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("vehicles.id"), index=True, nullable=False)
    new_vehicle_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("vehicles.id"), index=True, nullable=False)
    initiated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)


class Reaccommodation(MasterMixin, Base):
    __tablename__ = "reaccommodations"

    item_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("booking_items.id"), index=True, nullable=False)
    incident_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("incidents.id"), index=True, nullable=False)
    alternate_trip_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("trips.id"), index=True, nullable=True
    )
    outcome_code: Mapped[str] = mapped_column(Text, index=True, default="PENDING_REVIEW", nullable=False)
    replacement_item_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("booking_items.id"), index=True, nullable=True
    )


class Notice(MasterMixin, Base):
    __tablename__ = "notices"

    incident_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("incidents.id"), index=True, nullable=False)
    audience_code: Mapped[str] = mapped_column(Text, index=True, default="ACTIVE_TRAVELERS", nullable=False)
    locale: Mapped[str] = mapped_column(Text, default="en", nullable=False)
    message_text: Mapped[str] = mapped_column(Text, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    published: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


# --- M14: Cash shifts and accounting export ---
class Shift(DocMixin, Base):
    __tablename__ = "shifts"
    # FR-112: one open drawer per till and currency
    __table_args__ = (
        Index(
            "uq_shifts_open_per_till",
            "tenant_id",
            "station_id",
            "till_code",
            "currency",
            unique=True,
            postgresql_where=text("status = 'open'"),
            sqlite_where=text("status = 'open'"),
        ),
    )

    station_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("stations.id"), index=True, nullable=False)
    cashier_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("staff.id"), index=True, nullable=False)
    opening_float: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="USD", nullable=False)
    till_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)


class CashMovement(LedgerMixin, Base):
    __tablename__ = "cash_movements"

    shift_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("shifts.id"), index=True, nullable=False)
    booking_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("bookings.id"), index=True, nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    movement_type: Mapped[str] = mapped_column(Text, nullable=False)  # RECEIPT | PAYOUT | ADJUSTMENT | REVERSAL
    reversal_of: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("cash_movements.id"), index=True, nullable=True
    )


class Closing(MasterMixin, Base):
    __tablename__ = "closings"

    shift_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("shifts.id"), index=True, nullable=False)
    counted: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    expected: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    variance: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("staff.id"), index=True, nullable=True)
    disposition_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    variance_flagged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class JournalExport(MasterMixin, Base):
    __tablename__ = "journal_exports"
    __table_args__ = (UniqueConstraint("tenant_id", "event_ref", "account_code", name="uq_journal_event_acct"),)

    settlement_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("settlements.id"), index=True, nullable=True
    )
    event_ref: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    debit: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0.0000"), nullable=False)
    credit: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0.0000"), nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="USD", nullable=False)
    account_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    account_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


# --- M15: Audit, reporting and service messages ---
class AuditEvent(LedgerMixin, Base):
    __tablename__ = "audit_events"

    actor_ref: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    event_type: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    target_ref: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    reason_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JSONType(), default=dict, nullable=True)


class ReportRun(MasterMixin, Base):
    __tablename__ = "report_runs"

    requested_by: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("staff.id"), index=True, nullable=False)
    report_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    filters: Mapped[dict] = mapped_column(JSONType(), default=dict, nullable=False)
    cutoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    export_object_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_snapshot: Mapped[dict | None] = mapped_column(JSONType(), default=dict, nullable=True)


class Message(MasterMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("tenant_id", "operation_key", name="uq_messages_op_key"),)

    booking_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("bookings.id"), index=True, nullable=True)
    purpose_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)  # BOOKING_CONFIRMATION | DISRUPTION_NOTICE | PROMOTIONAL
    channel: Mapped[str] = mapped_column(Text, default="email", nullable=False)
    operation_key: Mapped[str] = mapped_column(Text, nullable=False)
    delivery_state: Mapped[str] = mapped_column(Text, default="queued", nullable=False)  # queued | sent | simulated | suppressed | failed
    recipient: Mapped[str | None] = mapped_column(Text, nullable=True)
    locale: Mapped[str] = mapped_column(Text, default="en", nullable=False)
    body_preview: Mapped[str | None] = mapped_column(Text, nullable=True)


class ImportBatch(DocMixin, Base):
    __tablename__ = "imports"

    operator_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("operators.id"), index=True, nullable=False)
    source_digest: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    errors: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    source_rows: Mapped[list | dict] = mapped_column(JSONType(), default=list, nullable=False)
    import_kind: Mapped[str] = mapped_column(Text, default="routes", nullable=False)
    validation_report: Mapped[list | dict] = mapped_column(JSONType(), default=list, nullable=False)


# --- Operational & Enterprise Support Tables ---
class DocumentSequence(MasterMixin, Base):
    __tablename__ = "document_sequences"
    __table_args__ = (UniqueConstraint("tenant_id", "doc_type", "year", name="uq_doc_seq_tenant_type_year"),)

    doc_type: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    next_seq: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class IdempotencyRecord(LedgerMixin, Base):
    __tablename__ = "idempotency_records"
    __table_args__ = (UniqueConstraint("tenant_id", "endpoint", "operation_key", name="uq_idemp_tenant_ep_key"),)

    endpoint: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    operation_key: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    payload_digest: Mapped[str] = mapped_column(Text, nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    response_body: Mapped[dict] = mapped_column(JSONType(), default=dict, nullable=False)


class GuestChallenge(MasterMixin, Base):
    __tablename__ = "guest_challenges"

    contact_value: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    channel: Mapped[str] = mapped_column(Text, default="email", nullable=False)
    purpose_action: Mapped[str] = mapped_column(Text, nullable=False)  # checkout | retrieve | cancel | exchange | download
    booking_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    pnr: Mapped[str | None] = mapped_column(Text, index=True, nullable=True)
    code_digest: Mapped[str] = mapped_column(Text, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RolePermission(MasterMixin, Base):
    __tablename__ = "role_permissions"
    __table_args__ = (UniqueConstraint("tenant_id", "role_code", "module_code", name="uq_role_perm_tenant_role_mod"),)

    role_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    module_code: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    flags_json: Mapped[dict] = mapped_column(JSONType(), default=dict, nullable=False)


class Attachment(MasterMixin, Base):
    __tablename__ = "attachments"

    entity_type: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    entity_id: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    content_type: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    object_key: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    sha256_digest: Mapped[str] = mapped_column(Text, nullable=False)
    retention_hold: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Notification(MasterMixin, Base):
    __tablename__ = "notifications"

    recipient_staff_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), index=True, nullable=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    title_km: Mapped[str | None] = mapped_column(Text, nullable=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    body_km: Mapped[str | None] = mapped_column(Text, nullable=True)
    severity: Mapped[str] = mapped_column(Text, default="info", nullable=False)  # info | success | warning | danger
    link_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
