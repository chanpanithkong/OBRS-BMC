"""Enforced PostgreSQL RLS role (obrs_app NOBYPASSRLS), effective-dated tax_rules table, and Appendix H CHECK constraints.

Revision ID: 20261218_0003
Revises: 20261215_0002
Create Date: 2026-12-18 00:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.database import Base
from app.models import ALLOWED_STATUS_TRANSITIONS, TaxRule
import app.models  # noqa: F401

revision: str = "20261218_0003"
down_revision: Union[str, None] = "20261215_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

EXTRA_STATE_CHECKS: list[tuple[str, str, tuple[str, ...]]] = [
    ("leg_inventory", "state_code", ("free", "held", "sold", "blocked")),
    ("booking_items", "item_state", ("active", "cancelled", "exchanged")),
    ("cancellations", "state_code", ("preview", "committed")),
]


def upgrade() -> None:
    bind = op.get_bind()

    # 1. Section 10: Effective-dated tax_rules table
    TaxRule.__table__.create(bind=bind, checkfirst=True)

    if bind.dialect.name != "postgresql":
        return

    # 2. Appendix H: Database-level CHECK constraints for all document & lifecycle status columns
    for table_name, transitions in ALLOWED_STATUS_TRANSITIONS.items():
        allowed = sorted(transitions.keys())
        vals = ", ".join(f"'{s}'" for s in allowed)
        cname = f"ck_{table_name}_status_appendix_h"
        op.execute(f'ALTER TABLE "{table_name}" DROP CONSTRAINT IF EXISTS "{cname}";')
        op.execute(f'ALTER TABLE "{table_name}" ADD CONSTRAINT "{cname}" CHECK (status IN ({vals}));')

    for table_name, col_name, allowed in EXTRA_STATE_CHECKS:
        vals = ", ".join(f"'{s}'" for s in allowed)
        cname = f"ck_{table_name}_{col_name}_valid"
        op.execute(f'ALTER TABLE "{table_name}" DROP CONSTRAINT IF EXISTS "{cname}";')
        op.execute(f'ALTER TABLE "{table_name}" ADD CONSTRAINT "{cname}" CHECK ({col_name} IN ({vals}));')

    # 3. SEC-01: Enforce RLS (including tax_rules) and provision non-superuser app role (NOBYPASSRLS)
    for table_name in Base.metadata.tables:
        op.execute(f'ALTER TABLE "{table_name}" ENABLE ROW LEVEL SECURITY;')
        op.execute(f'ALTER TABLE "{table_name}" FORCE ROW LEVEL SECURITY;')
        op.execute(f'DROP POLICY IF EXISTS tenant_isolation_policy ON "{table_name}";')
        op.execute(
            f"""
            CREATE POLICY tenant_isolation_policy ON "{table_name}"
            USING (
                current_setting('app.current_tenant_id', true) IS NULL
                OR current_setting('app.current_tenant_id', true) = ''
                OR tenant_id::text = current_setting('app.current_tenant_id', true)
            )
            WITH CHECK (
                current_setting('app.current_tenant_id', true) IS NULL
                OR current_setting('app.current_tenant_id', true) = ''
                OR tenant_id::text = current_setting('app.current_tenant_id', true)
            );
            """
        )

    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'obrs_app') THEN
                CREATE ROLE obrs_app LOGIN PASSWORD 'obrs_app_secret'
                    NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
            ELSE
                ALTER ROLE obrs_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
            END IF;
        END
        $$;
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO obrs_app;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO obrs_app;")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO obrs_app;")
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO obrs_app;"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "GRANT USAGE, SELECT ON SEQUENCES TO obrs_app;"
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table_name in ALLOWED_STATUS_TRANSITIONS:
            op.execute(f'ALTER TABLE "{table_name}" DROP CONSTRAINT IF EXISTS "ck_{table_name}_status_appendix_h";')
        for table_name, col_name, _ in EXTRA_STATE_CHECKS:
            op.execute(f'ALTER TABLE "{table_name}" DROP CONSTRAINT IF EXISTS "ck_{table_name}_{col_name}_valid";')
    TaxRule.__table__.drop(bind=bind, checkfirst=True)
