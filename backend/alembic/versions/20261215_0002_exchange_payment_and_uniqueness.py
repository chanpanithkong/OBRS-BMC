"""Exchange payments, one usable ticket per entitlement, one open shift per till, and SRS status names for demo data.

Every step checks the current schema first: the baseline migration and the API start-up both create tables from
the current models, so a new database already has these columns and indexes.

Revision ID: 20261215_0002
Revises: 20261210_0001
Create Date: 2026-12-15 00:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.database import GUID

revision: str = "20261215_0002"
down_revision: Union[str, None] = "20261210_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    # FR-091: a payment attempt may pay an exchange difference instead of the booking total
    if "exchange_id" not in {c["name"] for c in inspector.get_columns("payment_intents")}:
        op.add_column("payment_intents", sa.Column("exchange_id", GUID(), nullable=True))
        if bind.dialect.name == "postgresql":
            op.create_foreign_key(
                "fk_payment_intents_exchange", "payment_intents", "exchanges", ["exchange_id"], ["id"]
            )
    op.execute("CREATE INDEX IF NOT EXISTS ix_payment_intents_exchange_id ON payment_intents (exchange_id)")

    # Appendix H: the one-year demo generator wrote two status names the SRS does not define.
    # Only rows made by that generator are corrected.
    op.execute("UPDATE tickets SET status = 'issued' WHERE status = 'active' AND created_by = 'seed_year_2026'")
    op.execute("UPDATE refunds SET status = 'paid' WHERE status = 'settled' AND created_by = 'seed_year_2026'")

    # FR-077 and FR-112 enforced by the database as well as the services
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_tickets_issued_per_item ON tickets (item_id) "
        "WHERE status = 'issued'"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_shifts_open_per_till "
        "ON shifts (tenant_id, station_id, till_code, currency) WHERE status = 'open'"
    )


def downgrade() -> None:
    # The corrected demo statuses stay: the old names were never valid
    op.execute("DROP INDEX IF EXISTS uq_shifts_open_per_till")
    op.execute("DROP INDEX IF EXISTS uq_tickets_issued_per_item")
    op.execute("DROP INDEX IF EXISTS ix_payment_intents_exchange_id")
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE payment_intents DROP CONSTRAINT IF EXISTS fk_payment_intents_exchange")
    op.drop_column("payment_intents", "exchange_id")
