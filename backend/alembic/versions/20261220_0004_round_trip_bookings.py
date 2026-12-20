"""Round-trip bookings: a second hold paid and confirmed with the first. Also applies a changed app database password.

Revision ID: 20261220_0004
Revises: 20261218_0003
Create Date: 2026-12-20 00:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.core.database import GUID

revision: str = "20261220_0004"
down_revision: Union[str, None] = "20261218_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    # A new database already has the column: the baseline creates tables from the current models
    if "return_hold_id" not in {c["name"] for c in sa.inspect(bind).get_columns("bookings")}:
        op.add_column("bookings", sa.Column("return_hold_id", GUID(), nullable=True))
        if bind.dialect.name == "postgresql":
            op.create_foreign_key("fk_bookings_return_hold", "bookings", "holds", ["return_hold_id"], ["id"])
    op.execute("CREATE INDEX IF NOT EXISTS ix_bookings_return_hold_id ON bookings (return_hold_id)")

    # Revision 0003 creates the obrs_app role with the demo password; production configures its own
    if bind.dialect.name == "postgresql":
        app_url = make_url(settings.DATABASE_URL)
        if app_url.username == "obrs_app" and app_url.password:
            quoted = app_url.password.replace("'", "''")
            bind.exec_driver_sql(f"ALTER ROLE obrs_app WITH PASSWORD '{quoted}'")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_bookings_return_hold_id")
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE bookings DROP CONSTRAINT IF EXISTS fk_bookings_return_hold")
    op.drop_column("bookings", "return_hold_id")
