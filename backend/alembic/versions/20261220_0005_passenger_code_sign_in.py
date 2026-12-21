"""Passengers sign in with a code: accounts may have a confirmed phone number instead of an e-mail address.

Revision ID: 20261220_0005
Revises: 20261220_0004
Create Date: 2026-12-20 12:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261220_0005"
down_revision: Union[str, None] = "20261220_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A new database already has all of this: the baseline creates tables from the current models
    inspector = sa.inspect(op.get_bind())
    if "phone_verified_at" not in {c["name"] for c in inspector.get_columns("accounts")}:
        op.add_column("accounts", sa.Column("phone_verified_at", sa.DateTime(timezone=True), nullable=True))
    op.alter_column("accounts", "email", existing_type=sa.Text(), nullable=True)
    if "ck_accounts_contact" not in {c["name"] for c in inspector.get_check_constraints("accounts")}:
        op.create_check_constraint("ck_accounts_contact", "accounts", "email IS NOT NULL OR phone IS NOT NULL")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_accounts_operator_confirmed_phone "
        "ON accounts (operator_id, phone) WHERE phone_verified_at IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_accounts_operator_confirmed_phone")
    op.drop_constraint("ck_accounts_contact", "accounts", type_="check")
    # Stops here while accounts without an e-mail address exist, rather than inventing one
    op.alter_column("accounts", "email", existing_type=sa.Text(), nullable=False)
    op.drop_column("accounts", "phone_verified_at")
